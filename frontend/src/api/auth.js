import request from '../utils/request'
import { hashPassword } from '../utils/crypto'

/**
 * 用户注册（密码经 SHA-256 哈希后传输）
 */
export function register(data) {
  return request({
    url: '/api/auth/register',
    method: 'post',
    data: {
      ...data,
      password: hashPassword(data.password)
    }
  })
}

/**
 * 获取图片验证码
 * 返回 { captcha_id, image(base64) }
 */
export function getCaptcha() {
  return request({
    url: '/api/captcha/image',
    method: 'get'
  })
}

/**
 * 用户登录（密码经 SHA-256 哈希后传输）
 */
export function login(data) {
  return request({
    url: '/api/auth/login',
    method: 'post',
    data: {
      ...data,
      password: hashPassword(data.password)
    }
  })
}

/**
 * 获取当前用户信息
 */
export function getUserInfo() {
  return request({
    url: '/api/auth/user-info',
    method: 'get'
  })
}

/**
 * 修改密码（密码经 SHA-256 哈希后传输）
 */
export function changePassword(data) {
  return request({
    url: '/api/auth/change-password',
    method: 'post',
    data: {
      old_password: hashPassword(data.oldPassword),
      new_password: hashPassword(data.newPassword)
    }
  })
}
