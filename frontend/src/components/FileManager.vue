<template>
  <div class="file-manager">
    <!-- 操作栏：上传 + 查看列表 -->
    <div class="fm-actions">
      <el-button size="small" type="primary" :loading="uploading" @click="triggerFileInput">
        <span v-if="!uploading">上传文件</span>
        <span v-else>上传中...</span>
      </el-button>
      <input ref="fileInputRef" type="file" multiple style="display:none" @change="onFileSelect" />
      <el-button size="small" @click="openList">查看列表</el-button>
    </div>
    <div class="fm-tip">支持任意格式，可多选上传</div>

    <!-- 上传队列（选完文件后显示） -->
    <div v-if="uploadQueue.length" class="fm-queue">
      <div v-for="(item, i) in uploadQueue" :key="i" class="fm-queue-item">
        <span class="fm-queue-name" :title="item.file.name">{{ item.file.name }}</span>
        <span class="fm-queue-size">{{ formatSize(item.file.size) }}</span>
        <el-progress
          v-if="item.status === 'uploading'"
          :percentage="item.progress"
          :stroke-width="4"
          style="width:70px;flex-shrink:0"
        />
        <span v-else-if="item.status === 'done'" class="fm-status-done">✓</span>
        <span v-else-if="item.status === 'error'" class="fm-status-error">✗</span>
        <span v-else class="fm-status-pending">待上传</span>
      </div>
      <el-button
        size="small"
        type="primary"
        :loading="uploading"
        style="width:100%;margin-top:6px"
        @click="startUpload"
      >
        {{ uploading ? '上传中...' : `开始上传 (${uploadQueue.filter(i => i.status === 'pending').length} 个)` }}
      </el-button>
      <el-button size="small" style="width:100%" @click="uploadQueue = []">清空队列</el-button>
    </div>

    <!-- ── 文件列表弹窗 ── -->
    <el-dialog
      v-model="listVisible"
      title="文件列表"
      width="780px"
      :close-on-click-modal="false"
      append-to-body
      destroy-on-close
    >
      <!-- 工具栏 -->
      <div class="fm-dialog-toolbar">
        <el-input
          v-model="keyword"
          size="small"
          placeholder="搜索文件名"
          clearable
          style="width:200px"
          @clear="loadList"
          @keyup.enter="loadList"
        />
        <el-select v-model="filterType" size="small" style="width:110px" @change="loadList">
          <el-option label="全部类型" value="" />
          <el-option label="🖼️ 图片" value="image" />
          <el-option label="📄 PDF" value="pdf" />
          <el-option label="🎬 视频" value="video" />
          <el-option label="🎵 音频" value="audio" />
          <el-option label="📝 文本" value="text" />
          <el-option label="📊 文档" value="document" />
          <el-option label="📦 压缩包" value="archive" />
          <el-option label="📎 其他" value="other" />
        </el-select>
        <el-button size="small" :loading="listLoading" @click="loadList">刷新</el-button>
        <span class="fm-total-tip">共 {{ total }} 个文件</span>
      </div>

      <!-- 文件表格 -->
      <el-table
        :data="fileList"
        v-loading="listLoading"
        border
        stripe
        size="small"
        max-height="420"
        style="width:100%;margin-top:8px"
      >
        <el-table-column label="类型" width="52" align="center">
          <template #default="{ row }">
            <span style="font-size:16px">{{ fileIcon(row.file_type) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="filename" label="文件名" min-width="200" show-overflow-tooltip />
        <el-table-column label="大小" width="90" align="right">
          <template #default="{ row }">{{ formatSize(row.file_size) }}</template>
        </el-table-column>
        <el-table-column prop="created_by" label="上传人" width="90" show-overflow-tooltip />
        <el-table-column label="上传时间" width="140">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.previewable"
              link type="primary" size="small"
              @click="openPreview(row)"
            >预览</el-button>
            <el-button link type="primary" size="small" @click="downloadFile(row)">下载</el-button>
            <el-button link type="danger" size="small" @click="confirmDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 分页 -->
      <div v-if="total > pageSize" style="display:flex;justify-content:center;margin-top:12px">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next"
          small
          background
          @current-change="loadList"
        />
      </div>

      <template #footer>
        <el-button @click="listVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- ── 预览弹窗 ── -->
    <el-dialog
      v-model="previewVisible"
      :title="previewItem?.filename || '预览'"
      width="880px"
      append-to-body
      destroy-on-close
    >
      <div class="fm-preview-body">
        <img
          v-if="previewType === 'image'"
          :src="previewUrl"
          style="max-width:100%;max-height:72vh;display:block;margin:auto;border-radius:4px"
        />
        <iframe
          v-else-if="previewType === 'iframe'"
          :src="previewUrl"
          style="width:100%;height:72vh;border:none;border-radius:4px"
        />
        <video
          v-else-if="previewType === 'video'"
          :src="previewUrl"
          controls
          style="max-width:100%;max-height:72vh;display:block;margin:auto"
        />
        <audio
          v-else-if="previewType === 'audio'"
          :src="previewUrl"
          controls
          style="width:100%;margin:32px auto;display:block"
        />
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { uploadFiles, listFiles, getFileUrl, deleteFile } from '../api/fileManager'

// ─── 上传 ──────────────────────────────────────────────────────────────────
const fileInputRef = ref(null)
const uploadQueue = ref([])
const uploading = ref(false)

function triggerFileInput() {
  fileInputRef.value?.click()
}

function onFileSelect(e) {
  addToQueue(Array.from(e.target.files || []))
  e.target.value = ''
}

function addToQueue(files) {
  files.forEach(f => uploadQueue.value.push({ file: f, status: 'pending', progress: 0 }))
}

async function startUpload() {
  const pending = uploadQueue.value.filter(i => i.status === 'pending')
  if (!pending.length) return
  uploading.value = true
  for (const item of pending) {
    item.status = 'uploading'
    try {
      await uploadFiles([item.file], '', (pct) => { item.progress = pct })
      item.status = 'done'
      item.progress = 100
    } catch {
      item.status = 'error'
    }
  }
  uploading.value = false
  ElMessage.success('上传完成')
  setTimeout(() => {
    uploadQueue.value = uploadQueue.value.filter(i => i.status !== 'done')
  }, 1500)
}

// ─── 列表 ──────────────────────────────────────────────────────────────────
const listVisible = ref(false)
const listLoading = ref(false)
const fileList = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 15
const keyword = ref('')
const filterType = ref('')

async function openList() {
  listVisible.value = true
  await loadList()
}

async function loadList() {
  listLoading.value = true
  try {
    const res = await listFiles({ page: page.value, pageSize, fileType: filterType.value, keyword: keyword.value })
    const d = res.data?.data || res.data || {}
    fileList.value = d.items || []
    total.value = d.total || 0
  } catch {
    fileList.value = []
  } finally {
    listLoading.value = false
  }
}

// ─── 删除 ──────────────────────────────────────────────────────────────────
async function confirmDelete(f) {
  try {
    await ElMessageBox.confirm(`确定删除文件「${f.filename}」？`, '确认删除', {
      confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning',
    })
    await deleteFile(f.id)
    ElMessage.success('已删除')
    loadList()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error('删除失败')
  }
}

// ─── 下载 ──────────────────────────────────────────────────────────────────
function downloadFile(f) {
  const url = getFileUrl(f.id)
  const a = document.createElement('a')
  a.href = url
  a.download = f.filename
  a.target = '_blank'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

// ─── 预览 ──────────────────────────────────────────────────────────────────
const previewVisible = ref(false)
const previewUrl = ref('')
const previewType = ref('')
const previewItem = ref(null)

function openPreview(f) {
  previewItem.value = f
  previewUrl.value = getFileUrl(f.id)
  const mime = f.mime_type || ''
  if (mime.startsWith('image/')) previewType.value = 'image'
  else if (mime.startsWith('video/')) previewType.value = 'video'
  else if (mime.startsWith('audio/')) previewType.value = 'audio'
  else previewType.value = 'iframe'
  previewVisible.value = true
}

// ─── 工具函数 ──────────────────────────────────────────────────────────────
function formatSize(bytes) {
  if (!bytes) return '—'
  if (bytes < 1024) return bytes + 'B'
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + 'KB'
  if (bytes < 1073741824) return (bytes / 1048576).toFixed(1) + 'MB'
  return (bytes / 1073741824).toFixed(2) + 'GB'
}

function formatDate(iso) {
  if (!iso) return '—'
  return iso.replace('T', ' ').slice(0, 16)
}

function fileIcon(type) {
  return { image: '🖼️', pdf: '📄', video: '🎬', audio: '🎵', text: '📝', document: '📊', archive: '📦', other: '📎' }[type] || '📎'
}
</script>

<style scoped>
.file-manager {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.fm-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}

.fm-tip {
  font-size: 11px;
  color: #909399;
}

.fm-queue {
  background: #f8f9fa;
  border-radius: 6px;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 2px;
}
.fm-queue-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.fm-queue-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #303133;
}
.fm-queue-size { color: #909399; flex-shrink: 0; font-size: 11px; }
.fm-status-done  { color: #67c23a; font-weight: bold; flex-shrink: 0; }
.fm-status-error { color: #f56c6c; font-weight: bold; flex-shrink: 0; }
.fm-status-pending { color: #909399; font-size: 11px; flex-shrink: 0; }

.fm-dialog-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.fm-total-tip {
  font-size: 12px;
  color: #909399;
  margin-left: auto;
}

.fm-preview-body {
  min-height: 200px;
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>
