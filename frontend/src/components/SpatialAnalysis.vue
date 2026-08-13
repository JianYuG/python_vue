<template>
  <div class="spatial-analysis">
    <!-- 分析类型选择 -->
    <div class="sa-row">
      <el-select
        v-model="analysisType"
        size="small"
        placeholder="选择分析类型"
        style="width:100%"
        @change="onTypeChange"
      >
        <el-option label="缓冲区分析" value="buffer" />
        <el-option label="最邻近分析" value="nearest" />
        <el-option label="空间查询" value="spatial_query" />
        <el-option label="叠加分析" value="overlay" />
        <el-option label="凸包分析" value="convex_hull" />
        <el-option label="质心提取" value="centroid" />
      </el-select>
    </div>

    <!-- 参数区域 -->
    <div v-if="analysisType" class="sa-params">

      <!-- 图层A（大多数分析都需要） -->
      <div v-if="analysisType !== 'overlay'" class="sa-row">
        <span class="sa-label">选择图层</span>
        <el-select
          v-model="tableA"
          size="small"
          placeholder="请选择入库图层"
          style="width:100%"
          :loading="tablesLoading"
        >
          <el-option
            v-for="t in geomTables"
            :key="t.table_name"
            :label="`${t.original_filename} (${t.row_count}条)`"
            :value="t.table_name"
          />
        </el-select>
      </div>

      <!-- 叠加分析：两个图层 -->
      <template v-if="analysisType === 'overlay'">
        <div class="sa-row">
          <span class="sa-label">图层 A</span>
          <el-select v-model="tableA" size="small" placeholder="选择图层A" style="width:100%" :loading="tablesLoading">
            <el-option v-for="t in geomTables" :key="t.table_name" :label="`${t.original_filename}`" :value="t.table_name" />
          </el-select>
        </div>
        <div class="sa-row">
          <span class="sa-label">图层 B</span>
          <el-select v-model="tableB" size="small" placeholder="选择图层B" style="width:100%" :loading="tablesLoading">
            <el-option v-for="t in geomTables" :key="t.table_name" :label="`${t.original_filename}`" :value="t.table_name" />
          </el-select>
        </div>
        <div class="sa-row">
          <span class="sa-label">叠加方式</span>
          <el-select v-model="overlayOp" size="small" style="width:100%">
            <el-option label="交集（Intersection）" value="intersection" />
            <el-option label="并集（Union）" value="union" />
            <el-option label="差集（Difference）" value="difference" />
          </el-select>
        </div>
      </template>

      <!-- 缓冲区分析参数 -->
      <template v-if="analysisType === 'buffer'">
        <div class="sa-row">
          <span class="sa-label">缓冲距离(米)</span>
          <el-input-number
            v-model="bufferDist"
            :min="1"
            :max="100000"
            :step="100"
            size="small"
            style="width:100%"
            controls-position="right"
          />
        </div>
        <div class="sa-row sa-checkbox-row">
          <el-checkbox v-model="bufferUnion" size="small">合并所有缓冲区</el-checkbox>
        </div>
      </template>

      <!-- 最邻近分析参数 -->
      <template v-if="analysisType === 'nearest'">
        <div class="sa-row">
          <span class="sa-label">查询中心</span>
          <div class="sa-coord-row">
            <el-input
              v-model="nearestLng"
              size="small"
              placeholder="经度"
              style="width:48%"
              :readonly="pickingPoint"
            />
            <el-input
              v-model="nearestLat"
              size="small"
              placeholder="纬度"
              style="width:48%"
              :readonly="pickingPoint"
            />
          </div>
        </div>
        <div class="sa-row">
          <el-button
            size="small"
            :type="pickingPoint ? 'warning' : 'default'"
            style="width:100%"
            @click="togglePickPoint"
          >
            {{ pickingPoint ? '请在地图上点击取点...' : '在地图上拾取坐标' }}
          </el-button>
        </div>
        <div class="sa-row">
          <span class="sa-label">返回条数</span>
          <el-input-number
            v-model="nearestLimit"
            :min="1"
            :max="100"
            size="small"
            style="width:100%"
            controls-position="right"
          />
        </div>
      </template>

      <!-- 空间查询参数 -->
      <template v-if="analysisType === 'spatial_query'">
        <div class="sa-row">
          <span class="sa-label">空间关系</span>
          <el-select v-model="queryRelation" size="small" style="width:100%">
            <el-option label="相交（Intersects）" value="intersects" />
            <el-option label="包含于（Within）" value="within" />
            <el-option label="包含（Contains）" value="contains" />
          </el-select>
        </div>
        <div class="sa-row">
          <span class="sa-label">绘制方式</span>
          <el-radio-group v-model="queryShape" size="small" @change="onQueryShapeChange">
            <el-radio-button value="bbox">矩形框选</el-radio-button>
            <el-radio-button value="polygon">多边形</el-radio-button>
          </el-radio-group>
        </div>
        <div class="sa-row">
          <el-button
            size="small"
            :type="drawingBbox || drawingPolygon ? 'warning' : 'default'"
            style="width:100%"
            @click="toggleDrawQuery"
          >
            <template v-if="queryShape === 'bbox'">
              {{ drawingBbox ? '点击起点，移动预览，再次点击完成（右键/ESC取消）' : '在地图上框选矩形范围' }}
            </template>
            <template v-else>
              {{ drawingPolygon ? '左键逐点点击，双击/右键完成（ESC取消）' : '在地图上绘制多边形' }}
            </template>
          </el-button>
        </div>
        <div v-if="queryShape === 'bbox' && queryBbox.length === 4" class="sa-row sa-bbox-tip">
          已选范围：[{{ queryBbox.map(v => v.toFixed(4)).join(', ') }}]
        </div>
        <div v-if="queryShape === 'polygon' && queryPolygon.length >= 3" class="sa-row sa-bbox-tip">
          已绘制多边形：{{ queryPolygon.length }} 个顶点
        </div>
      </template>

    </div>

    <!-- 执行按钮 -->
    <div class="sa-row sa-actions">
      <el-button
        v-if="!running"
        type="primary"
        size="small"
        style="width:100%"
        :disabled="!analysisType"
        @click="runAnalysis"
      >
        执行分析
      </el-button>
      <el-button
        v-else
        type="danger"
        size="small"
        style="width:100%"
        @click="cancelAnalysis"
      >
        取消分析（{{ runElapsed }}s）
      </el-button>
    </div>

    <!-- 缓冲区分页导航 -->
    <div v-if="showBufferPagination" class="sa-row sa-pagination">
      <span class="sa-pagination-info">
        第 {{ bufferPage }} / {{ bufferTotalPages }} 页（共 {{ bufferTotal }} 条）
      </span>
      <div class="sa-pagination-btns">
        <el-button size="small" :disabled="bufferPage <= 1 || running" @click="loadBufferPage(bufferPage - 1)">上一页</el-button>
        <el-button size="small" :disabled="!bufferHasNext || running" @click="loadBufferPage(bufferPage + 1)">下一页</el-button>
      </div>
    </div>

    <!-- 结果摘要 -->
    <div v-if="resultCount !== null" class="sa-result-bar" :class="{ 'sa-result-empty': resultCount === 0 }">
      <span class="sa-result-count">
        {{ resultCount === 0 ? '分析完成，无结果' : `已渲染 ${resultCount} 条到地图` }}
        <span v-if="resultTruncated" class="sa-truncated-tag" title="结果已截断，请缩小分析范围">已截断</span>
      </span>
      <div class="sa-result-btns">
        <el-button
          v-if="resultAttrs.length"
          link
          type="primary"
          size="small"
          @click="emit('show-attr-table')"
        >属性表</el-button>
        <el-button link type="danger" size="small" @click="clearResult">清除</el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import {
  listGeomTables,
  bufferAnalysis,
  nearestAnalysis,
  spatialQuery,
  overlayAnalysis,
  convexHullAnalysis,
  centroidAnalysis,
} from '../api/spatialAnalysis'

// ─── 暴露给父组件（MapView）的事件 ───────────────────────────────────────────
const emit = defineEmits([
  'analysis-result',      // { geojson, title, analysisType, attributes }
  'clear-result',         // 清除分析结果图层
  'request-pick-point',   // 请求地图上拾取一个点，回调 fn(lng, lat)
  'request-draw-bbox',    // 请求地图上拉框，回调 fn(bbox)
  'cancel-draw-bbox',     // 用户主动取消框选
  'request-draw-polygon', // 请求地图上绘制多边形，回调 fn(coords)
  'cancel-draw-polygon',  // 用户主动取消多边形绘制
  'show-attr-table',      // 请求父组件打开属性表弹框
])

// ─── 图层数据 ─────────────────────────────────────────────────────────────────
const geomTables = ref([])
const tablesLoading = ref(false)

async function loadTables() {
  tablesLoading.value = true
  try {
    const res = await listGeomTables()
    geomTables.value = res.data || []
  } catch (e) {
    // ignore
  } finally {
    tablesLoading.value = false
  }
}

onMounted(loadTables)

// ─── 分析类型与参数 ───────────────────────────────────────────────────────────
const analysisType = ref('')
const tableA = ref('')
const tableB = ref('')

// 缓冲区
const bufferDist = ref(500)
const bufferUnion = ref(false)

// 最邻近
const nearestLng = ref('')
const nearestLat = ref('')
const nearestLimit = ref(5)
const pickingPoint = ref(false)

// 空间查询
const queryRelation = ref('intersects')
const queryShape = ref('bbox')       // 'bbox' | 'polygon'
const queryBbox = ref([])
const queryPolygon = ref([])          // [[lng, lat], ...]
const drawingBbox = ref(false)
const drawingPolygon = ref(false)

// 叠加
const overlayOp = ref('intersection')

// ─── 运行状态 & 结果 ──────────────────────────────────────────────────────────
const running = ref(false)
const resultCount = ref(null)
const resultAttrs = ref([])
const resultTruncated = ref(false)
// 请求版本号：避免快速切换导致旧请求覆盖新结果
let _reqSeq = 0
// AbortController：支持中途取消分析请求
let _abortController = null
// 分析开始时间（用于展示已消耗秒数）
const runStartAt = ref(0)
const runElapsed = ref(0)
let _elapsedTimer = null

// 缓冲区分页状态
const bufferPage = ref(1)
const bufferPageSize = ref(1000)
const bufferTotal = ref(0)
const bufferTotalPages = ref(0)
const bufferHasNext = ref(false)

const showBufferPagination = computed(() =>
  analysisType.value === 'buffer' &&
  !bufferUnion.value &&
  bufferTotalPages.value > 1
)

function _startElapsedTimer() {
  runStartAt.value = Date.now()
  runElapsed.value = 0
  _stopElapsedTimer()
  _elapsedTimer = setInterval(() => {
    runElapsed.value = ((Date.now() - runStartAt.value) / 1000).toFixed(1)
  }, 100)
}

function _stopElapsedTimer() {
  if (_elapsedTimer) {
    clearInterval(_elapsedTimer)
    _elapsedTimer = null
  }
}

function onTypeChange() {
  // 切换类型：重置全部参数，避免上一次的参数残留造成误操作
  loadTables()
  clearResult()
  tableA.value = ''
  tableB.value = ''
  nearestLng.value = ''
  nearestLat.value = ''
  queryBbox.value = []
  queryPolygon.value = []
  queryShape.value = 'bbox'
  pickingPoint.value = false
  drawingBbox.value = false
  drawingPolygon.value = false
  bufferPage.value = 1
  // 取消可能仍激活的地图交互
  emit('cancel-draw-bbox')
  emit('cancel-draw-polygon')
}

// 切换绘制方式时，清零旧形状、取消未完成的交互
function onQueryShapeChange() {
  queryBbox.value = []
  queryPolygon.value = []
  if (drawingBbox.value) {
    drawingBbox.value = false
    emit('cancel-draw-bbox')
  }
  if (drawingPolygon.value) {
    drawingPolygon.value = false
    emit('cancel-draw-polygon')
  }
}

// ─── 地图拾取点 ───────────────────────────────────────────────────────────────
function togglePickPoint() {
  if (pickingPoint.value) {
    pickingPoint.value = false
    return
  }
  pickingPoint.value = true
  emit('request-pick-point', (lng, lat) => {
    nearestLng.value = lng.toFixed(6)
    nearestLat.value = lat.toFixed(6)
    pickingPoint.value = false
  })
}

// ─── 地图框选 bbox ─────────────────────────────────────────────────────────────
function toggleDrawBbox() {
  if (drawingBbox.value) {
    drawingBbox.value = false
    emit('cancel-draw-bbox')
    return
  }
  drawingBbox.value = true
  emit('request-draw-bbox', (bbox) => {
    queryBbox.value = bbox
    drawingBbox.value = false
  })
}

function toggleDrawPolygon() {
  if (drawingPolygon.value) {
    drawingPolygon.value = false
    emit('cancel-draw-polygon')
    return
  }
  drawingPolygon.value = true
  emit('request-draw-polygon', (coords) => {
    // coords: [[lng, lat], ...]
    queryPolygon.value = Array.isArray(coords) ? coords : []
    drawingPolygon.value = false
  })
}

function toggleDrawQuery() {
  if (queryShape.value === 'bbox') {
    toggleDrawBbox()
  } else {
    toggleDrawPolygon()
  }
}

// ─── 执行分析 ─────────────────────────────────────────────────────────────────
async function runAnalysis(_opts = {}) {
  if (!analysisType.value) return

  // 参数校验
  if (analysisType.value !== 'overlay' && !tableA.value) {
    ElMessage.warning('请先选择图层')
    return
  }
  if (analysisType.value === 'overlay') {
    if (!tableA.value || !tableB.value) {
      ElMessage.warning('请选择两个图层')
      return
    }
    if (tableA.value === tableB.value) {
      ElMessage.warning('两个图层不能相同')
      return
    }
  }
  if (analysisType.value === 'nearest') {
    if (!nearestLng.value || !nearestLat.value) {
      ElMessage.warning('请先拾取查询中心点')
      return
    }
  }
  if (analysisType.value === 'spatial_query') {
    if (queryShape.value === 'bbox' && queryBbox.value.length !== 4) {
      ElMessage.warning('请先在地图上框选矩形范围')
      return
    }
    if (queryShape.value === 'polygon' && queryPolygon.value.length < 3) {
      ElMessage.warning('请先在地图上绘制多边形（至少 3 个顶点）')
      return
    }
  }

  running.value = true
  const isPageLoad = _opts.isPageLoad === true
  if (!isPageLoad) clearResult()

  const mySeq = ++_reqSeq

  if (_abortController) _abortController.abort()
  _abortController = new AbortController()
  const signal = _abortController.signal
  const axiosOpts = { signal }

  _startElapsedTimer()

  try {
    let res
    let title = ''

    switch (analysisType.value) {
      case 'buffer': {
        const payload = {
          table_name: tableA.value,
          distance: bufferDist.value,
          union_result: bufferUnion.value,
        }
        if (!bufferUnion.value) {
          payload.page = bufferPage.value
          payload.page_size = bufferPageSize.value
        }
        res = await bufferAnalysis(payload, axiosOpts)
        title = `缓冲区分析 — ${bufferDist.value}m`
        break
      }
      case 'nearest':
        res = await nearestAnalysis({
          table_name: tableA.value,
          lng: parseFloat(nearestLng.value),
          lat: parseFloat(nearestLat.value),
          limit: nearestLimit.value,
        }, axiosOpts)
        title = `最邻近分析 — Top${nearestLimit.value}`
        break
      case 'spatial_query': {
        const payload = {
          table_name: tableA.value,
          relation: queryRelation.value,
        }
        if (queryShape.value === 'bbox') {
          payload.bbox = queryBbox.value
        } else {
          payload.polygon = queryPolygon.value
        }
        res = await spatialQuery(payload, axiosOpts)
        title = `空间查询 — ${queryRelation.value}${queryShape.value === 'polygon' ? '（多边形）' : ''}`
        break
      }
      case 'overlay':
        res = await overlayAnalysis({
          table_a: tableA.value,
          table_b: tableB.value,
          operation: overlayOp.value,
        }, axiosOpts)
        title = `叠加分析 — ${overlayOp.value}`
        break
      case 'convex_hull':
        res = await convexHullAnalysis({ table_name: tableA.value }, axiosOpts)
        title = '凸包分析'
        break
      case 'centroid':
        res = await centroidAnalysis({ table_name: tableA.value }, axiosOpts)
        title = '质心提取'
        break
    }

    if (mySeq !== _reqSeq) return

    const data = res?.data
    if (!data) return

    const geojson = data.geojson
    resultCount.value = data.count || 0
    resultTruncated.value = !!data.truncated

    if (analysisType.value === 'buffer' && data.pagination) {
      bufferPage.value = data.pagination.page || 1
      bufferTotal.value = data.pagination.total || 0
      bufferTotalPages.value = data.pagination.total_pages || 0
      bufferHasNext.value = !!data.pagination.has_next
    }

    if (data.attributes && data.attributes.length) {
      resultAttrs.value = data.attributes
    } else if (geojson?.features?.length) {
      resultAttrs.value = geojson.features
        .map(f => f.properties || {})
        .filter(p => Object.keys(p).length > 0)
    } else {
      resultAttrs.value = []
    }

    if (resultCount.value === 0) {
      ElMessage.info('分析完成，无结果要素')
      return
    }

    if (resultTruncated.value) {
      ElMessage.warning(`${title}完成，结果超出上限已截断，仅返回 ${resultCount.value} 条`)
    } else if (analysisType.value === 'buffer' && bufferTotalPages.value > 1) {
      ElMessage.success(`${title} 第 ${bufferPage.value}/${bufferTotalPages.value} 页完成，本页 ${resultCount.value} 条`)
    } else {
      ElMessage.success(`${title}完成，共 ${resultCount.value} 条结果`)
    }

    emit('analysis-result', {
      geojson,
      title,
      analysisType: analysisType.value,
      attributes: resultAttrs.value,
    })
  } catch (e) {
    if (e?.name === 'CanceledError' || e?.code === 'ERR_CANCELED') {
      ElMessage.info('已取消分析')
    } else {
      ElMessage.error(`分析失败: ${e.message || e}`)
    }
  } finally {
    if (mySeq === _reqSeq) {
      running.value = false
      _stopElapsedTimer()
      _abortController = null
    }
  }
}

// 取消正在执行的分析
function cancelAnalysis() {
  if (_abortController) {
    _abortController.abort()
    _abortController = null
  }
  running.value = false
  _stopElapsedTimer()
}

// 缓冲区翻页
function loadBufferPage(page) {
  if (page < 1 || (bufferTotalPages.value && page > bufferTotalPages.value)) return
  bufferPage.value = page
  runAnalysis({ isPageLoad: true })
}

// ─── 清除结果 ─────────────────────────────────────────────────────────────────
function clearResult() {
  resultCount.value = null
  resultAttrs.value = []
  resultTruncated.value = false
  bufferPage.value = 1
  bufferTotal.value = 0
  bufferTotalPages.value = 0
  bufferHasNext.value = false
  emit('clear-result')
}

// 组件卸载时：取消未完成的请求与定时器
onBeforeUnmount(() => {
  if (_abortController) {
    _abortController.abort()
    _abortController = null
  }
  _stopElapsedTimer()
})

defineExpose({ resultAttrs })
</script>

<style scoped>
.spatial-analysis {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sa-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.sa-label {
  flex-shrink: 0;
  font-size: 12px;
  color: #606266;
  width: 72px;
}

.sa-params {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 2px;
}

.sa-checkbox-row {
  padding-left: 78px;
}

.sa-coord-row {
  display: flex;
  gap: 4%;
  width: 100%;
}

.sa-bbox-tip {
  font-size: 11px;
  color: #909399;
  word-break: break-all;
}

.sa-actions {
  margin-top: 4px;
}

.sa-result-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #f0f9eb;
  border: 1px solid #b3e19d;
  border-radius: 4px;
  padding: 4px 8px;
  margin-top: 4px;
}

.sa-result-count {
  font-size: 12px;
  color: #67c23a;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 6px;
}

.sa-result-empty {
  background: #fdf6ec;
  border-color: #f5dab1;
}

.sa-result-empty .sa-result-count {
  color: #e6a23c;
}

.sa-truncated-tag {
  font-size: 10px;
  padding: 1px 6px;
  background: #f56c6c;
  color: #fff;
  border-radius: 8px;
  font-weight: 500;
}

.sa-result-btns {
  display: flex;
  gap: 4px;
}
</style>
