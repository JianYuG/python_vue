import { defineStore } from 'pinia'
import { ref } from 'vue'
import { login as loginApi, getUserInfo as getUserInfoApi } from '../api/auth'
import request from '../utils/request'

export const useUserStore = defineStore('user', () => {
  const token = ref(localStorage.getItem('token') || '')
  const userInfo = ref(JSON.parse(localStorage.getItem('userInfo') || 'null'))

  /**
   * 登录
   */
  async function loginAction(username, password, captcha_id, captcha_code) {
    try {
      const res = await loginApi({ username, password, captcha_id, captcha_code })
      const newToken = res.data.token
      token.value = newToken
      localStorage.setItem('token', newToken)
      // 登录后获取用户信息
      await fetchUserInfo()
      return res
    } catch (error) {
      throw error
    }
  }

  /**
   * 获取用户信息
   */
  async function fetchUserInfo() {
    try {
      const res = await getUserInfoApi()
      userInfo.value = res.data
      localStorage.setItem('userInfo', JSON.stringify(res.data))
      return res.data
    } catch (error) {
      console.error('获取用户信息失败:', error)
      throw error
    }
  }

  /**
   * 退出登录
   * @param {import('vue-router').Router} [routerInst] 路由实例；传入则统一跳登录页
   *   - 先重置 401 拦截器的 isRedirectingToLogin 标志，避免与主动登出竞态
   *   - 再复用 request.handleLogout 完成清 token + router.replace('/login')
   */
  function logout(routerInst) {
    // 主动登出时立即重置 401 拦截器标志，避开“401 拦截器刚锁 1 秒”导致的跳转失败
    if (request.resetLogoutFlag) request.resetLogoutFlag()

    token.value = ''
    userInfo.value = null

    if (routerInst && request.handleLogout) {
      // 传 null message 避免和“已退出登录”提示重复
      request.handleLogout(null, routerInst)
    } else {
      // 兑底：业务层未传 router，仅清存储
      try {
        localStorage.removeItem('token')
        localStorage.removeItem('userInfo')
      } catch (e) { /* ignore */ }
    }
  }

  /**
   * 是否已登录
   */
  function isLoggedIn() {
    return !!token.value
  }

  return {
    token,
    userInfo,
    loginAction,
    fetchUserInfo,
    logout,
    isLoggedIn
  }
})
