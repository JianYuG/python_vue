<template>
  <div class="login-container">
    <el-card class="login-card" shadow="always">
      <template #header>
        <div class="card-header">
          <h2>用户登录</h2>
        </div>
      </template>

      <el-form
        ref="loginFormRef"
        :model="loginForm"
        :rules="loginRules"
        label-width="0"
        size="large"
        @submit.prevent="handleLogin"
      >
        <el-form-item prop="username">
          <el-input
            v-model="loginForm.username"
            placeholder="请输入用户名"
            :prefix-icon="User"
            clearable
          />
        </el-form-item>

        <el-form-item prop="password">
          <el-input
            v-model="loginForm.password"
            type="password"
            placeholder="请输入密码"
            :prefix-icon="Lock"
            show-password
            @keyup.enter="handleLogin"
          />
        </el-form-item>

        <el-form-item prop="captchaCode">
          <div class="captcha-row">
            <el-input
              v-model="loginForm.captchaCode"
              placeholder="请输入验证码"
              clearable
              style="flex:1"
              @keyup.enter="handleLogin"
            />
            <img
              class="captcha-img"
              :src="captchaImage"
              alt="验证码"
              title="点击刷新"
              @click="refreshCaptcha"
            />
          </div>
        </el-form-item>

        <el-form-item>
          <div class="remember-row">
            <el-checkbox v-model="rememberPwd" @change="onRememberChange">
              记住密码
            </el-checkbox>
          </div>
        </el-form-item>

        <el-form-item>
          <el-button
            type="primary"
            :loading="loading"
            style="width: 100%"
            @click="handleLogin"
          >
            {{ loading ? '登录中...' : '登 录' }}
          </el-button>
        </el-form-item>

        <div class="link-row">
          还没有账号？
          <el-link type="primary" @click="goRegister">立即注册</el-link>
        </div>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { useUserStore } from '../stores/user'
import { getCaptcha } from '../api/auth'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const loginFormRef = ref(null)
const loading = ref(false)

const loginForm = reactive({
  username: '',
  password: '',
  captchaCode: ''
})

// 记住密码
const REMEMBER_KEY = 'map_remember_login'
const rememberPwd = ref(false)

function _saveRemember(username, password) {
  try {
    localStorage.setItem(REMEMBER_KEY, JSON.stringify({
      username,
      // Base64 编码避免明文落盘，仅防君子不防小人
      pwd: btoa(unescape(encodeURIComponent(password))),
      ts: Date.now(),
    }))
  } catch (e) {
    console.warn('保存记住密码失败:', e)
  }
}

function _clearRemember() {
  try { localStorage.removeItem(REMEMBER_KEY) } catch (e) { /* ignore */ }
}

function _loadRemember() {
  try {
    const raw = localStorage.getItem(REMEMBER_KEY)
    if (!raw) return null
    const obj = JSON.parse(raw)
    if (!obj?.username || !obj?.pwd) return null
    // 有效期 30 天
    if (Date.now() - (obj.ts || 0) > 30 * 24 * 3600 * 1000) {
      _clearRemember()
      return null
    }
    return {
      username: obj.username,
      password: decodeURIComponent(escape(atob(obj.pwd))),
    }
  } catch (e) {
    _clearRemember()
    return null
  }
}

function onRememberChange(val) {
  // 取消勾选立即清除
  if (!val) _clearRemember()
}

// 验证码
const captchaImage = ref('')
const captchaId = ref('')

async function refreshCaptcha() {
  try {
    const res = await getCaptcha()
    const d = res.data
    captchaId.value = d.captcha_id
    captchaImage.value = d.image
  } catch {
    console.error('获取验证码失败')
  }
}

onMounted(() => {
  refreshCaptcha()
  // 回填已记住的账号密码
  const saved = _loadRemember()
  if (saved) {
    loginForm.username = saved.username
    loginForm.password = saved.password
    rememberPwd.value = true
  }
})

const loginRules = reactive({
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 3, max: 50, message: '用户名长度为3-50个字符', trigger: 'blur' }
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, max: 100, message: '密码长度为6-100个字符', trigger: 'blur' }
  ],
  captchaCode: [
    { required: true, message: '请输入验证码', trigger: 'blur' }
  ]
})

async function handleLogin() {
  // 表单校验
  const valid = await loginFormRef.value.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await userStore.loginAction(loginForm.username, loginForm.password, captchaId.value, loginForm.captchaCode)
    // 登录成功后再持久化“记住密码”
    if (rememberPwd.value) {
      _saveRemember(loginForm.username, loginForm.password)
    } else {
      _clearRemember()
    }
    ElMessage.success('登录成功')
    // 跳转到 redirect 参数指定的页面，或首页
    const redirect = route.query.redirect || '/'
    router.push(redirect)
  } catch (error) {
    // 登录失败刷新验证码
    refreshCaptcha()
    console.error('登录失败:', error)
  } finally {
    loading.value = false
  }
}

function goRegister() {
  router.push('/register')
}
</script>

<style scoped>
.login-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  /* 确保登录页始终盖在 Home 等残留布局之上（Home.vue header z-index=100） */
  position: relative;
  z-index: 1000;
}

.login-card {
  width: 420px;
  border-radius: 12px;
}

.card-header {
  text-align: center;
}

.card-header h2 {
  margin: 0;
  color: #303133;
}

.link-row {
  text-align: center;
  color: #909399;
  font-size: 14px;
}

.captcha-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
}

.captcha-img {
  height: 40px;
  border-radius: 4px;
  cursor: pointer;
  flex-shrink: 0;
  border: 1px solid #dcdfe6;
}

.remember-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}
</style>
