import request from '../utils/request'

// 空间分析接口默认超时（毫秒）
// 大数据量分析可能耗时较长，独立设置为 60s，覆盖全局 15s
const SPATIAL_TIMEOUT = 60000

/**
 * 统一注入 signal / timeout 的辅助函数
 * @param {object} extra 额外 axios 配置（signal / onUploadProgress 等）
 */
function _cfg(extra = {}) {
  return { timeout: SPATIAL_TIMEOUT, ...extra }
}

/**
 * 获取所有含 geom 字段的入库表列表
 */
export function listGeomTables(opts = {}) {
  return request.get('/api/spatial/tables', _cfg(opts))
}

/**
 * 缓冲区分析（支持分页）
 * @param {object}  payload            请求体
 * @param {string}  payload.table_name 入库表名
 * @param {number}  payload.distance   缓冲距离（米）
 * @param {boolean} payload.union_result 是否合并所有缓冲区
 * @param {number}  payload.page       页码，从 1 开始（union_result=true 时忽略）
 * @param {number}  payload.page_size  每页条数（默认 1000，最大 5000）
 * @param {object}  opts               额外 axios 配置（如 { signal }）
 */
export function bufferAnalysis(payload, opts = {}) {
  return request.post('/api/spatial/buffer', payload, _cfg(opts))
}

/**
 * 最邻近分析
 */
export function nearestAnalysis(payload, opts = {}) {
  return request.post('/api/spatial/nearest', payload, _cfg(opts))
}

/**
 * 空间查询：支持 bbox 或任意多边形（polygon）
 * @param {object}   payload
 * @param {string}   payload.table_name  入库表名
 * @param {number[]} [payload.bbox]      [minx, miny, maxx, maxy]（与 polygon 二选一）
 * @param {number[][]} [payload.polygon] [[lng, lat], ...] 首尾点会自动闭合
 * @param {string}   [payload.relation]  intersects | within | contains
 */
export function spatialQuery(payload, opts = {}) {
  return request.post('/api/spatial/spatial_query', payload, _cfg(opts))
}

/**
 * 叠加分析
 */
export function overlayAnalysis(payload, opts = {}) {
  return request.post('/api/spatial/overlay', payload, _cfg(opts))
}

/**
 * 凸包分析
 */
export function convexHullAnalysis(payload, opts = {}) {
  return request.post('/api/spatial/convex_hull', payload, _cfg(opts))
}

/**
 * 质心提取
 */
export function centroidAnalysis(payload, opts = {}) {
  return request.post('/api/spatial/centroid', payload, _cfg(opts))
}
