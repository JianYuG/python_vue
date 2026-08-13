<template>
  <div class="map-wrapper" :class="{ 'bbox-drawing': isBboxDrawing || isPolygonDrawing }">
    <!-- 地图容器 -->
    <div ref="mapContainer" class="map-container"></div>

    <!-- 左上角：搜索面板 -->
    <div class="top-left">
      <SearchPanel @locate="onSearchLocate" @search-result="onSearchResult" @search-close="onSearchClose" @xzqh-locate="onXzqhLocate" />
    </div>

    <!-- 右上角：工具箱 -->
    <div class="top-right">
      <div class="toolbox-wrapper">
        <button class="toolbox-btn" title="工具箱" @click="toolboxVisible = !toolboxVisible">
          <svg viewBox="0 0 24 24" fill="currentColor" width="18" height="18">
            <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14.75.75 0 0 1-.14 1.49.74.74 0 0 1-.47-.17A8.5 8.5 0 1 0 20.5 12c0-.23 0-.45-.02-.67a.75.75 0 0 1 1.5-.08l.02.75zm-3.85-7.62a.75.75 0 0 1 .15 1.05l-5.5 7.5a.75.75 0 0 1-1.1.12l-3-2.5a.75.75 0 0 1 .96-1.15l2.38 1.98 5.06-6.9a.75.75 0 0 1 1.05-.1z"/>
            <path d="M4 4h4v4H4zm6 0h4v4h-4zm6 0h4v4h-4zM4 10h4v4H4zm6 0h4v4h-4zm6 0h4v4h-4zM4 16h4v4H4zm6 0h4v4h-4zm6 0h4v4h-4z" opacity="0.3"/>
          </svg>
          <span>工具箱</span>
        </button>
        <transition name="toolbox-fade">
          <div v-show="toolboxVisible" class="toolbox-panel" :class="{ 'toolbox-panel--drawing': isBboxDrawing || isPolygonDrawing }">
            <div class="toolbox-section">
              <div class="toolbox-header">
                <span class="toolbox-title">绘制工具</span>
              </div>
              <DrawToolbar ref="drawToolbarRef" :map="map" @draw-end="onDrawEnd" />
            </div>
            <div class="toolbox-section">
              <div class="toolbox-header">
                <span class="toolbox-title">测量工具</span>
              </div>
              <MeasureTool ref="measureToolRef" :map="map" />
            </div>
            <div class="toolbox-section">
              <div class="toolbox-header">
                <span class="toolbox-title">数据导入</span>
              </div>
              <DataImport ref="dataImportRef" :map="map" :has-imported-data="hasImportedData" @import-features="onImportFeatures" @clear-import="onClearImport" />
            </div>
            <div class="toolbox-section">
              <div class="toolbox-header">
                <span class="toolbox-title">文件管理</span>
              </div>
              <FileManager />
            </div>
            <div class="toolbox-section">
              <div class="toolbox-header">
                <span class="toolbox-title">数据入库</span>
              </div>
              <DataIngest />
            </div>
            <div class="toolbox-section">
              <div class="toolbox-header">
                <span class="toolbox-title">空间分析</span>
              </div>
              <SpatialAnalysis
                @analysis-result="onAnalysisResult"
                @clear-result="onClearAnalysisResult"
                @request-pick-point="onRequestPickPoint"
                @request-draw-bbox="onRequestDrawBbox"
                @cancel-draw-bbox="_cancelDrawBbox"
                @request-draw-polygon="onRequestDrawPolygon"
                @cancel-draw-polygon="_cancelDrawPolygon"
                @show-attr-table="analysisAttrVisible = true"
              />
            </div>
          </div>
        </transition>
      </div>
    </div>

    <!-- 右下角：地图控制按钮（放大/缩小/图层）+ 底图切换 -->
    <div class="right-controls">
      <!-- 放大缩小与图层控制 -->
      <MapControls ref="mapControlsRef" :map="map" @feature-click="onFeatureClick" @feature-close="featureDetail.visible = false; _detailCoord = null" @edit-props="onEditProps" @edit-save="onEditSave" @edit-delete="onEditDelete" />

      <!-- 底图切换：只显示一个按鈕，展示当前未激活的底图缩略图，点击即切换 -->
      <div class="layer-switcher">
        <!-- 当前为电子图，显示影像预览，点击切换到影像 -->
        <div
          v-if="currentBaseLayer === 'vec'"
          class="layer-item"
          title="切换到影像地图"
          @click="switchBaseLayer('img')"
        >
          <img :src="imgLayerImg" alt="影像地图" />
          <span class="layer-tag">影像</span>
        </div>
        <!-- 当前为影像图，显示电子预览，点击切换到电子 -->
        <div
          v-else
          class="layer-item"
          title="切换到电子地图"
          @click="switchBaseLayer('vec')"
        >
          <img :src="vecLayerImg" alt="电子地图" />
          <span class="layer-tag">电子</span>
        </div>
      </div>
    </div>

    <!-- 要素详情面板（跟随点击位置） -->
    <transition name="detail-fade">
      <div
        v-if="featureDetail.visible"
        class="feature-detail-popup"
        :style="{ left: featureDetail.x + 'px', top: featureDetail.y + 'px' }"
      >
        <div class="fdp-header">
          <span class="fdp-title">要素详情</span>
          <button class="fdp-close" @click="featureDetail.visible = false; _detailCoord = null">×</button>
        </div>
        <div class="fdp-body">
          <div class="fdp-row">
            <span class="fdp-label">名称</span>
            <span class="fdp-value">{{ featureDetail.data.name || '—' }}</span>
          </div>
          <div class="fdp-row">
            <span class="fdp-label">类型</span>
            <span class="fdp-value">{{ featureTypeLabel(featureDetail.data.type) }}</span>
          </div>
          <div class="fdp-row">
            <span class="fdp-label">行政区划</span>
            <span class="fdp-value">{{ featureDetail.data.xzqhname || '—' }}</span>
          </div>
          <div class="fdp-row">
            <span class="fdp-label">区划代码</span>
            <span class="fdp-value">{{ featureDetail.data.code || '—' }}</span>
          </div>
          <div class="fdp-row">
            <span class="fdp-label">地址</span>
            <span class="fdp-value">{{ featureDetail.data.address || '—' }}</span>
          </div>
          <div class="fdp-row">
            <span class="fdp-label">备注</span>
            <span class="fdp-value">{{ featureDetail.data.remark || '—' }}</span>
          </div>
          <div class="fdp-row">
            <span class="fdp-label">创建人</span>
            <span class="fdp-value">{{ featureDetail.data.createdBy || '—' }}</span>
          </div>
          <!-- 附件列表 -->
          <div v-if="featureAttachments.length" class="fdp-section">
            <div class="fdp-section-title">附件</div>
            <div class="fdp-attachment-list">
              <div v-for="att in featureAttachments" :key="att.id" class="fdp-att-item">
                <div class="fdp-att-info">
                  <span class="fdp-att-icon">{{ attIcon(att.file_type) }}</span>
                  <span class="fdp-att-name" :title="att.filename">{{ att.filename }}</span>
                  <span class="fdp-att-size">({{ formatSize(att.file_size) }})</span>
                </div>
                <div class="fdp-att-actions">
                  <el-button v-if="att.previewable" link type="primary" size="small" @click="previewAttachment(att)">预览</el-button>
                  <el-button link type="primary" size="small" @click="downloadAttachment(att)">下载</el-button>
                </div>
              </div>
            </div>
          </div>
          <div v-else class="fdp-row">
            <span class="fdp-label">附件</span>
            <span class="fdp-value">暂无附件</span>
          </div>
        </div>
      </div>
    </transition>

    <!-- 图片预览对话框 -->
    <el-dialog v-model="imagePreviewVisible" title="图片预览" width="auto" :max-width="800">
      <img :src="imagePreviewUrl" style="max-width:100%;max-height:600px;display:block;margin:auto" />
    </el-dialog>

    <!-- 左下角：经纬度与层级信息 -->
    <div class="coord-bar">
      <span class="coord-item">经度: {{ coordInfo.lng }}</span>
      <span class="coord-sep">|</span>
      <span class="coord-item">纬度: {{ coordInfo.lat }}</span>
      <span class="coord-sep">|</span>
      <span class="coord-item">层级: {{ coordInfo.zoom }}</span>
    </div>

    <!-- 左下角：AI 对话入口 + 对话面板 -->
    <button
      class="ai-entry-btn"
      :class="{ 'ai-entry-btn--active': aiChatVisible }"
      :title="aiChatVisible ? '收起 AI 助手' : 'AI 助手'"
      @click="aiChatVisible = !aiChatVisible"
    >
      <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor">
        <path d="M12 2a2 2 0 0 1 2 2v1h1a5 5 0 0 1 5 5v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5v-5a5 5 0 0 1 5-5h1V4a2 2 0 0 1 2-2zm-2.5 9a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm5 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z"/>
      </svg>
      <span>AI 助手</span>
    </button>
    <AiChatDialog v-model="aiChatVisible" />

    <!-- 属性填写弹窗 -->
    <FeatureFormDialog
      ref="formDialogRef"
      v-model="dialogVisible"
      :draw-type="pendingFeature.type"
      :edit-data="editingFeature.data"
      @submit="onFormSubmit"
      @cancel="onFormCancel"
    />

    <!-- 导入数据属性查看弹框 -->
    <el-dialog
      v-model="importAttrVisible"
      title="要素属性"
      width="600px"
      class="attr-dialog"
    >
      <el-table :data="importAttrData" max-height="400" border size="small" stripe>
        <el-table-column v-for="col in importAttrColumns" :key="col" :prop="col" :label="col" min-width="120" show-overflow-tooltip />
      </el-table>
      <template #footer>
        <el-button @click="importAttrVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 空间分析结果属性表弹框 -->
    <el-dialog
      v-model="analysisAttrVisible"
      title="分析结果属性表"
      width="700px"
      class="attr-dialog analysis-attr-dialog"
    >
      <div style="font-size:12px;color:#909399;margin-bottom:6px;">&#128161; 点击行可定位到地图对应要素</div>
      <el-table
        :data="analysisAttrData"
        max-height="430"
        border
        size="small"
        stripe
        highlight-current-row
        style="cursor:pointer"
        @row-click="onAnalysisAttrRowClick"
      >
        <el-table-column
          v-for="col in analysisAttrColumns"
          :key="col"
          :prop="col"
          :label="col"
          min-width="120"
          show-overflow-tooltip
        />
      </el-table>
      <template #footer>
        <span style="font-size:12px;color:#909399;margin-right:auto">共 {{ analysisAttrData.length }} 条</span>
        <el-button @click="analysisAttrVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, shallowRef, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { markRaw } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import Map from 'ol/Map'
import View from 'ol/View'
import { transformExtent } from 'ol/proj'
import VectorLayer from 'ol/layer/Vector'
import VectorSource from 'ol/source/Vector'
import Feature from 'ol/Feature'
import WKT from 'ol/format/WKT'
import { Style, Fill, Stroke, Circle as CircleStyle, Text } from 'ol/style'
import {
  createVecLayer,
  createCvaLayer,
  createImgLayer,
  createCiaLayer,
  getProjection4490
} from '../utils/tdtLayers'
import DrawToolbar from '../components/DrawToolbar.vue'
import MeasureTool from '../components/MeasureTool.vue'
import DataImport from '../components/DataImport.vue'
import DataIngest from '../components/DataIngest.vue'
import SpatialAnalysis from '../components/SpatialAnalysis.vue'
import FileManager from '../components/FileManager.vue'
import FeatureFormDialog from '../components/FeatureFormDialog.vue'
import SearchPanel from '../components/SearchPanel.vue'
import MapControls from '../components/MapControls.vue'
import AiChatDialog from '../components/AiChatDialog.vue'
import GeoJSON from 'ol/format/GeoJSON'
import Polygon from 'ol/geom/Polygon'
import DoubleClickZoom from 'ol/interaction/DoubleClickZoom'
import { createFeature, updateFeature, deleteFeature } from '../api/feature'
import { uploadAttachments, listAttachments, getAttachmentDownloadUrl, deleteAttachment } from '../api/attachment'

// 导入图层切换图标
import vecLayerImg from '../assets/images/vec-layer.svg'
import imgLayerImg from '../assets/images/img-layer.svg'

const mapContainer = ref(null)
// shallowRef 避免 Vue 对 OL Map 对象做深度代理（深代理会破坏 OL 内部方法）
const map = shallowRef(null)
const drawToolbarRef = ref(null)
const mapControlsRef = ref(null)
const measureToolRef = ref(null)
const dataImportRef = ref(null)
const toolboxVisible = ref(false)

// 图层实例
let vecLayer = null
let cvaLayer = null
let imgLayer = null
let ciaLayer = null

// 当前底图类型
const currentBaseLayer = ref('vec')

// 弹窗状态
const dialogVisible = ref(false)
const pendingFeature = reactive({ type: 0, geometry: '' })

// 编辑模式状态
const editingFeature = reactive({ data: null })  // 编辑属性时存放要素数据

// 要素详情面板状态
const featureDetail = reactive({ visible: false, x: 0, y: 0, data: {} })
// 记录点击时的地理坐标（地图移动时重新计算像素位置）
let _detailCoord = null

// 要素附件列表
const featureAttachments = ref([])

// 图片预览
const imagePreviewVisible = ref(false)
const imagePreviewUrl = ref('')

// 左下角坐标信息
const coordInfo = reactive({ lng: '—', lat: '—', zoom: '—' })

// ========== 导入数据管理（MapView 层面，不受工具箱 v-if 销毁影响） ==========
const hasImportedData = ref(false)
const importAttrVisible = ref(false)
const importAttrColumns = ref([])
const importAttrData = ref([])

// 已导入图层列表（模块级变量，持久存在）
const _importedLayers = []
let _importClickHandler = null

// ========== 空间分析结果图层管理 ==========
let _analysisLayer = null
let _analysisFeatures = []       // 缓存分析结果 OL features，用于属性表定位
let _highlightedFeature = null   // 当前高亮的 feature
let _highlightOriginalStyle = null // 高亮前的原始样式（用于还原）
let _pickPointCallback = null  // 地图拾取点回调
let _pickingActive = false     // 标记当前正在拾取点（用于工具箱关闭保护）
let _drawBboxCallback = null   // 框选结果回调
let _drawBboxStart = null      // 框选起点（像素坐标 [x, y]）
let _drawBboxLayer = null      // 框选过程/结果可视化图层
let _drawBboxJustFinished = false // 标记框选刚刚完成，用于阻止误关闭工具箱
const isBboxDrawing = ref(false) // 框选进行中：隐藏面板但保留组件状态
// —— 多边形绘制（空间查询任意多边形范围）——
let _drawPolygonCallback = null    // 多边形结果回调 fn(coords: [[lng,lat],...])
let _drawPolygonVertices = []      // 已确定的顶点 [[lng,lat],...] EPSG:4490
let _drawPolygonMouseCoord = null  // 当前鼠标位置（用于预览临时边）
let _drawPolygonLayer = null       // 多边形绘制预览图层
let _drawPolygonJustFinished = false
let _drawPolygonDblZoomInteraction = null // 绘制期间移除的双击缩放交互（结束后恢复）
const isPolygonDrawing = ref(false)

const analysisAttrVisible = ref(false)
const analysisAttrData = ref([])
const analysisAttrColumns = ref([])

// AI 对话面板开关
const aiChatVisible = ref(false)

// 导入数据默认样式
const IMPORT_STYLE = markRaw(new Style({
  fill: new Fill({ color: 'rgba(64, 158, 255, 0.25)' }),
  stroke: new Stroke({ color: '#409eff', width: 2 }),
  image: new CircleStyle({
    radius: 6,
    fill: new Fill({ color: '#409eff' }),
    stroke: new Stroke({ color: '#fff', width: 2 })
  })
}))

/** DataImport 解析完成后的回调：创建图层、定位、注册点击 */
function onImportFeatures({ features, count }) {
  if (!map.value) return

  const source = markRaw(new VectorSource({ features }))
  const layer = markRaw(new VectorLayer({
    source,
    style: IMPORT_STYLE,
    zIndex: 60
  }))
  map.value.addLayer(layer)
  _importedLayers.push({ layer, source })

  // 定位到数据范围
  const extent = source.getExtent()
  if (extent && isFinite(extent[0])) {
    map.value.getView().fit(extent, { padding: [80, 80, 80, 80], duration: 800, maxZoom: 16 })
  }

  hasImportedData.value = true

  // 注册点击查看属性（只注册一次）
  if (!_importClickHandler) {
    _importClickHandler = (evt) => {
      if (!map.value) return
      let hitFeature = null
      map.value.forEachFeatureAtPixel(evt.pixel, (feature, layer) => {
        if (!hitFeature && _importedLayers.some(il => il.layer === layer)) {
          hitFeature = feature
        }
      })
      if (hitFeature) {
        showImportFeatureAttr(hitFeature)
      }
    }
    map.value.on('singleclick', _importClickHandler)
  }
}

/** 显示导入要素属性 */
function showImportFeatureAttr(feature) {
  const fprops = feature.getProperties()
  const keys = Object.keys(fprops).filter(k => k !== 'geometry')
  if (!keys.length) {
    ElMessage.info('该要素无属性数据')
    return
  }
  importAttrColumns.value = keys
  importAttrData.value = [fprops]
  importAttrVisible.value = true
}

/** 清除所有导入数据 */
function onClearImport() {
  if (!map.value) return
  for (const { layer } of _importedLayers) {
    map.value.removeLayer(layer)
  }
  _importedLayers.length = 0
  if (_importClickHandler) {
    map.value.un('singleclick', _importClickHandler)
    _importClickHandler = null
  }
  hasImportedData.value = false
  importAttrVisible.value = false
  ElMessage.success('已清除导入数据')
}

// ========== 空间分析样式 ==========
const ANALYSIS_STYLE = markRaw(new Style({
  fill: new Fill({ color: 'rgba(255, 87, 34, 0.3)' }),
  stroke: new Stroke({ color: '#ff5722', width: 2.5 }),
  image: new CircleStyle({
    radius: 6,
    fill: new Fill({ color: '#ff5722' }),
    stroke: new Stroke({ color: '#fff', width: 2 })
  })
}))

// 高亮样式：黄色边框，大范围高亮
const ANALYSIS_HIGHLIGHT_STYLE = markRaw(new Style({
  fill: new Fill({ color: 'rgba(255, 215, 0, 0.45)' }),
  stroke: new Stroke({ color: '#ffd700', width: 3.5 }),
  image: new CircleStyle({
    radius: 9,
    fill: new Fill({ color: '#ffd700' }),
    stroke: new Stroke({ color: '#fff', width: 2.5 })
  })
}))

const _geoJsonFormat = markRaw(new GeoJSON())

/**
 * 空间分析结果回调：将 GeoJSON FeatureCollection 渲染到地图并展示属性表
 */
function onAnalysisResult({ geojson, title, analysisType, attributes }) {
  if (!map.value || !geojson) return

  // 清除旧的分析图层
  _clearAnalysisLayer()

  // 解析 GeoJSON 为 OL Feature
  let features = []
  try {
    features = _geoJsonFormat.readFeatures(geojson, {
      dataProjection: 'EPSG:4326',
      featureProjection: 'EPSG:4490'
    })
  } catch (e) {
    console.warn('分析结果 GeoJSON 解析失败:', e)
    return
  }

  if (!features.length) return

  // 给每个 feature 打上行索引，并缓存到模块变量
  features.forEach((f, i) => f.set('_rowIndex', i))
  _analysisFeatures = features

  const source = markRaw(new VectorSource({ features: features.map(f => markRaw(f)) }))
  _analysisLayer = markRaw(new VectorLayer({
    source,
    style: ANALYSIS_STYLE,
    zIndex: 70
  }))
  map.value.addLayer(_analysisLayer)

  // 定位到结果范围
  const extent = source.getExtent()
  if (extent && isFinite(extent[0])) {
    map.value.getView().fit(extent, { padding: [80, 80, 80, 80], duration: 800, maxZoom: 16 })
  }

  // 构建属性表数据（属性行带上 _rowIndex 用于定位）
  if (attributes && attributes.length) {
    // 属性行注入 _rowIndex
    analysisAttrData.value = attributes.map((a, i) => ({ ...a, _rowIndex: i }))
    const cols = Object.keys(attributes[0] || {}).filter(k => k !== '_rowIndex')
    analysisAttrColumns.value = cols
  } else {
    const props = features.map((f, i) => {
      const p = f.getProperties()
      const { geometry, _rowIndex, ...rest } = p
      return { ...rest, _rowIndex: i }
    }).filter(p => Object.keys(p).length > 1)
    analysisAttrData.value = props
    const cols = props.length ? Object.keys(props[0]).filter(k => k !== '_rowIndex') : []
    analysisAttrColumns.value = cols
  }

  // 数据设置完毕后自动弹出属性表
  if (analysisAttrData.value.length > 0) {
    nextTick(() => {
      analysisAttrVisible.value = true
    })
  }
}

/**
 * 属性表点击行：高亮对应 feature 并定位到该要素
 */
function onAnalysisAttrRowClick(row) {
  const idx = row._rowIndex
  if (idx === undefined || !_analysisFeatures[idx] || !map.value) return

  const feature = _analysisFeatures[idx]

  // 还原上一个高亮
  if (_highlightedFeature && _highlightedFeature !== feature) {
    _highlightedFeature.setStyle(null) // null = 使用图层默认样式
    _highlightedFeature = null
  }

  // 高亮当前 feature
  feature.setStyle(ANALYSIS_HIGHLIGHT_STYLE)
  _highlightedFeature = feature

  // 定位到该 feature
  const geom = feature.getGeometry()
  if (!geom) return
  const featureExtent = geom.getExtent()
  if (!featureExtent || !isFinite(featureExtent[0])) return

  // 点要素 fly to 中心，面/线要素 fit extent
  const geomType = geom.getType()
  if (geomType === 'Point' || geomType === 'MultiPoint') {
    const center = geom.getCoordinates ? geom.getCoordinates() : [
      (featureExtent[0] + featureExtent[2]) / 2,
      (featureExtent[1] + featureExtent[3]) / 2
    ]
    const pt = geomType === 'Point' ? center : center[0]
    map.value.getView().animate({ center: pt, zoom: Math.max(map.value.getView().getZoom(), 14), duration: 600 })
  } else {
    map.value.getView().fit(featureExtent, { padding: [120, 120, 120, 120], duration: 600, maxZoom: 18 })
  }
}

function _clearAnalysisLayer() {
  if (_highlightedFeature) {
    _highlightedFeature.setStyle(null)
    _highlightedFeature = null
  }
  _highlightOriginalStyle = null
  _analysisFeatures = []
  if (_analysisLayer && map.value) {
    map.value.removeLayer(_analysisLayer)
    _analysisLayer = null
  }
}

/** 清除分析结果（由 SpatialAnalysis 组件触发） */
function onClearAnalysisResult() {
  _clearAnalysisLayer()
  analysisAttrVisible.value = false
  analysisAttrData.value = []
  analysisAttrColumns.value = []
  _cancelPickPoint()
  _cancelDrawBbox()
  _cancelDrawPolygon()
}

/**
 * 地图单点拾取：SpatialAnalysis 组件请求在地图上拾取一个坐标点
 */
function onRequestPickPoint(callback) {
  _cancelDrawBbox()
  _cancelPickPoint()
  _pickPointCallback = callback
  _pickingActive = true
  // 工具箱面板穿透，让 singleclick 能落在地图 canvas 上
  const toolboxPanel = document.querySelector('.toolbox-panel')
  if (toolboxPanel) toolboxPanel.style.pointerEvents = 'none'
  // 改变鼠标样式提示用户
  if (mapContainer.value) mapContainer.value.style.cursor = 'crosshair'
  map.value.once('singleclick', _handlePickPoint)
}

function _handlePickPoint(evt) {
  if (mapContainer.value) mapContainer.value.style.cursor = ''
  // 恢复工具箱面板交互
  const toolboxPanel = document.querySelector('.toolbox-panel')
  if (toolboxPanel) toolboxPanel.style.pointerEvents = ''
  const coord = evt.coordinate // [lng, lat] in EPSG:4490
  const cb = _pickPointCallback
  _pickPointCallback = null  // 先清空，再调用，避免 outsideClick 误判
  // 延迟重置 _pickingActive，确保当前 click 事件的 outsideClick 检查通过
  setTimeout(() => { _pickingActive = false }, 100)
  if (cb) {
    cb(coord[0], coord[1])
  }
}

function _cancelPickPoint() {
  if (_pickPointCallback || _pickingActive) {
    map.value?.un('singleclick', _handlePickPoint)
    _pickPointCallback = null
    _pickingActive = false
    if (mapContainer.value) mapContainer.value.style.cursor = ''
    const toolboxPanel = document.querySelector('.toolbox-panel')
    if (toolboxPanel) toolboxPanel.style.pointerEvents = ''
  }
}

/**
 * 地图框选 bbox：SpatialAnalysis 组件请求在地图上拉框选择范围
 *
 * 采用 pointerdown/move/up 自定义实现，避免 DragBox 与 DragPan/工具箱面板的交互冲突。
 * 用户既可以在地图上拖拽框选，也可以点击两个对角点完成框选。
 */
function onRequestDrawBbox(callback) {
  _cancelPickPoint()
  _cancelDrawBbox()
  _drawBboxCallback = callback

  // 框选期间：用 CSS 隐藏面板（visibility:hidden + pointer-events:none），组件不销毁，状态保留
  isBboxDrawing.value = true
  if (mapContainer.value) mapContainer.value.style.cursor = 'crosshair'

  // 创建临时框选预览图层
  const source = markRaw(new VectorSource())
  _drawBboxLayer = markRaw(new VectorLayer({
    source,
    style: new Style({
      fill: new Fill({ color: 'rgba(64, 158, 255, 0.2)' }),
      stroke: new Stroke({ color: '#409eff', width: 2, lineDash: [6, 4] })
    }),
    zIndex: 100
  }))
  map.value?.addLayer(_drawBboxLayer)

  // 交互方式：点击起点 → 移动鼠标预览矩形 → 再次点击确定终点（右键/ESC 取消）
  mapContainer.value?.addEventListener('click', _handleBboxClick)
  mapContainer.value?.addEventListener('mousemove', _handleBboxMouseMove)
  mapContainer.value?.addEventListener('contextmenu', _handleBboxCancel)
  document.addEventListener('keydown', _handleBboxKeydown)
}

/**
 * 第一次点击：设置起点；第二次点击：确定终点完成框选
 */
function _handleBboxClick(e) {
  if (!_drawBboxCallback) return
  if (e.button !== 0 && e.type === 'click') {
    // 非左键忽略
    return
  }
  e.preventDefault()
  e.stopPropagation()

  if (!_drawBboxStart) {
    // 第一次点击：记录起点像素坐标
    _drawBboxStart = [e.clientX, e.clientY]
  } else {
    // 第二次点击：完成框选
    _finishBboxDraw(e.clientX, e.clientY)
  }
}

/**
 * 鼠标移动：若已有起点则实时预览矩形
 */
function _handleBboxMouseMove(e) {
  if (!_drawBboxStart || !_drawBboxLayer || !map.value) return
  const startCoord = map.value.getCoordinateFromPixel(
    _clientToMapPixel(_drawBboxStart[0], _drawBboxStart[1])
  )
  const endCoord = map.value.getCoordinateFromPixel(
    _clientToMapPixel(e.clientX, e.clientY)
  )
  if (!startCoord || !endCoord) return
  const [minX, maxX] = startCoord[0] < endCoord[0] ? [startCoord[0], endCoord[0]] : [endCoord[0], startCoord[0]]
  const [minY, maxY] = startCoord[1] < endCoord[1] ? [startCoord[1], endCoord[1]] : [endCoord[1], startCoord[1]]
  const coords = [[[minX, minY], [maxX, minY], [maxX, maxY], [minX, maxY], [minX, minY]]]
  const feature = new Feature(new Polygon(coords))
  const source = _drawBboxLayer.getSource()
  source.clear()
  source.addFeature(feature)
}

/** 右键取消框选 */
function _handleBboxCancel(e) {
  e.preventDefault()
  _cancelDrawBbox()
}

/** ESC 键取消框选 */
function _handleBboxKeydown(e) {
  if (e.key === 'Escape') {
    _cancelDrawBbox()
  }
}

/** 完成框选，计算 extent 并回调 */
function _finishBboxDraw(endClientX, endClientY) {
  if (!_drawBboxStart || !_drawBboxCallback || !map.value) return

  const startCoord = map.value.getCoordinateFromPixel(
    _clientToMapPixel(_drawBboxStart[0], _drawBboxStart[1])
  )
  const endCoord = map.value.getCoordinateFromPixel(
    _clientToMapPixel(endClientX, endClientY)
  )

  // 清理事件监听
  mapContainer.value?.removeEventListener('click', _handleBboxClick)
  mapContainer.value?.removeEventListener('mousemove', _handleBboxMouseMove)
  mapContainer.value?.removeEventListener('contextmenu', _handleBboxCancel)
  document.removeEventListener('keydown', _handleBboxKeydown)

  _drawBboxStart = null
  if (mapContainer.value) mapContainer.value.style.cursor = ''

  if (!startCoord || !endCoord) return
  const extent = [
    Math.min(startCoord[0], endCoord[0]),
    Math.min(startCoord[1], endCoord[1]),
    Math.max(startCoord[0], endCoord[0]),
    Math.max(startCoord[1], endCoord[1])
  ]

  // 框选完成：先调用回调写入 bbox，再恢复面板显示
  const cb = _drawBboxCallback
  _drawBboxCallback = null
  if (cb) cb(extent)

  // 恢复面板显示（标记框选刚完成，阻止 outsideClick 在本次 click 事件中误关闭）
  _drawBboxJustFinished = true
  isBboxDrawing.value = false
  setTimeout(() => { _drawBboxJustFinished = false }, 300)
}

/** 将 clientX/Y 转换为 OL 地图像素坐标 */
function _clientToMapPixel(clientX, clientY) {
  if (!mapContainer.value) return [0, 0]
  const rect = mapContainer.value.getBoundingClientRect()
  return [clientX - rect.left, clientY - rect.top]
}

function _clearDrawBboxLayer() {
  if (_drawBboxLayer) {
    map.value?.removeLayer(_drawBboxLayer)
    _drawBboxLayer = null
  }
}

function _cancelDrawBbox() {
  _drawBboxStart = null
  _drawBboxCallback = null
  _drawBboxJustFinished = false
  isBboxDrawing.value = false
  // 移除原生 DOM 事件
  mapContainer.value?.removeEventListener('click', _handleBboxClick)
  mapContainer.value?.removeEventListener('mousemove', _handleBboxMouseMove)
  mapContainer.value?.removeEventListener('contextmenu', _handleBboxCancel)
  document.removeEventListener('keydown', _handleBboxKeydown)
  _clearDrawBboxLayer()

  if (mapContainer.value) mapContainer.value.style.cursor = ''
}

/**
 * 空间查询任意多边形绘制：SpatialAnalysis 组件请求在地图上逐点绘制多边形
 * 
 * 交互：左键逐点点击添加顶点，双击完成（至少 3 顶点），右键/ESC 取消。
 * 回调参数：coords = [[lng,lat],...]（EPSG:4490，不含闭合重复点）
 */
function onRequestDrawPolygon(callback) {
  _cancelPickPoint()
  _cancelDrawBbox()
  _cancelDrawPolygon()
  _drawPolygonCallback = callback
  _drawPolygonVertices = []
  _drawPolygonMouseCoord = null
  isPolygonDrawing.value = true

  if (mapContainer.value) mapContainer.value.style.cursor = 'crosshair'

  // 临时移除 DoubleClickZoom 交互，避免双击完成时地图同时放大
  if (map.value) {
    map.value.getInteractions().forEach((intr) => {
      if (intr instanceof DoubleClickZoom) {
        _drawPolygonDblZoomInteraction = intr
      }
    })
    if (_drawPolygonDblZoomInteraction) {
      map.value.removeInteraction(_drawPolygonDblZoomInteraction)
    }
  }

  // 创建预览图层
  const source = markRaw(new VectorSource())
  _drawPolygonLayer = markRaw(new VectorLayer({
    source,
    style: new Style({
      fill: new Fill({ color: 'rgba(103, 194, 58, 0.2)' }),
      stroke: new Stroke({ color: '#67c23a', width: 2, lineDash: [6, 4] })
    }),
    zIndex: 100
  }))
  map.value?.addLayer(_drawPolygonLayer)

  mapContainer.value?.addEventListener('click', _handlePolygonClick)
  mapContainer.value?.addEventListener('mousemove', _handlePolygonMouseMove)
  mapContainer.value?.addEventListener('dblclick', _handlePolygonDblClick)
  mapContainer.value?.addEventListener('contextmenu', _handlePolygonCancel)
  document.addEventListener('keydown', _handlePolygonKeydown)
}

/** 左键单击追加顶点 */
function _handlePolygonClick(e) {
  if (!_drawPolygonCallback) return
  if (e.button !== 0) return
  e.preventDefault()
  e.stopPropagation()
  const coord = map.value?.getCoordinateFromPixel(_clientToMapPixel(e.clientX, e.clientY))
  if (!coord) return
  // 避免同一位置重复添加（双击时会触发两次 click）
  const last = _drawPolygonVertices[_drawPolygonVertices.length - 1]
  if (last && Math.abs(last[0] - coord[0]) < 1e-9 && Math.abs(last[1] - coord[1]) < 1e-9) {
    return
  }
  _drawPolygonVertices.push([coord[0], coord[1]])
  _redrawPolygonPreview()
}

/** 鼠标移动：实时预览临时多边形 */
function _handlePolygonMouseMove(e) {
  if (!_drawPolygonLayer || !map.value) return
  const coord = map.value.getCoordinateFromPixel(_clientToMapPixel(e.clientX, e.clientY))
  if (!coord) return
  _drawPolygonMouseCoord = coord
  _redrawPolygonPreview()
}

/** 重绘预览（已确定顶点 + 当前鼠标位置） */
function _redrawPolygonPreview() {
  if (!_drawPolygonLayer) return
  const source = _drawPolygonLayer.getSource()
  source.clear()
  const ring = _drawPolygonVertices.slice()
  if (_drawPolygonMouseCoord && ring.length >= 1) {
    ring.push(_drawPolygonMouseCoord)
  }
  if (ring.length >= 2) {
    // 自动闭合（仅预览，不修改 _drawPolygonVertices）
    ring.push(ring[0])
    const feature = new Feature(new Polygon([ring]))
    source.addFeature(feature)
  }
}

/** 双击完成绘制 */
function _handlePolygonDblClick(e) {
  if (!_drawPolygonCallback) return
  e.preventDefault()
  e.stopPropagation()
  _finishPolygonDraw()
}

/** 右键取消 */
function _handlePolygonCancel(e) {
  e.preventDefault()
  _cancelDrawPolygon()
}

/** ESC 取消 */
function _handlePolygonKeydown(e) {
  if (e.key === 'Escape') _cancelDrawPolygon()
}

/** 完成多边形绘制：验证顶点数 → 回调 → 清理 */
function _finishPolygonDraw() {
  const cb = _drawPolygonCallback
  const verts = _drawPolygonVertices.slice()

  // 双击时最后一次 click 可能已把当前位置加进去，但即使没有也成立：
  // 只需 verts.length >= 3 即可形成合法多边形
  if (!cb || verts.length < 3) {
    ElMessage.warning('多边形至少需要 3 个顶点')
    _cancelDrawPolygon()
    return
  }

  // 清理事件监听、图层、状态
  mapContainer.value?.removeEventListener('click', _handlePolygonClick)
  mapContainer.value?.removeEventListener('mousemove', _handlePolygonMouseMove)
  mapContainer.value?.removeEventListener('dblclick', _handlePolygonDblClick)
  mapContainer.value?.removeEventListener('contextmenu', _handlePolygonCancel)
  document.removeEventListener('keydown', _handlePolygonKeydown)

  _drawPolygonCallback = null
  _drawPolygonVertices = []
  _drawPolygonMouseCoord = null
  isPolygonDrawing.value = false
  if (mapContainer.value) mapContainer.value.style.cursor = ''

  // 恢复双击缩放交互
  if (map.value && _drawPolygonDblZoomInteraction) {
    map.value.addInteraction(_drawPolygonDblZoomInteraction)
  }
  _drawPolygonDblZoomInteraction = null

  // 标记刚完成，避免 outsideClick 误关闭工具箱
  _drawPolygonJustFinished = true
  setTimeout(() => { _drawPolygonJustFinished = false }, 300)

  // 回调顶点数组。预览图层保留到下一次取消（给用户可见反馈）
  cb(verts)
}

/** 取消多边形绘制（清除事件、图层、状态） */
function _cancelDrawPolygon() {
  _drawPolygonVertices = []
  _drawPolygonMouseCoord = null
  _drawPolygonCallback = null
  _drawPolygonJustFinished = false
  isPolygonDrawing.value = false

  mapContainer.value?.removeEventListener('click', _handlePolygonClick)
  mapContainer.value?.removeEventListener('mousemove', _handlePolygonMouseMove)
  mapContainer.value?.removeEventListener('dblclick', _handlePolygonDblClick)
  mapContainer.value?.removeEventListener('contextmenu', _handlePolygonCancel)
  document.removeEventListener('keydown', _handlePolygonKeydown)

  if (_drawPolygonLayer) {
    map.value?.removeLayer(_drawPolygonLayer)
    _drawPolygonLayer = null
  }

  if (map.value && _drawPolygonDblZoomInteraction) {
    map.value.addInteraction(_drawPolygonDblZoomInteraction)
  }
  _drawPolygonDblZoomInteraction = null

  if (mapContainer.value) mapContainer.value.style.cursor = ''
}

function featureTypeLabel(type) {
  return { 1: '点要素', 2: '线要素', 3: '面要素' }[type] || '未知'
}

/**
 * 将地理坐标转成像素坐标，计算面板安全位置
 */
function calcPanelPos(coord) {
  if (!map.value || !coord) return
  const pixel = map.value.getPixelFromCoordinate(coord)
  if (!pixel) return
  const PANEL_W = 300
  const PANEL_H = 350
  const mapEl = mapContainer.value
  const mapW = mapEl ? mapEl.clientWidth : window.innerWidth
  const mapH = mapEl ? mapEl.clientHeight : window.innerHeight
  let x = pixel[0] + 12
  let y = pixel[1] + 12
  if (x + PANEL_W > mapW) x = pixel[0] - PANEL_W - 12
  if (y + PANEL_H > mapH) y = pixel[1] - PANEL_H - 12
  if (x < 0) x = 8
  if (y < 0) y = 8
  featureDetail.x = x
  featureDetail.y = y
}

/**
 * 要素点击回调：记录地理坐标，跟随定位详情面板
 */
function onFeatureClick({ data, pixel }) {
  // 像素 → 地理坐标，供地图移动时重算
  _detailCoord = map.value ? map.value.getCoordinateFromPixel(pixel) : null
  featureDetail.data = data
  featureDetail.visible = true
  calcPanelPos(_detailCoord)
  // 加载附件列表
  loadAttachments(data.id)
}

/**
 * 初始化地图
 */
function initMap() {
  const projection = getProjection4490()

  vecLayer = createVecLayer()
  cvaLayer = createCvaLayer()
  imgLayer = createImgLayer()
  ciaLayer = createCiaLayer()

  imgLayer.setVisible(false)
  ciaLayer.setVisible(false)

  // markRaw 防止 Vue 响应式系统代理 OL Map 对象
  map.value = markRaw(new Map({
    target: mapContainer.value,
    layers: [vecLayer, cvaLayer, imgLayer, ciaLayer],
    view: new View({
      projection: projection,
      center: [116.4, 39.9],
      zoom: 10,
      minZoom: 1,
      maxZoom: 18,
      extent: [-180, -90, 180, 90],
      constrainRotation: false
    }),
    controls: []
  }))
}

/**
 * 切换底图
 */
function switchBaseLayer(type) {
  if (currentBaseLayer.value === type) return
  currentBaseLayer.value = type

  if (type === 'vec') {
    vecLayer.setVisible(true)
    cvaLayer.setVisible(true)
    imgLayer.setVisible(false)
    ciaLayer.setVisible(false)
  } else if (type === 'img') {
    vecLayer.setVisible(false)
    cvaLayer.setVisible(false)
    imgLayer.setVisible(true)
    ciaLayer.setVisible(true)
  }
}

/**
 * 搜索定位：解析搜索结果的 WKT 并定位到地图
 */
const _wktFormat = markRaw(new WKT())

// 搜索结果图层（独立图层，翻页/关闭时清除）
let _searchLayer = null
let _searchSource = null

/**
 * 渲染搜索结果到地图
 * 兼容点/线/面：点用圆形图标 + tsmc 文字标签
 */
function onSearchResult(items) {
  if (!map.value) return
  // 清除旧图层
  clearSearchLayer()

  const features = items.map(item => {
    if (!item.wkt) return null
    try {
      const geom = markRaw(_wktFormat.readGeometry(item.wkt))
      const olFeature = markRaw(new Feature({ geometry: geom }))
      olFeature.setId('doorplate_' + item.gid)
      // 属性存储到 feature 上，供样式函数读取
      olFeature.set('tsmc', item.tsmc || '')
      olFeature.set('type', geom.getType())
      return olFeature
    } catch (e) {
      console.warn('搜索结果 WKT 解析失败:', item.wkt, e)
      return null
    }
  }).filter(Boolean)

  _searchSource = markRaw(new VectorSource({ features }))
  _searchLayer = markRaw(new VectorLayer({
    source: _searchSource,
    style: searchResultStyle,
    zIndex: 50
  }))
  map.value.addLayer(_searchLayer)
}

/**
 * 搜索结果样式函数：根据几何类型动态返回样式
 */
function searchResultStyle(feature) {
  const geomType = feature.get('type') || feature.getGeometry().getType()
  const label = feature.get('tsmc') || ''

  if (geomType === 'Point') {
    return new Style({
      image: new CircleStyle({
        radius: 7,
        fill: new Fill({ color: '#e6a23c' }),
        stroke: new Stroke({ color: '#fff', width: 2 })
      }),
      text: new Text({
        text: label,
        offsetY: -18,
        font: '12px sans-serif',
        fill: new Fill({ color: '#303133' }),
        stroke: new Stroke({ color: '#fff', width: 3 }),
        padding: [2, 4, 2, 4]
      })
    })
  } else if (geomType === 'LineString' || geomType === 'MultiLineString') {
    return new Style({
      stroke: new Stroke({ color: '#e6a23c', width: 3 }),
      text: new Text({
        text: label,
        offsetY: -12,
        font: '12px sans-serif',
        fill: new Fill({ color: '#303133' }),
        stroke: new Stroke({ color: '#fff', width: 3 }),
        padding: [2, 4, 2, 4]
      })
    })
  } else {
    // Polygon / MultiPolygon
    return new Style({
      fill: new Fill({ color: '#e6a23c55' }),
      stroke: new Stroke({ color: '#e6a23c', width: 2 }),
      text: new Text({
        text: label,
        font: '12px sans-serif',
        fill: new Fill({ color: '#303133' }),
        stroke: new Stroke({ color: '#fff', width: 3 }),
        padding: [2, 4, 2, 4]
      })
    })
  }
}

/**
 * 清除搜索结果图层
 */
function clearSearchLayer() {
  if (_searchLayer && map.value) {
    map.value.removeLayer(_searchLayer)
    _searchLayer = null
    _searchSource = null
  }
}

function onSearchClose() {
  clearSearchLayer()
}

function onSearchLocate(item) {
  if (!item.wkt || !map.value) return
  try {
    const geom = _wktFormat.readGeometry(item.wkt)
    const coord = geom.getFirstCoordinate()
    const view = map.value.getView()
    view.animate({
      center: coord,
      zoom: 16,
      duration: 600
    })
  } catch (e) {
    console.error('搜索定位 WKT 解析失败:', e)
  }
}

/**
 * 搜索面板选择行政区划后，地图跳转到对应区划
 * bbox: "minx,miny,maxx,maxy" 或 centroid: "x,y"
 */
function onXzqhLocate({ bbox, centroid, level }) {
  if (!map.value) return
  const view = map.value.getView()
  if (bbox) {
    // 有 bbox 直接 fit 范围
    const parts = bbox.split(',').map(Number)
    if (parts.length === 4 && parts.every(n => !isNaN(n))) {
      const extent = parts
      view.fit(extent, { padding: [80, 80, 80, 80], duration: 600, maxZoom: 16 })
      return
    }
  }
  if (centroid) {
    // 只有中心点，根据层级设置缩放
    const parts = centroid.split(',').map(Number)
    if (parts.length === 2 && parts.every(n => !isNaN(n))) {
      const zoomMap = { 1: 6, 2: 9, 3: 12, 4: 15 }
      view.animate({
        center: parts,
        zoom: zoomMap[level] || 12,
        duration: 600
      })
    }
  }
}

/**
 * 绘制完成回调：暂存几何信息，弹出属性填写弹窗
 */
function onDrawEnd({ type, geometry }) {
  editingFeature.data = null       // 清空编辑状态，确保标题显示"新增"
  pendingFeature.type = type       // 1/2/3
  pendingFeature.geometry = geometry  // WKT
  dialogVisible.value = true
}

/**
 * 属性表单提交：调用后端接口保存（支持新增和编辑）
 */
const formDialogRef = ref(null)

async function onFormSubmit(fields) {
  const pendingFiles = fields.pendingFiles || []
  try {
    if (editingFeature.data) {
      // 编辑模式：更新几何 + 属性
      await updateFeature(editingFeature.data.id, {
        geometry: editingFeature.data.geometry,
        name: fields.name,
        xzqhname: fields.xzqhname,
        code: fields.code,
        address: fields.address,
        remark: fields.remark
      })
      // 编辑模式有要素ID，直接上传附件
      if (pendingFiles.length) {
        await formDialogRef.value?.uploadPendingAttachments(editingFeature.data.id)
      }
      ElMessage.success('属性编辑成功')
      editingFeature.data = null
      mapControlsRef.value?.deselectFeature()
    } else {
      // 新增模式：先保存要素拿到 ID
      const res = await createFeature({
        type: pendingFeature.type,       // 1/2/3
        geometry: pendingFeature.geometry, // WKT
        name: fields.name,
        xzqhname: fields.xzqhname,
        code: fields.code,
        address: fields.address,
        remark: fields.remark
      })
      // 用返回的要素 ID 上传附件
      if (pendingFiles.length && res.data?.id) {
        await formDialogRef.value?.uploadPendingAttachments(res.data.id)
      }
      ElMessage.success('要素保存成功')
      drawToolbarRef.value?.clearAll()  // 清除草稿图形并退出激活状态
    }
    dialogVisible.value = false
    mapControlsRef.value?.reloadLayers()  // 重新加载地图要素
  } catch (error) {
    ElMessage.error('保存失败，请重试')
    console.error('保存要素失败:', error)
  }
}

/**
 * 取消弹窗：清除草稿图形并退出激活状态
 */
function onFormCancel() {
  drawToolbarRef.value?.clearAll()
}

/**
 * 加载要素附件列表
 */
async function loadAttachments(featureId) {
  try {
    const res = await listAttachments(featureId)
    featureAttachments.value = res.data || []
  } catch (e) {
    featureAttachments.value = []
  }
}

/**
 * 附件图标映射
 */
function attIcon(fileType) {
  const icons = {
    image: '\u{1F4F7}',
    pdf: '\u{1F4D1}',
    document: '\u{1F4C4}',
    other: '\u{1F4CE}'
  }
  return icons[fileType] || icons.other
}

/**
 * 格式化文件大小
 */
function formatSize(bytes) {
  if (!bytes) return '0B'
  if (bytes < 1024) return bytes + 'B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + 'KB'
  return (bytes / 1024 / 1024).toFixed(1) + 'MB'
}

/**
 * 预览附件（图片/PDF浏览器可预览）
 */
function previewAttachment(att) {
  const url = getAttachmentDownloadUrl(att.id)
  if (att.file_type === 'pdf') {
    // PDF 使用浏览器原生预览
    window.open(url, '_blank')
  } else if (att.file_type === 'image') {
    // 图片使用弹窗预览
    imagePreviewUrl.value = url
    imagePreviewVisible.value = true
  }
}

/**
 * 下载附件（不可预览类型或手动下载）
 */
function downloadAttachment(att) {
  const url = getAttachmentDownloadUrl(att.id)
  // 创建隐藏 a 标签触发下载
  const a = document.createElement('a')
  a.href = url
  a.download = att.filename
  a.target = '_blank'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

/**
 * 编辑属性：弹出属性编辑弹窗
 */
function onEditProps({ data }) {
  editingFeature.data = data
  pendingFeature.type = data.type
  dialogVisible.value = true
}

/**
 * 保存几何编辑：调用后端更新接口
 */
async function onEditSave({ id, geometry }) {
  try {
    await updateFeature(id, { geometry })
    ElMessage.success('几何数据保存成功')
    mapControlsRef.value?.deselectFeature()
    mapControlsRef.value?.reloadLayers()
  } catch (error) {
    ElMessage.error('保存失败，请重试')
    console.error('保存几何失败:', error)
  }
}

/**
 * 删除要素
 */
async function onEditDelete({ id }) {
  try {
    await ElMessageBox.confirm('确定要删除该要素吗？删除后不可恢复。', '确认删除', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning'
    })
    await deleteFeature(id)
    ElMessage.success('要素已删除')
    mapControlsRef.value?.deselectFeature()
    mapControlsRef.value?.reloadLayers()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除失败，请重试')
      console.error('删除要素失败:', error)
    }
  }
}

/** 点击工具箱外部区域时关闭工具箱（绘制/测量/空间分析交互进行中不关闭） */
function onToolboxOutsideClick(e) {
  if (!toolboxVisible.value) return
  // 正在绘制或测量中时不关闭面板
  if (drawToolbarRef.value?.activeType) return
  if (measureToolRef.value?.activeType) return
  // 正在拾取点或框选时不关闭面板（框选完成后短时间内也保留面板，方便查看结果）
  if (_pickPointCallback || _pickingActive) return
  if (_drawBboxCallback) return
  if (_drawBboxJustFinished) return
  if (_drawPolygonCallback) return
  if (_drawPolygonJustFinished) return
  if (!e.target.closest('.toolbox-wrapper')) {
    toolboxVisible.value = false
  }
}

onMounted(() => {
  initMap()
  // initMap 同步执行，map.value 已赋値，主动触发图层加载
  mapControlsRef.value?.initLayers()

  // 鼠标移动实时更新经纬度
  map.value.on('pointermove', (evt) => {
    const coord = evt.coordinate
    if (coord) {
      coordInfo.lng = coord[0].toFixed(6)
      coordInfo.lat = coord[1].toFixed(6)
    }
  })

  // 地图缩放/平移后更新层级
  map.value.on('moveend', () => {
    coordInfo.zoom = map.value.getView().getZoom().toFixed(1)
    if (featureDetail.visible && _detailCoord) {
      calcPanelPos(_detailCoord)
    }
  })

  // 初始层级
  coordInfo.zoom = map.value.getView().getZoom().toFixed(1)

  // 点击外部区域关闭工具箱
  document.addEventListener('click', onToolboxOutsideClick)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onToolboxOutsideClick)
  _cancelPickPoint()
  _cancelDrawBbox()
  _cancelDrawPolygon()
  if (map.value) {
    map.value.setTarget(null)
    map.value = null
  }
})
</script>

<style scoped>
.map-wrapper {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
}

.map-container {
  width: 100%;
  height: 100%;
}

/* 左上角：搜索面板 */
.top-left {
  position: absolute;
  top: 12px;
  left: 12px;
  z-index: 10;
}

/* 右上角：绘制工具 */
.top-right {
  position: absolute;
  top: 12px;
  right: 16px;
  z-index: 20;
}

/* 工具箱 */
.toolbox-wrapper {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.toolbox-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 16px;
  border: none;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.95);
  color: #303133;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  transition: background 0.15s, color 0.15s, box-shadow 0.15s;
}

.toolbox-btn:hover {
  background: #ecf5ff;
  color: #409eff;
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.25);
}

.toolbox-panel {
  margin-top: 8px;
  background: rgba(255, 255, 255, 0.96);
  border-radius: 8px;
  padding: 0;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.18);
  overflow-x: hidden;
  overflow-y: auto;
  max-height: calc(100vh - 120px);
  min-width: 220px;
}

.toolbox-section {
  border-bottom: 1px solid #ebeef5;
}

.toolbox-section:last-child {
  border-bottom: none;
}

.toolbox-header {
  padding: 8px 12px;
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
}

.toolbox-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.toolbox-panel :deep(.draw-toolbar),
.toolbox-panel :deep(.measure-tool),
.toolbox-panel :deep(.data-import),
.toolbox-panel :deep(.data-ingest),
.toolbox-panel :deep(.spatial-analysis) {
  padding: 8px 12px;
  background: transparent;
  box-shadow: none;
  justify-content: center;
}

/* 框选期间：面板隐藏但组件不销毁（保留 SpatialAnalysis 内部状态） */
.toolbox-panel--drawing {
  visibility: hidden;
  pointer-events: none;
}

/* 框选期间：屏蔽整个右上角区域的鼠标事件（防止 .top-right 遮挡地图事件） */
.bbox-drawing .top-right {
  pointer-events: none;
}
/* 但工具箱按鈕自身不受影响（不需要，不展示即可） */

/* 工具箱弹出动画 */
.toolbox-fade-enter-active,
.toolbox-fade-leave-active {
  transition: opacity 0.18s, transform 0.18s;
}
.toolbox-fade-enter-from,
.toolbox-fade-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}

/* 右下角：控制组合区域 */
.right-controls {
  position: absolute;
  right: 16px;
  bottom: 16px;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
  z-index: 10;
}

/* 底图切换 */
.layer-switcher {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.layer-item {
  position: relative;
  width: 52px;
  height: 52px;
  border-radius: 6px;
  overflow: hidden;
  cursor: pointer;
  border: 2px solid rgba(255,255,255,0.8);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
  transition: box-shadow 0.2s, transform 0.15s;
  background: #fff;
}

.layer-item:hover {
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.45);
  transform: scale(1.05);
}

.layer-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

/* 图层标签（显示在图片上方） */
.layer-tag {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  text-align: center;
  font-size: 10px;
  color: #fff;
  background: rgba(0,0,0,0.45);
  padding: 2px 0;
  letter-spacing: 0.5px;
}

/* 左下角：经纬度与层级信息（右移让位给 AI 入口按钮） */
.coord-bar {
  position: absolute;
  left: 130px;
  bottom: 12px;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: 6px;
  background: rgba(255, 255, 255, 0.92);
  border-radius: 6px;
  padding: 6px 14px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.18);
  font-size: 12px;
  color: #303133;
  user-select: none;
  backdrop-filter: blur(4px);
}

/* 左下角：AI 助手入口按钮 */
.ai-entry-btn {
  position: absolute;
  left: 12px;
  bottom: 12px;
  z-index: 30;
  height: 34px;
  padding: 0 14px 0 11px;
  display: flex;
  align-items: center;
  gap: 6px;
  border: none;
  border-radius: 17px;
  background: linear-gradient(135deg, #6366f1, #a855f7);
  color: #fff;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  box-shadow: 0 3px 12px rgba(99, 102, 241, 0.4);
  transition: transform 0.15s, box-shadow 0.15s;
  user-select: none;
}

.ai-entry-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 5px 16px rgba(99, 102, 241, 0.5);
}

.ai-entry-btn--active {
  background: linear-gradient(135deg, #4f46e5, #7e22ce);
}

.coord-item {
  font-family: 'Consolas', 'Monaco', monospace;
  letter-spacing: 0.3px;
}

.coord-sep {
  color: #c0c4cc;
  font-size: 11px;
}

/* 要素详情面板（跟随点击位置） */
.feature-detail-popup {
  position: absolute;
  z-index: 100;
  min-width: 300px;
  max-width: 380px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.22);
  overflow: hidden;
  pointer-events: auto;
}

.fdp-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  background: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
}

.fdp-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
}

.fdp-close {
  border: none;
  background: none;
  font-size: 16px;
  color: #909399;
  cursor: pointer;
  line-height: 1;
  padding: 0 2px;
}

.fdp-close:hover { color: #303133; }

.fdp-body {
  padding: 4px 0;
}

.fdp-row {
  display: flex;
  align-items: flex-start;
  padding: 6px 12px;
  border-bottom: 1px solid #f0f2f5;
  gap: 8px;
}

.fdp-row:last-child { border-bottom: none; }

.fdp-label {
  font-size: 12px;
  color: #909399;
  flex-shrink: 0;
  width: 56px;
  padding-top: 1px;
}

.fdp-value {
  font-size: 13px;
  color: #303133;
  word-break: break-all;
  flex: 1;
}

/* 附件区块 */
.fdp-section {
  margin-top: 6px;
  border-top: 1px solid #ebeef5;
  padding-top: 6px;
}
.fdp-section-title {
  font-size: 13px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 4px;
}
.fdp-attachment-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.fdp-att-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 3px 0;
}
.fdp-att-info {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: 1;
  min-width: 0;
}
.fdp-att-icon {
  font-size: 14px;
}
.fdp-att-name {
  font-size: 12px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.fdp-att-size {
  font-size: 11px;
  color: #909399;
}
.fdp-att-actions {
  display: flex;
  gap: 2px;
}

/* 详情面板出现动画 */
.detail-fade-enter-active,
.detail-fade-leave-active {
  transition: opacity 0.18s, transform 0.18s;
}
.detail-fade-enter-from,
.detail-fade-leave-to {
  opacity: 0;
  transform: scale(0.95);
}
</style>

<style>
/* 导入属性弹框样式（非 scoped，覆盖 el-dialog） */
.attr-dialog .el-dialog__header {
  border-bottom: 1px solid #ebeef5;
  padding-bottom: 12px;
}

/* 分析结果属性表：footer 两端对齐 */
.analysis-attr-dialog .el-dialog__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
</style>
