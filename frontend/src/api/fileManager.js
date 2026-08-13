import request from '../utils/request'

/**
 * 上传文件（支持任意格式，多文件）
 * @param {File[]} files
 * @param {string} [description]
 * @param {Function} [onProgress] - 上传进度回调 (percent: number) => void
 */
export function uploadFiles(files, description = '', onProgress = null) {
  const formData = new FormData()
  files.forEach(f => formData.append('files', f))
  return request({
    url: '/api/files/upload',
    method: 'post',
    params: description ? { description } : {},
    data: formData,
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 300000,
    onUploadProgress: onProgress
      ? (e) => {
          if (e.total) onProgress(Math.round((e.loaded * 100) / e.total))
        }
      : undefined,
  })
}

/**
 * 获取文件列表（分页）
 */
export function listFiles({ page = 1, pageSize = 20, fileType = '', keyword = '' } = {}) {
  return request({
    url: '/api/files/list',
    method: 'get',
    params: {
      page,
      page_size: pageSize,
      file_type: fileType || undefined,
      keyword: keyword || undefined,
    },
  })
}

/**
 * 获取文件下载/预览 URL（携带 token，浏览器可直接访问）
 */
export function getFileUrl(fileId) {
  const token = localStorage.getItem('token') || ''
  return `/api/files/download/${fileId}?token=${encodeURIComponent(token)}`
}

/**
 * 删除文件
 */
export function deleteFile(fileId) {
  return request({ url: `/api/files/${fileId}`, method: 'delete' })
}
