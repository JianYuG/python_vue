"""
空间分析 API
基于 PostGIS 提供以下空间分析功能：
  1. buffer       - 缓冲区分析（支持分页）
  2. nearest      - 最邻近分析
  3. spatial_query- 空间查询（矩形 bbox / 任意多边形 polygon）
  4. overlay      - 叠加分析（交集/并集/差集，行数用 reltuples 估算）
  5. convex_hull  - 凸包分析
  6. centroid     - 质心提取

统一约束：
  * 只允许操作 ingest_ 前缀的入库表（防 SQL 注入）
  * 单次返回最多 _MAX_ROWS 条，超过截断并在返回体给出 truncated=true
  * SELECT 显式列出非 geom 字段，避免把 WKB 二进制通过网络回传
  * 空间查询/缓冲区利用 GiST 索引前置（geom && bbox）
  * 全部几何 SRID 统一 4490 / 距离计算走 geography（米）
"""
import json
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.result import Result
from app.models.ingest_table import IngestTable

router = APIRouter(prefix="/api/spatial", tags=["空间分析"])

# ─────────────────────────────────────────────
# 常量
# ─────────────────────────────────────────────
_TABLE_RE = re.compile(r'^ingest_[a-z0-9_]+$')
_MAX_ROWS = 5000              # 单次分析返回上限，防止 OOM
_SPATIAL_QUERY_LIMIT = 2000    # 空间查询上限
_BUFFER_PAGE_SIZE_MAX = 5000   # 缓冲区分页每页上限
_SRID = 4490                    # 系统统一 SRID


# ─────────────────────────────────────────────
# 表名 & 字段校验工具
# ─────────────────────────────────────────────

def _check_table(name: str) -> bool:
    return bool(_TABLE_RE.match(name or ""))


def _bad_table(name: str):
    return Result.bad_request(message=f"非法表名: {name}，只允许操作 ingest_ 前缀的入库表")


async def _get_non_geom_columns(db: AsyncSession, table_name: str) -> List[str]:
    """
    从 information_schema 获取表的非 geom 字段名列表，用于显式 SELECT，
    避免 SELECT t.* 把 WKB 几何字段序列化传输浪费内存。
    """
    sql = text("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = :tbl
          AND column_name <> 'geom'
        ORDER BY ordinal_position
    """)
    result = await db.execute(sql, {"tbl": table_name})
    return [row[0] for row in result.fetchall()]


def _quote_cols(cols: List[str], prefix: str = "") -> str:
    """把列名用双引号包裹，可选加表别名前缀，如 t."name" """
    if not cols:
        return ""
    p = f'{prefix}.' if prefix else ""
    return ", ".join(f'{p}"{c}"' for c in cols)


async def _estimate_row_count(db: AsyncSession, table_name: str) -> int:
    """
    从 pg_class.reltuples 快速估算表行数，避免 COUNT(*) 全表扫描。
    对于叠加分析等只需要展示数量级的场景，estimate 精度足够。
    ANALYZE 未跑过时 reltuples 可能为 -1，此时降级为 0。
    """
    sql = text("""
        SELECT GREATEST(reltuples, 0)::bigint AS n
        FROM pg_class
        WHERE relname = :tbl
          AND relkind = 'r'
    """)
    result = await db.execute(sql, {"tbl": table_name})
    row = result.first()
    return int(row[0]) if row and row[0] is not None else 0


# ─────────────────────────────────────────────
# 结果格式化工具
# ─────────────────────────────────────────────

def _row_to_feature(geojson_str: Optional[str], props: Dict[str, Any]) -> Dict[str, Any]:
    """将一行查询结果转为 GeoJSON Feature（过滤 None 属性）"""
    try:
        geom = json.loads(geojson_str) if geojson_str else None
    except Exception:
        geom = None
    clean_props = {k: v for k, v in props.items() if v is not None}
    return {"type": "Feature", "geometry": geom, "properties": clean_props}


def _build_fc(features: list) -> Dict[str, Any]:
    return {"type": "FeatureCollection", "features": features}


def _safe_error(exc: Exception, hint: str = "空间分析执行失败") -> Result:
    """将底层数据库异常包装为友好错误提示"""
    msg = str(exc)
    if len(msg) > 200:
        msg = msg[:200] + "..."
    return Result.error(code=500, message=f"{hint}: {msg}")


def _polygon_to_wkt(polygon: List[List[float]]) -> Optional[str]:
    """
    将 [[lng, lat], ...] 顶点数组转换为 POLYGON WKT。
    自动闭合首尾点；点数不足 3 返回 None。
    """
    if not polygon or len(polygon) < 3:
        return None
    coords = list(polygon)
    if coords[0] != coords[-1]:
        coords.append(coords[0])
    pts = ",".join(f"{p[0]} {p[1]}" for p in coords if len(p) >= 2)
    return f"POLYGON(({pts}))"


# ─────────────────────────────────────────────
# 请求体模型
# ─────────────────────────────────────────────

class BufferReq(BaseModel):
    table_name: str
    distance: float = Field(default=100, gt=0, le=1_000_000, description="缓冲距离，米（>0，≤1000km）")
    union_result: bool = Field(default=False, description="是否将所有缓冲区合并为一个")
    page: int = Field(default=1, ge=1, le=10000, description="页码，从 1 开始（union_result=true 时忽略）")
    page_size: int = Field(default=1000, ge=1, le=_BUFFER_PAGE_SIZE_MAX, description="每页条数（默认 1000）")


class NearestReq(BaseModel):
    table_name: str
    lng: float = Field(..., ge=-180, le=180)
    lat: float = Field(..., ge=-90, le=90)
    limit: int = Field(default=5, ge=1, le=100, description="返回最近要素数量")


class SpatialQueryReq(BaseModel):
    table_name: str
    bbox: Optional[List[float]] = Field(default=None, description="矩形查询范围 [minx, miny, maxx, maxy]，与 polygon 二选一")
    polygon: Optional[List[List[float]]] = Field(default=None, description="任意多边形顶点 [[lng, lat], ...]，首尾自动闭合")
    relation: str = Field(default="intersects", description="空间关系: intersects/within/contains")


class OverlayReq(BaseModel):
    table_a: str
    table_b: str
    operation: str = Field(default="intersection", description="叠加操作: intersection/union/difference")


class ConvexHullReq(BaseModel):
    table_name: str


class CentroidReq(BaseModel):
    table_name: str


# ─────────────────────────────────────────────
# 获取含 geom 字段的入库表列表
# ─────────────────────────────────────────────

@router.get("/tables", summary="列出所有含geom字段的入库表")
async def list_geom_tables(db: AsyncSession = Depends(get_db)):
    """
    查询 ingest_table_meta 元数据表，筛选出含 geom 字段的入库记录，
    返回表名列表供前端图层选择器使用。
    """
    stmt = select(IngestTable).order_by(IngestTable.created_at.desc())
    result = await db.execute(stmt)
    rows = result.scalars().all()

    tables = []
    for row in rows:
        try:
            cols = json.loads(row.columns_json or "[]")
        except Exception:
            cols = []
        has_geom = any(c.get("name") == "geom" for c in cols)
        if has_geom:
            tables.append({
                "id": row.id,
                "table_name": row.table_name,
                "original_filename": row.original_filename,
                "row_count": row.row_count,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "columns": [c["name"] for c in cols if c.get("name") != "geom"],
            })
    return Result.ok(data=tables)


# ─────────────────────────────────────────────
# 1. 缓冲区分析（支持分页）
# ─────────────────────────────────────────────

@router.post("/buffer", summary="缓冲区分析（支持分页）")
async def buffer_analysis(req: BufferReq, db: AsyncSession = Depends(get_db)):
    """
    对指定入库表中所有要素的 geom 字段做缓冲区计算（ST_Buffer）。
    distance 单位为米，使用 geography 转换以保证精度。
    - union_result=true：合并全表缓冲区为一个多边形（返回 1 条）
    - union_result=false：逐要素缓冲，支持分页返回（page / page_size）
    """
    if not _check_table(req.table_name):
        return _bad_table(req.table_name)

    tbl = req.table_name
    dist = req.distance

    try:
        # ── 合并模式：一次返回全表联合缓冲 ─────────────────────────
        if req.union_result:
            sql_str = f"""
                SELECT
                    ST_AsGeoJSON(
                        ST_Union(ST_Buffer(ST_MakeValid(geom)::geography, :dist)::geometry)
                    ) AS geojson,
                    COUNT(*) AS src_count
                FROM "{tbl}"
                WHERE geom IS NOT NULL
            """
            result = await db.execute(text(sql_str), {"dist": dist})
            row = result.mappings().first() or {}

            features, attrs = [], []
            if row.get("geojson"):
                props = {
                    "src_count": row.get("src_count", 0),
                    "buffer_dist_m": dist,
                }
                features.append(_row_to_feature(row["geojson"], props))
                attrs.append(props)

            return Result.ok(data={
                "geojson": _build_fc(features),
                "count": len(features),
                "analysis_type": "buffer",
                "attributes": attrs,
                "truncated": False,
                "params": {"distance_m": dist, "union": True},
            })

        # ── 分页模式：逐要素缓冲 ──────────────────────────────────
        cols = await _get_non_geom_columns(db, tbl)
        cols_expr = _quote_cols(cols, "t")
        select_extra = f", {cols_expr}" if cols_expr else ""

        # 先取总数（一次 COUNT，缓冲区分析已相对昂贵，多此一步开销可接受）
        total_sql = text(f'SELECT COUNT(*) FROM "{tbl}" WHERE geom IS NOT NULL')
        total = int((await db.execute(total_sql)).scalar() or 0)

        page = req.page
        page_size = req.page_size
        total_pages = (total + page_size - 1) // page_size if total else 0
        offset = (page - 1) * page_size

        # 若 offset 已越界，直接返回空
        if total == 0 or offset >= total:
            return Result.ok(data={
                "geojson": _build_fc([]),
                "count": 0,
                "analysis_type": "buffer",
                "attributes": [],
                "truncated": False,
                "params": {"distance_m": dist, "union": False},
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": total_pages,
                    "has_next": False,
                },
            })

        # 使用 ORDER BY 保证分页稳定；缺主键时按 ctid 排序
        # 优先按 id 列（入库表常有 id），无 id 则退化到 ctid
        order_col = '"id"' if "id" in cols else "ctid"

        sql_str = f"""
            SELECT
                ST_AsGeoJSON(ST_Buffer(ST_MakeValid(t.geom)::geography, :dist)::geometry) AS _geojson
                {select_extra}
            FROM "{tbl}" t
            WHERE t.geom IS NOT NULL
            ORDER BY {order_col}
            OFFSET :off LIMIT :lim
        """
        result = await db.execute(
            text(sql_str),
            {"dist": dist, "off": offset, "lim": page_size}
        )
        rows = result.mappings().all()

        features, attrs = [], []
        for r in rows:
            r_dict = dict(r)
            geojson_str = r_dict.pop("_geojson", None)
            if geojson_str:
                r_dict["buffer_dist_m"] = dist
                features.append(_row_to_feature(geojson_str, r_dict))
                attrs.append(r_dict)

        return Result.ok(data={
            "geojson": _build_fc(features),
            "count": len(features),
            "analysis_type": "buffer",
            "attributes": attrs,
            "truncated": False,
            "params": {"distance_m": dist, "union": False},
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
            },
        })
    except Exception as e:
        return _safe_error(e, "缓冲区分析失败")


# ─────────────────────────────────────────────
# 2. 最邻近分析
# ─────────────────────────────────────────────

@router.post("/nearest", summary="最邻近分析")
async def nearest_analysis(req: NearestReq, db: AsyncSession = Depends(get_db)):
    """
    以给定经纬度为中心，在指定入库表中查找最近的 N 个要素，
    返回按距离升序排列的要素及其距离（米）。
    使用 <-> KNN 运算符走 GiST 索引加速。
    """
    if not _check_table(req.table_name):
        return _bad_table(req.table_name)

    tbl = req.table_name

    try:
        cols = await _get_non_geom_columns(db, tbl)
        cols_expr = _quote_cols(cols, "t")
        select_extra = f", {cols_expr}" if cols_expr else ""

        sql_str = f"""
            SELECT
                ST_AsGeoJSON(t.geom) AS _geojson,
                ROUND(
                    ST_Distance(
                        t.geom::geography,
                        ST_SetSRID(ST_MakePoint(:lng, :lat), {_SRID})::geography
                    )::numeric, 2
                ) AS distance_m
                {select_extra}
            FROM "{tbl}" t
            WHERE t.geom IS NOT NULL
            ORDER BY t.geom <-> ST_SetSRID(ST_MakePoint(:lng, :lat), {_SRID})
            LIMIT :lim
        """
        result = await db.execute(
            text(sql_str),
            {"lng": req.lng, "lat": req.lat, "lim": req.limit}
        )
        rows = result.mappings().all()

        features, attrs = [], []
        for r in rows:
            r_dict = dict(r)
            geojson_str = r_dict.pop("_geojson", None)
            if geojson_str:
                if r_dict.get("distance_m") is not None:
                    r_dict["distance_m"] = float(r_dict["distance_m"])
                features.append(_row_to_feature(geojson_str, r_dict))
                attrs.append(r_dict)

        return Result.ok(data={
            "geojson": _build_fc(features),
            "count": len(features),
            "analysis_type": "nearest",
            "attributes": attrs,
            "truncated": False,
            "params": {"center": [req.lng, req.lat], "limit": req.limit},
        })
    except Exception as e:
        return _safe_error(e, "最邻近分析失败")


# ─────────────────────────────────────────────
# 3. 空间查询（支持 bbox / polygon）
# ─────────────────────────────────────────────

@router.post("/spatial_query", summary="空间查询（支持 bbox / polygon）")
async def spatial_query(req: SpatialQueryReq, db: AsyncSession = Depends(get_db)):
    """
    在指定入库表中，用矩形 bbox 或任意多边形过滤要素。
    relation 支持：intersects（相交）/ within（在范围内）/ contains（包含范围）。
    使用 && 运算符先走 GiST 索引粗过滤，再用精确空间关系函数精确过滤。
    """
    if not _check_table(req.table_name):
        return _bad_table(req.table_name)

    valid_relations = {"intersects", "within", "contains"}
    relation = (req.relation or "").lower()
    if relation not in valid_relations:
        return Result.bad_request(message=f"relation 只支持: {', '.join(valid_relations)}")

    # 二选一：优先使用 polygon
    query_wkt: Optional[str] = None
    query_shape = "polygon"
    if req.polygon:
        query_wkt = _polygon_to_wkt(req.polygon)
        if not query_wkt:
            return Result.bad_request(message="polygon 至少需要 3 个顶点")
    elif req.bbox:
        if len(req.bbox) != 4:
            return Result.bad_request(message="bbox 必须为 [minx, miny, maxx, maxy] 格式")
        minx, miny, maxx, maxy = req.bbox
        if minx >= maxx or miny >= maxy:
            return Result.bad_request(message="bbox 无效：min 必须小于 max")
        # 用 WKT 统一表达，避免两条 SQL 分支
        query_wkt = (
            f"POLYGON(({minx} {miny},{maxx} {miny},{maxx} {maxy},"
            f"{minx} {maxy},{minx} {miny}))"
        )
        query_shape = "bbox"
    else:
        return Result.bad_request(message="bbox 与 polygon 必须至少提供一个")

    tbl = req.table_name
    rel_fn_map = {
        "intersects": "ST_Intersects",
        "within": "ST_Within",
        "contains": "ST_Contains",
    }
    fn = rel_fn_map[relation]

    try:
        cols = await _get_non_geom_columns(db, tbl)
        cols_expr = _quote_cols(cols)
        select_extra = f", {cols_expr}" if cols_expr else ""

        # CTE 里预生成 query 几何 + envelope（envelope 用于 && 索引前置）
        sql_str = f"""
            WITH q AS (
                SELECT ST_MakeValid(ST_GeomFromText(:wkt, {_SRID})) AS g,
                       ST_Envelope(ST_GeomFromText(:wkt, {_SRID}))  AS bb
            )
            SELECT
                ST_AsGeoJSON(geom) AS _geojson
                {select_extra}
            FROM "{tbl}", q
            WHERE geom IS NOT NULL
              AND geom && q.bb
              AND {fn}(geom, q.g)
            LIMIT :lim
        """
        result = await db.execute(
            text(sql_str),
            {"wkt": query_wkt, "lim": _SPATIAL_QUERY_LIMIT + 1}
        )
        rows = result.mappings().all()

        truncated = len(rows) > _SPATIAL_QUERY_LIMIT
        if truncated:
            rows = rows[:_SPATIAL_QUERY_LIMIT]

        features, attrs = [], []
        for r in rows:
            r_dict = dict(r)
            geojson_str = r_dict.pop("_geojson", None)
            if geojson_str:
                features.append(_row_to_feature(geojson_str, r_dict))
                attrs.append(r_dict)

        return Result.ok(data={
            "geojson": _build_fc(features),
            "count": len(features),
            "analysis_type": "spatial_query",
            "attributes": attrs,
            "truncated": truncated,
            "params": {
                "shape": query_shape,
                "relation": relation,
                "max_rows": _SPATIAL_QUERY_LIMIT,
            },
        })
    except Exception as e:
        return _safe_error(e, "空间查询失败")


# ─────────────────────────────────────────────
# 4. 叠加分析（使用 reltuples 估算行数）
# ─────────────────────────────────────────────

@router.post("/overlay", summary="叠加分析")
async def overlay_analysis(req: OverlayReq, db: AsyncSession = Depends(get_db)):
    """
    对两个入库表的几何字段进行叠加分析：
    - intersection：交集（两图层相交部分）
    - union：并集（两图层合并）
    - difference：差集（table_a 中去掉与 table_b 相交的部分）
    使用 ST_MakeValid 修复无效几何。
    行数使用 pg_class.reltuples 估算，避免 COUNT(*) 全表扫描。
    """
    for tbl in [req.table_a, req.table_b]:
        if not _check_table(tbl):
            return _bad_table(tbl)

    valid_ops = {"intersection", "union", "difference"}
    op = (req.operation or "").lower()
    if op not in valid_ops:
        return Result.bad_request(message=f"operation 只支持: {', '.join(valid_ops)}")

    if req.table_a == req.table_b:
        return Result.bad_request(message="两个图层不能相同")

    tbl_a = req.table_a
    tbl_b = req.table_b
    op_fn_map = {
        "intersection": "ST_Intersection",
        "union": "ST_Union",
        "difference": "ST_Difference",
    }
    fn = op_fn_map[op]

    try:
        # 行数估算：并行两次 reltuples 查询，避免嵌入到主 SQL 里增加复杂度
        count_a = await _estimate_row_count(db, tbl_a)
        count_b = await _estimate_row_count(db, tbl_b)

        # 主查询：几何叠加（不再嵌入 COUNT(*)）
        sql_str = f"""
            WITH
                ga AS (
                    SELECT ST_Union(ST_MakeValid(geom)) AS g
                    FROM "{tbl_a}"
                    WHERE geom IS NOT NULL
                ),
                gb AS (
                    SELECT ST_Union(ST_MakeValid(geom)) AS g
                    FROM "{tbl_b}"
                    WHERE geom IS NOT NULL
                ),
                result AS (
                    SELECT ST_MakeValid({fn}(ga.g, gb.g)) AS geom
                    FROM ga, gb
                )
            SELECT
                ST_AsGeoJSON(r.geom)     AS geojson,
                ST_GeometryType(r.geom)  AS geom_type,
                CASE
                    WHEN ST_GeometryType(r.geom) LIKE '%Polygon%'
                    THEN ROUND(ST_Area(r.geom::geography)::numeric, 2)
                    ELSE NULL
                END AS area_m2
            FROM result r
        """
        result = await db.execute(text(sql_str))
        row = result.mappings().first()

        features, attrs = [], []
        if row and row.get("geojson"):
            op_label = {"intersection": "交集", "union": "并集", "difference": "差集"}.get(op, op)
            props = {
                "叠加方式": op_label,
                "图层A": tbl_a,
                "图层B": tbl_b,
                "几何类型": row.get("geom_type", ""),
                "面积(m²)": float(row["area_m2"]) if row.get("area_m2") else 0,
                "图层A要素数(估算)": count_a,
                "图层B要素数(估算)": count_b,
            }
            features.append(_row_to_feature(row["geojson"], props))
            attrs.append(props)

        return Result.ok(data={
            "geojson": _build_fc(features),
            "count": len(features),
            "analysis_type": "overlay",
            "attributes": attrs,
            "truncated": False,
            "params": {
                "table_a": tbl_a,
                "table_b": tbl_b,
                "operation": op,
                "count_a_estimate": count_a,
                "count_b_estimate": count_b,
            },
        })
    except Exception as e:
        return _safe_error(e, "叠加分析失败")


# ─────────────────────────────────────────────
# 5. 凸包分析
# ─────────────────────────────────────────────

@router.post("/convex_hull", summary="凸包分析")
async def convex_hull_analysis(req: ConvexHullReq, db: AsyncSession = Depends(get_db)):
    """
    计算指定入库表中所有要素几何的凸包（最小凸多边形）。
    """
    if not _check_table(req.table_name):
        return _bad_table(req.table_name)

    tbl = req.table_name

    try:
        sql_str = f"""
            SELECT
                ST_AsGeoJSON(ST_ConvexHull(ST_Collect(ST_MakeValid(geom)))) AS geojson,
                COUNT(*) AS src_count,
                ROUND(
                    ST_Area(
                        ST_ConvexHull(ST_Collect(ST_MakeValid(geom)))::geography
                    )::numeric, 2
                ) AS area_m2
            FROM "{tbl}"
            WHERE geom IS NOT NULL
        """
        result = await db.execute(text(sql_str))
        row = result.mappings().first()

        features, attrs = [], []
        if row and row.get("geojson"):
            props = {
                "分析类型": "凸包",
                "源要素数": row.get("src_count", 0),
                "面积(m²)": float(row["area_m2"]) if row.get("area_m2") else 0,
            }
            features.append(_row_to_feature(row["geojson"], props))
            attrs.append(props)

        return Result.ok(data={
            "geojson": _build_fc(features),
            "count": len(features),
            "analysis_type": "convex_hull",
            "attributes": attrs,
            "truncated": False,
        })
    except Exception as e:
        return _safe_error(e, "凸包分析失败")


# ─────────────────────────────────────────────
# 6. 质心提取
# ─────────────────────────────────────────────

@router.post("/centroid", summary="质心提取")
async def centroid_analysis(req: CentroidReq, db: AsyncSession = Depends(get_db)):
    """
    提取指定入库表中每个要素几何的质心点（ST_Centroid）。
    """
    if not _check_table(req.table_name):
        return _bad_table(req.table_name)

    tbl = req.table_name

    try:
        cols = await _get_non_geom_columns(db, tbl)
        cols_expr = _quote_cols(cols, "t")
        select_extra = f", {cols_expr}" if cols_expr else ""

        sql_str = f"""
            WITH src AS (
                SELECT
                    ST_Centroid(t.geom) AS c
                    {select_extra}
                FROM "{tbl}" t
                WHERE t.geom IS NOT NULL
                LIMIT :lim
            )
            SELECT
                ST_AsGeoJSON(c) AS _geojson,
                ROUND(ST_X(c)::numeric, 6) AS cx,
                ROUND(ST_Y(c)::numeric, 6) AS cy,
                src.*
            FROM src
        """
        result = await db.execute(text(sql_str), {"lim": _MAX_ROWS + 1})
        rows = result.mappings().all()

        truncated = len(rows) > _MAX_ROWS
        if truncated:
            rows = rows[:_MAX_ROWS]

        features, attrs = [], []
        for r in rows:
            r_dict = dict(r)
            r_dict.pop("c", None)
            geojson_str = r_dict.pop("_geojson", None)
            if geojson_str:
                if r_dict.get("cx") is not None:
                    r_dict["cx"] = float(r_dict["cx"])
                if r_dict.get("cy") is not None:
                    r_dict["cy"] = float(r_dict["cy"])
                features.append(_row_to_feature(geojson_str, r_dict))
                attrs.append(r_dict)

        return Result.ok(data={
            "geojson": _build_fc(features),
            "count": len(features),
            "analysis_type": "centroid",
            "attributes": attrs,
            "truncated": truncated,
            "params": {"max_rows": _MAX_ROWS},
        })
    except Exception as e:
        return _safe_error(e, "质心提取失败")
