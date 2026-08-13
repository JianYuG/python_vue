import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '../router'

// 创建 axios 实例
const request = axios.create({
  baseURL: '',
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json'
  }
})

// 防止多个 401 请求重复弹窗和跳转
let isRedirectingToLogin = false

/**
 * 统一处理登出跳转（供 401 拦截器 + 业务层主动登出共用）
 * - 内部维护 isRedirectingToLogin 标志，1 秒后自动重置
 * - 调用方可通过 request.resetLogoutFlag() 立即重置（用于主动登出时避开标志竞态）
 * - router 为必传参数，避免模块层 import router 造成循环依赖
 * - 最后兑底：500ms 内路由未切到 /login 则 window.location.href 强刷，彻底解决
 *   Vue Router 在个别状态下“URL 变化但组件未切换”的问题
 */
function handleLogout(message, router) {
  if (isRedirectingToLogin) return
  isRedirectingToLogin = true

  localStorage.removeItem('token')
  localStorage.removeItem('userInfo')

  if (message) {
    ElMessage.warning(message)
  }

  const doReset = () => {
    setTimeout(() => { isRedirectingToLogin = false }, 1000)
  }

  // 使用 router.replace 避免浏览器“后退”回到已登出页面
  if (router && router.currentRoute && router.currentRoute.value.name !== 'Login') {
    router.replace('/login')
      .catch((err) => {
        console.warn('router.replace /login 失败:', err)
      })
      .finally(() => {
        doReset()
        // 兑底：500ms 内若 URL 仍未切到 /login，强制跳转（应对 Vue Router 组件未切换的罕见场景）
        setTimeout(() => {
          try {
            if (!window.location.pathname.startsWith('/login')) {
              window.location.href = '/login'
            }
          } catch (e) { /* ignore */ }
        }, 500)
      })
  } else {
    // 兑底：当前已在登录页或未拿到 router 实例，直接强刷到登录页
    try {
      if (!window.location.pathname.startsWith('/login')) {
        window.location.href = '/login'
      }
    } catch (e) { /* ignore */ }
    doReset()
  }
}

/**
 * 主动登出时立即重置标志，避免与 401 拦截器竞态
 */
function resetLogoutFlag() {
  isRedirectingToLogin = false
}

// 请求拦截器 —— 自动携带 Token
request.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => {
    console.error('请求发送失败:', error)
    return Promise.reject(error)
  }
)

// 响应拦截器 —— 统一处理错误
request.interceptors.response.use(
  (response) => {
    const res = response.data
    // 后端 Result 约定：code=200 为成功
    if (res.code === 200) {
      return res
    }

    // 401 未授权 —— 跳转登录页
    if (res.code === 401) {
      handleLogout('登录已过期，请重新登录', router)
      return Promise.reject(new Error('登录已过期'))
    }

    // 其他业务错误
    const message = res.message || '请求失败'
    ElMessage.error(message)
    return Promise.reject(new Error(message))
  },
  (error) => {
    // 请求被主动取消（AbortController.abort() / axios.CancelToken），静默拒绝，不弹提示
    if (axios.isCancel(error) || error.name === 'CanceledError' || error.code === 'ERR_CANCELED') {
      return Promise.reject(error)
    }

    // HTTP 状态码层面的错误
    let message = '网络异常，请稍后重试'
    if (error.response) {
      const status = error.response.status
      switch (status) {
        case 400:
          message = '请求参数错误'
          break
        case 401:
          handleLogout('登录已过期，请重新登录', router)
          return Promise.reject(error)
        case 403:
          message = '无权限访问'
          break
        case 404:
          message = '请求资源不存在'
          break
        case 500:
          message = '服务器内部错误'
          break
        default:
          message = `请求失败(${status})`
      }
      // 尝试获取后端返回的错误信息
      if (error.response.data && error.response.data.message) {
        message = error.response.data.message
      }
    } else if (error.code === 'ECONNABORTED') {
      message = '请求超时，请稍后重试'
    } else if (!navigator.onLine) {
      message = '网络已断开，请检查网络连接'
    }

    ElMessage.error(message)
    return Promise.reject(error)
  }
)

// 将登出工具挂到 request 实例，供 stores/user.js 等业务层复用
request.handleLogout = handleLogout
request.resetLogoutFlag = resetLogoutFlag

export default request
