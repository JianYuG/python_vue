import request from '../utils/request'

/**
 * 历史会话列表
 */
export function listSessions() {
  return request.get('/api/ai/sessions')
}

/**
 * 获取指定会话的全部消息
 */
export function listMessages(sessionId) {
  return request.get(`/api/ai/sessions/${sessionId}/messages`)
}

/**
 * 删除会话
 */
export function deleteSession(sessionId) {
  return request.delete(`/api/ai/sessions/${sessionId}`)
}

/**
 * 重命名会话
 */
export function renameSession(sessionId, title) {
  return request.put(`/api/ai/sessions/${sessionId}/title`, { title })
}

/**
 * 可用模型列表（内置三家 + 用户自定义）
 */
export function listModels() {
  return request.get('/api/ai/models')
}

/**
 * 新增自定义模型
 */
export function addModel(data) {
  return request.post('/api/ai/models', data)
}

/**
 * 删除自定义模型
 */
export function deleteModel(modelId) {
  return request.delete(`/api/ai/models/${modelId}`)
}

/**
 * 流式对话
 *
 * 走原生 fetch 而非 axios：axios 的响应拦截器会把 body 整体解析成 JSON，
 * 无法逐块读取 SSE 流。
 *
 * @param {object}   params
 * @param {string}   params.content     用户提问
 * @param {number}   [params.sessionId] 会话ID，为空则后端新建会话
 * @param {string}   [params.provider]  供应商标识（为空后端取默认）
 * @param {string}   [params.model]     模型代码
 * @param {object}   handlers
 * @param {Function} [handlers.onMeta]  ({ session_id, title, user_msg_id, model, provider, model_display_name }) => void
 * @param {Function} [handlers.onDelta] (text) => void  增量文本
 * @param {Function} [handlers.onDone]  ({ message_id }) => void
 * @param {Function} [handlers.onError] (message) => void
 * @param {AbortSignal} [handlers.signal] 用于「停止生成」
 */
export async function chatStream({ content, sessionId, provider, model }, handlers = {}) {
  const { onMeta, onDelta, onDone, onError, signal } = handlers
  const token = localStorage.getItem('token') || ''

  let resp
  try {
    resp = await fetch('/api/ai/chat/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        content,
        session_id: sessionId ?? null,
        provider: provider || null,
        model: model || null,
      }),
      signal,
    })
  } catch (e) {
    // AbortError 由调用方处理，其余按网络异常上报
    if (e?.name === 'AbortError') return
    onError?.('网络异常，请检查后端服务是否启动')
    return
  }

  if (!resp.ok || !resp.body) {
    onError?.(`请求失败(${resp.status})`)
    return
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      // SSE 以空行分隔数据帧
      let sep
      while ((sep = buffer.indexOf('\n\n')) !== -1) {
        const frame = buffer.slice(0, sep)
        buffer = buffer.slice(sep + 2)
        _handleFrame(frame, { onMeta, onDelta, onDone, onError })
      }
    }
  } catch (e) {
    if (e?.name !== 'AbortError') {
      onError?.('连接中断，请重试')
    }
  } finally {
    try {
      reader.releaseLock()
    } catch (e) {
      // 已释放，忽略
    }
  }
}

/**
 * 解析单个 SSE 数据帧并分派
 */
function _handleFrame(frame, { onMeta, onDelta, onDone, onError }) {
  const line = frame.split('\n').find(l => l.startsWith('data:'))
  if (!line) return

  let payload
  try {
    payload = JSON.parse(line.slice(5).trim())
  } catch (e) {
    return
  }

  switch (payload.type) {
    case 'meta':
      onMeta?.(payload)
      break
    case 'delta':
      onDelta?.(payload.content || '')
      break
    case 'done':
      onDone?.(payload)
      break
    case 'error':
      onError?.(payload.message || 'AI 服务异常')
      break
    default:
      break
  }
}
