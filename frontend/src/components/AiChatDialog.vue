<template>
  <transition name="ai-pop">
    <div v-if="modelValue" class="ai-chat-panel">
      <!-- ─── 顶部标题栏 ─────────────────────────────────────────── -->
      <div class="ai-header">
        <span class="ai-title" :title="title">{{ title }}</span>
        <div class="ai-header-actions">
          <button class="ai-icon-btn" title="新建对话" @click="newChat">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />
              <path d="M12 8v6M9 11h6" />
            </svg>
          </button>
          <button class="ai-icon-btn" title="模型选择" @click.stop="toggleModelPicker">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <circle cx="12" cy="12" r="3" />
              <path d="M12 2v3M12 19v3M4.93 4.93l2.12 2.12M16.95 16.95l2.12 2.12M2 12h3M19 12h3M4.93 19.07l2.12-2.12M16.95 7.05l2.12-2.12" />
            </svg>
          </button>
          <button class="ai-icon-btn" title="管理模型" @click="openModelManager">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
          <button class="ai-icon-btn" title="历史会话" @click="toggleHistory">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <path d="M3 3v5h5" />
              <path d="M3.05 13A9 9 0 1 0 6 5.3L3 8" />
              <path d="M12 7v5l4 2" />
            </svg>
          </button>
          <button class="ai-icon-btn" title="关闭" @click="close">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>
      </div>

      <!-- ─── 模型选择器浮层 ───────────────────────────────────────── -->
      <transition name="ai-pop">
        <div v-if="modelPickerVisible" class="ai-model-picker" @click.stop>
          <div class="ai-model-picker-head">当前模型</div>
          <template v-for="g in modelGroups" :key="g.provider">
            <div class="ai-model-group">{{ g.name }}</div>
            <div
              v-for="m in g.items"
              :key="`${m.provider}::${m.model}`"
              class="ai-model-item"
              :class="{
                'ai-model-item--active': currentModelKey === `${m.provider}::${m.model}`,
                'ai-model-item--disabled': m.disabled,
              }"
              @click="selectModel(m)"
            >
              <div class="ai-model-item-name">{{ m.label || m.model }}</div>
              <div v-if="m.disabled" class="ai-model-item-hint">未配置 Key</div>
              <svg v-else-if="currentModelKey === `${m.provider}::${m.model}`" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" class="ai-model-item-check">
                <path d="M5 12l5 5L20 7" />
              </svg>
            </div>
          </template>
        </div>
      </transition>

      <!-- ─── 消息区 ─────────────────────────────────────────────── -->
      <div ref="bodyRef" class="ai-body" @scroll="onBodyScroll">
        <!-- 空态：欢迎语 + 推荐问题 -->
        <div v-if="!messages.length" class="ai-welcome">
          <div class="ai-avatar-lg">
            <svg viewBox="0 0 24 24" width="34" height="34" fill="#fff">
              <path d="M12 2a2 2 0 0 1 2 2v1h1a5 5 0 0 1 5 5v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5v-5a5 5 0 0 1 5-5h1V4a2 2 0 0 1 2-2zm-2.5 9a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm5 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z"/>
            </svg>
          </div>
          <div class="ai-welcome-text">
            Hi~我是<span class="ai-brand">小Me</span>，有什么可以帮你?
          </div>
          <div class="ai-suggestions">
            <button
              v-for="s in SUGGESTIONS"
              :key="s.text"
              class="ai-suggestion"
              @click="useSuggestion(s.text)"
            >
              <span class="ai-suggestion-icon" :style="{ color: s.color }">{{ s.icon }}</span>
              <span>{{ s.text }}</span>
            </button>
          </div>
        </div>

        <!-- 消息列表 -->
        <div v-else class="ai-msg-list">
          <div
            v-for="(m, i) in messages"
            :key="m.id ?? `tmp-${i}`"
            class="ai-msg"
            :class="m.role === 'user' ? 'ai-msg--user' : 'ai-msg--ai'"
          >
            <div v-if="m.role === 'assistant'" class="ai-avatar-sm">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="#fff">
                <path d="M12 2a2 2 0 0 1 2 2v1h1a5 5 0 0 1 5 5v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5v-5a5 5 0 0 1 5-5h1V4a2 2 0 0 1 2-2zm-2.5 9a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm5 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z"/>
              </svg>
            </div>
            <div class="ai-bubble">
              <!-- eslint-disable-next-line vue/no-v-html -->
              <div v-if="m.role === 'assistant'" class="ai-md" v-html="renderMarkdown(m.content)"></div>
              <div v-else class="ai-plain">{{ m.content }}</div>
              <span v-if="m.streaming && !m.content" class="ai-typing">
                <i></i><i></i><i></i>
              </span>
            </div>
            <div v-if="m.role === 'assistant' && m.model" class="ai-model-tag">{{ m.model }}</div>
          </div>
        </div>
      </div>

      <!-- ─── 输入区 ─────────────────────────────────────────────── -->
      <div class="ai-footer">
        <textarea
          ref="inputRef"
          v-model="input"
          class="ai-input"
          :placeholder="sending ? 'AI 正在回复中...' : '描述你的问题，或者跟我聊聊...'"
          rows="3"
          :disabled="sending"
          @keydown.enter.exact.prevent="send"
        ></textarea>
        <div class="ai-footer-bar">
          <span class="ai-hint">Enter 发送 / Shift+Enter 换行</span>
          <button
            v-if="!sending"
            class="ai-send-btn"
            :disabled="!input.trim()"
            title="发送"
            @click="send"
          >
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M12 19V5M5 12l7-7 7 7" />
            </svg>
          </button>
          <button v-else class="ai-send-btn ai-send-btn--stop" title="停止生成" @click="stop">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor">
              <rect x="6" y="6" width="12" height="12" rx="2" />
            </svg>
          </button>
        </div>
      </div>

      <!-- ─── 模型管理抽屉 ───────────────────────────────────────── -->
      <transition name="ai-history">
        <div v-if="modelManagerVisible" class="ai-history">
          <div class="ai-history-header">
            <span>管理模型</span>
            <button class="ai-icon-btn" title="返回" @click="modelManagerVisible = false">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          </div>
          <div class="ai-history-body">
            <div v-for="m in models" :key="`${m.provider}::${m.model}`" class="ai-history-item">
              <div class="ai-history-info">
                <div class="ai-history-title">{{ m.display_name }}</div>
                <div class="ai-history-meta">
                  {{ m.provider_name }} · {{ m.source === 'builtin' ? '内置' : '自定义' }}
                  <template v-if="m.disabled"> · <span style="color:#f56c6c">未配置 Key</span></template>
                </div>
              </div>
              <button
                v-if="m.source === 'custom'"
                class="ai-history-del"
                title="删除"
                @click.stop="removeCustomModel(m)"
              >
                <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
                  <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5" />
                </svg>
              </button>
            </div>

            <div class="ai-model-form">
              <div class="ai-model-form-title">新增自定义模型</div>
              <div class="ai-model-form-row">
                <label>常用预设（可选）</label>
                <select class="ai-model-input" @change="applyPreset($event.target.value); $event.target.value=''">
                  <option value="">— 请选择预设自动填充 —</option>
                  <option v-for="p in PROVIDER_PRESETS" :key="p.provider" :value="p.provider">{{ p.name }}</option>
                  <option value="openai">OpenAI</option>
                  <option value="siliconflow">SiliconFlow</option>
                </select>
              </div>
              <div class="ai-model-form-row">
                <label>供应商标识</label>
                <input v-model="newModel.provider" class="ai-model-input" placeholder="例：deepseek / dashscope / openai" />
              </div>
              <div class="ai-model-form-row">
                <label>供应商名称</label>
                <input v-model="newModel.provider_name" class="ai-model-input" placeholder="例：DeepSeek / 阿里百炼" />
              </div>
              <div class="ai-model-form-row">
                <label>Base URL</label>
                <input v-model="newModel.base_url" class="ai-model-input" placeholder="OpenAI 兼容端点" />
              </div>
              <div class="ai-model-form-row">
                <label>模型代码</label>
                <select
                  v-if="presetModels.length"
                  class="ai-model-input"
                  :value="newModel.model"
                  @change="newModel.model = $event.target.value; newModel.display_name = `${newModel.provider_name} · ${presetModels.find(x => x.code === $event.target.value)?.label || $event.target.value}`"
                >
                  <option v-for="pm in presetModels" :key="pm.code" :value="pm.code">{{ pm.code }} · {{ pm.label }}</option>
                </select>
                <input v-else v-model="newModel.model" class="ai-model-input" placeholder="例：deepseek-chat / qwen-plus" />
              </div>
              <div class="ai-model-form-row">
                <label>显示名称</label>
                <input v-model="newModel.display_name" class="ai-model-input" placeholder="下拉框中展示的名字" />
              </div>
              <div class="ai-model-form-row">
                <label>API Key（可选）</label>
                <input v-model="newModel.api_key" class="ai-model-input" placeholder="留空则走 .env 配置" />
              </div>
              <div class="ai-model-form-row ai-model-form-row--inline">
                <label>
                  <input type="checkbox" v-model="newModel.supports_usage" /> 支持 usage 返回
                </label>
              </div>
              <button class="ai-model-form-submit" @click="submitNewModel">添加</button>
            </div>
          </div>
        </div>
      </transition>

      <!-- ─── 历史会话抽屉 ───────────────────────────────────────── -->
      <transition name="ai-history">
        <div v-if="historyVisible" class="ai-history">
          <div class="ai-history-header">
            <span>历史会话</span>
            <button class="ai-icon-btn" title="返回" @click="historyVisible = false">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          </div>
          <div class="ai-history-body">
            <div v-if="sessionsLoading" class="ai-history-empty">加载中...</div>
            <div v-else-if="!sessions.length" class="ai-history-empty">暂无历史会话</div>
            <template v-else>
              <div
                v-for="s in sessions"
                :key="s.id"
                class="ai-history-item"
                :class="{ 'ai-history-item--active': s.id === sessionId }"
                @click="switchSession(s.id)"
              >
                <div class="ai-history-info">
                  <div class="ai-history-title" :title="s.title">{{ s.title }}</div>
                  <div class="ai-history-meta">{{ formatTime(s.updated_at) }} · {{ s.msg_count }} 条</div>
                </div>
                <button class="ai-history-del" title="删除" @click.stop="removeSession(s)">
                  <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
                    <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5" />
                  </svg>
                </button>
              </div>
            </template>
          </div>
        </div>
      </transition>
    </div>
  </transition>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listSessions,
  listMessages,
  deleteSession,
  chatStream,
  listModels,
  addModel,
  deleteModel,
} from '../api/aiChat'

// 常用供应商预设（管理抽屉新增表单时按 provider 自动填 base_url + 候选模型列表）
const PROVIDER_PRESETS = [
  {
    provider: 'deepseek',
    name: 'DeepSeek',
    base_url: 'https://api.deepseek.com',
    models: [
      { code: 'deepseek-chat',     label: 'DeepSeek-V3（推荐）' },
      { code: 'deepseek-reasoner', label: 'DeepSeek-R1 推理' },
    ],
  },
  {
    provider: 'dashscope',
    name: '阿里百炼',
    base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    models: [
      { code: 'qwen-max',        label: 'Qwen-Max' },
      { code: 'qwen-plus',       label: 'Qwen-Plus' },
      { code: 'qwen-turbo',      label: 'Qwen-Turbo（轻快）' },
      { code: 'qwen-long',       label: 'Qwen-Long（长上下文）' },
      { code: 'qwen-coder-plus', label: 'Qwen-Coder' },
      { code: 'qwen-vl-max',     label: 'Qwen-VL-Max（多模态）' },
    ],
  },
  {
    provider: 'hunyuan',
    name: '腾讯混元',
    base_url: 'https://api.hunyuan.cloud.tencent.com/v1',
    models: [
      { code: 'hunyuan-t1-latest',     label: 'Hunyuan-T1（深度推理 / Hy3）' },
      { code: 'hunyuan-turbos-latest', label: 'Hunyuan-TurboS（快思考）' },
      { code: 'hunyuan-standard',      label: 'Hunyuan-Standard' },
      { code: 'hunyuan-lite',          label: 'Hunyuan-Lite（免费）' },
      { code: 'hunyuan-code',          label: 'Hunyuan-Code' },
      { code: 'hunyuan-large',         label: 'Hunyuan-Large（大参数量）' },
      { code: 'hunyuan-functioncall',  label: 'Hunyuan-FunctionCall（工具调用）' },
      { code: 'hunyuan-turbo-vision',  label: 'Hunyuan-Turbo-Vision（多模态）' },
    ],
  },
]

const props = defineProps({
  modelValue: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

// 推荐问题（空态展示）
const SUGGESTIONS = [
  { icon: '🎯', color: '#e94b8a', text: '帮我出谋划策' },
  { icon: '📚', color: '#f0a020', text: '解释一个概念' },
  { icon: '✍️', color: '#409eff', text: '帮我写段文案' },
  { icon: '💡', color: '#8b5cf6', text: '说说你能干啥' },
]

// ─── 状态 ───────────────────────────────────────────────────────────────────
const title = ref('新对话')
const sessionId = ref(null)
const messages = ref([])          // [{ id?, role, content, streaming? }]
const input = ref('')
const sending = ref(false)

const historyVisible = ref(false)
const sessions = ref([])
const sessionsLoading = ref(false)

// ─── 模型相关状态 ───────────────────────────────────────────────────────────
const models = ref([])                    // 后端返回的完整模型列表
const currentProvider = ref('deepseek')   // 当前选中的供应商
const currentModel = ref('deepseek-chat') // 当前选中的模型代码
const modelPickerVisible = ref(false)
const modelManagerVisible = ref(false)
const modelManagerTab = ref('history')    // history | models
const newModel = ref(_emptyNewModel())
// 管理抽屉中选中了某个预设时，其候选模型列表；空数组代表用户自定义输入
const presetModels = ref([])

function _emptyNewModel() {
  return {
    provider: '',
    provider_name: '',
    base_url: '',
    model: '',
    display_name: '',
    api_key: '',
    supports_usage: true,
  }
}

const bodyRef = ref(null)
const inputRef = ref(null)
let _abortController = null
// 用户是否已手动向上滚动（滚动时暂停自动跟随）
let _stickToBottom = true

// 按 provider 分组的模型列表（用于选择器下拉）
const modelGroups = computed(() => {
  const map = new Map()
  for (const m of models.value) {
    if (!map.has(m.provider)) {
      map.set(m.provider, { provider: m.provider, name: m.provider_name, items: [] })
    }
    map.get(m.provider).items.push({
      ...m,
      disabled: m.source === 'builtin' && !m.has_key,
    })
  }
  return Array.from(map.values())
})

// 当前选中模型的唯一键
const currentModelKey = computed(() => `${currentProvider.value}::${currentModel.value}`)

// 面板打开时聚焦输入框，同时加载模型列表
watch(() => props.modelValue, (v) => {
  if (v) {
    loadModels() // 打开时拉最新模型列表
    nextTick(() => inputRef.value?.focus())
  } else {
    // 关闭面板时中断进行中的生成，避免后台无谓消耗
    stop()
    historyVisible.value = false
    modelPickerVisible.value = false
    modelManagerVisible.value = false
  }
})

function close() {
  emit('update:modelValue', false)
}

// ─── 会话操作 ───────────────────────────────────────────────────────────────
function newChat() {
  stop()
  sessionId.value = null
  title.value = '新对话'
  messages.value = []
  input.value = ''
  historyVisible.value = false
  nextTick(() => inputRef.value?.focus())
}

async function toggleHistory() {
  historyVisible.value = !historyVisible.value
  if (historyVisible.value) await loadSessions()
}

async function loadSessions() {
  sessionsLoading.value = true
  try {
    const res = await listSessions()
    sessions.value = res.data || []
  } catch (e) {
    sessions.value = []
  } finally {
    sessionsLoading.value = false
  }
}

// ─── 模型相关操作 ───────────────────────────────────────────────────────────
async function loadModels() {
  try {
    const res = await listModels()
    models.value = res.data || []
  } catch (e) {
    models.value = []
  }
}

function toggleModelPicker() {
  modelPickerVisible.value = !modelPickerVisible.value
}

function openModelManager() {
  modelManagerVisible.value = true
  modelManagerTab.value = 'history'
  loadModels()
}

function selectModel(m) {
  if (m.disabled) {
    ElMessage.warning('该模型未配置 API Key，请先在 .env 或自定义模型中配置')
    return
  }
  currentProvider.value = m.provider
  currentModel.value = m.model
  modelPickerVisible.value = false
}

async function removeCustomModel(m) {
  try {
    await ElMessageBox.confirm(`确定删除自定义模型「${m.display_name}」？`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return
  }
  try {
    await deleteModel(m.id)
    ElMessage.success('已删除')
    await loadModels()
    // 删掉的正好是当前选中的，回退到默认
    if (currentProvider.value === m.provider && currentModel.value === m.model) {
      currentProvider.value = 'deepseek'
      currentModel.value = 'deepseek-chat'
    }
  } catch (e) {
    // 错误已由拦截器提示
  }
}

function applyPreset(provider) {
  const p = PROVIDER_PRESETS.find(x => x.provider === provider)
  if (!p) return
  newModel.value.provider = p.provider
  newModel.value.provider_name = p.name
  newModel.value.base_url = p.base_url
  presetModels.value = p.models || []
  const first = presetModels.value[0]
  newModel.value.model = first ? first.code : ''
  newModel.value.display_name = first ? `${p.name} · ${first.label}` : ''
}

async function submitNewModel() {
  const n = newModel.value
  if (!n.provider.trim() || !n.model.trim() || !n.base_url.trim() || !n.display_name.trim()) {
    ElMessage.warning('供应商标识、模型代码、Base URL、显示名称均为必填')
    return
  }
  try {
    await addModel({
      provider: n.provider.trim(),
      provider_name: (n.provider_name || n.provider).trim(),
      model: n.model.trim(),
      display_name: n.display_name.trim(),
      base_url: n.base_url.trim(),
      api_key: (n.api_key || '').trim() || null,
      supports_usage: !!n.supports_usage,
    })
    ElMessage.success('添加成功')
    newModel.value = _emptyNewModel()
    await loadModels()
  } catch (e) {
    // 错误已由拦截器提示
  }
}

async function switchSession(id) {
  if (sending.value) stop()
  try {
    const res = await listMessages(id)
    sessionId.value = id
    title.value = res.data?.session?.title || '历史对话'
    messages.value = (res.data?.messages || []).map(m => ({
      id: m.id,
      role: m.role,
      content: m.content,
      model: m.model,
    }))
    historyVisible.value = false
    _stickToBottom = true
    scrollToBottom()
  } catch (e) {
    // 错误已由 request 拦截器提示
  }
}

async function removeSession(s) {
  try {
    await ElMessageBox.confirm(`确定删除会话「${s.title}」？`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch (e) {
    return
  }

  try {
    await deleteSession(s.id)
    sessions.value = sessions.value.filter(x => x.id !== s.id)
    // 删掉的正是当前会话，重置为新对话
    if (sessionId.value === s.id) newChat()
    ElMessage.success('已删除')
  } catch (e) {
    // 错误已由 request 拦截器提示
  }
}

// ─── 发送与流式接收 ─────────────────────────────────────────────────────────
function useSuggestion(text) {
  input.value = text
  send()
}

async function send() {
  const content = input.value.trim()
  if (!content || sending.value) return

  input.value = ''
  sending.value = true
  _stickToBottom = true

  messages.value.push({ role: 'user', content })
  // 占位的助手气泡，delta 到达后逐字填充
  // 注意：必须取数组里的响应式代理对象，直接改原始对象不会触发视图更新
  messages.value.push({
    role: 'assistant',
    content: '',
    streaming: true,
    model: currentModel.value,
  })
  const reply = messages.value[messages.value.length - 1]
  scrollToBottom()

  _abortController = new AbortController()

  await chatStream(
    { content, sessionId: sessionId.value, provider: currentProvider.value, model: currentModel.value },
    {
      signal: _abortController.signal,
      onMeta: (meta) => {
        sessionId.value = meta.session_id
        if (meta.title) title.value = meta.title
        // 后端可能纠正了 provider/model（例如回退到默认），同步更新本地状态
        if (meta.provider) currentProvider.value = meta.provider
        if (meta.model) currentModel.value = meta.model
      },
      onDelta: (text) => {
        reply.content += text
        scrollToBottom()
      },
      onDone: (payload) => {
        reply.streaming = false
        if (payload?.message_id) reply.id = payload.message_id
      },
      onError: (msg) => {
        reply.streaming = false
        if (!reply.content) {
          // 完全没拿到内容，移除空气泡改用提示
          messages.value = messages.value.filter(m => m !== reply)
        }
        ElMessage.error(msg)
      },
    }
  )

  reply.streaming = false
  sending.value = false
  _abortController = null
  nextTick(() => inputRef.value?.focus())
}

function stop() {
  if (_abortController) {
    _abortController.abort()
    _abortController = null
  }
  sending.value = false
  const last = messages.value[messages.value.length - 1]
  if (last && last.streaming) last.streaming = false
}

// ─── 滚动 ───────────────────────────────────────────────────────────────────
function onBodyScroll() {
  const el = bodyRef.value
  if (!el) return
  // 距底部 40px 内视为「跟随底部」
  _stickToBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 40
}

function scrollToBottom() {
  if (!_stickToBottom) return
  nextTick(() => {
    const el = bodyRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

// ─── 轻量 Markdown 渲染（先转义再替换，避免 XSS） ────────────────────────────
function escapeHtml(s) {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function renderMarkdown(raw) {
  if (!raw) return ''
  let html = escapeHtml(raw)

  // 围栏代码块 ```lang\n...\n```
  html = html.replace(/```(\w*)\n?([\s\S]*?)```/g, (_m, _lang, code) =>
    `<pre class="ai-code"><code>${code.replace(/\n$/, '')}</code></pre>`
  )
  // 行内代码 `code`
  html = html.replace(/`([^`\n]+)`/g, '<code class="ai-inline-code">$1</code>')
  // 加粗 **text**
  html = html.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
  // 标题 ### text
  html = html.replace(/^#{1,6}\s+(.+)$/gm, '<div class="ai-md-h">$1</div>')

  return html
}

// ─── 时间格式化 ─────────────────────────────────────────────────────────────
function formatTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const now = new Date()
  const sameDay = d.toDateString() === now.toDateString()
  const pad = n => String(n).padStart(2, '0')
  if (sameDay) return `今天 ${pad(d.getHours())}:${pad(d.getMinutes())}`
  return `${d.getMonth() + 1}/${d.getDate()} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
</script>

<style scoped>
.ai-chat-panel {
  position: absolute;
  left: 12px;
  bottom: 58px;
  z-index: 30;
  width: 400px;
  height: min(640px, calc(100vh - 140px));
  display: flex;
  flex-direction: column;
  background: #fff;
  border-radius: 14px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.18);
  overflow: hidden;
}

/* ─── 顶栏 ─── */
.ai-header {
  flex: none;
  height: 48px;
  padding: 0 12px 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #f0f0f0;
  background: linear-gradient(180deg, #fafbff 0%, #fff 100%);
}

.ai-title {
  font-size: 15px;
  font-weight: 600;
  color: #1f2329;
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ai-header-actions {
  display: flex;
  align-items: center;
  gap: 2px;
}

.ai-icon-btn {
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: transparent;
  border-radius: 8px;
  color: #6b7280;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}

.ai-icon-btn:hover {
  background: #f2f3f5;
  color: #1f2329;
}

/* ─── 消息区 ─── */
.ai-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}

.ai-body::-webkit-scrollbar {
  width: 6px;
}

.ai-body::-webkit-scrollbar-thumb {
  background: #dcdfe6;
  border-radius: 3px;
}

/* 空态 */
.ai-welcome {
  padding-top: 40px;
}

.ai-avatar-lg,
.ai-avatar-sm {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: linear-gradient(135deg, #6366f1 0%, #a855f7 50%, #ec4899 100%);
  flex: none;
}

.ai-avatar-lg {
  width: 64px;
  height: 64px;
  margin-bottom: 18px;
}

.ai-avatar-sm {
  width: 28px;
  height: 28px;
  margin-right: 8px;
}

.ai-welcome-text {
  font-size: 19px;
  font-weight: 600;
  color: #1f2329;
  margin-bottom: 22px;
}

.ai-brand {
  background: linear-gradient(90deg, #ec4899, #f59e0b);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  border-bottom: 2px solid #a855f7;
  padding-bottom: 1px;
}

.ai-suggestions {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
}

.ai-suggestion {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 9px 16px;
  border: 1px solid #ebedf0;
  border-radius: 999px;
  background: #fff;
  font-size: 13px;
  color: #1f2329;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s;
}

.ai-suggestion:hover {
  border-color: #a855f7;
  box-shadow: 0 2px 8px rgba(168, 85, 247, 0.15);
}

.ai-suggestion-icon {
  font-size: 14px;
  line-height: 1;
}

/* 消息气泡 */
.ai-msg-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.ai-msg {
  display: flex;
  align-items: flex-start;
}

.ai-msg--user {
  justify-content: flex-end;
}

.ai-bubble {
  max-width: 82%;
  padding: 9px 13px;
  border-radius: 12px;
  font-size: 13.5px;
  line-height: 1.65;
  word-break: break-word;
}

.ai-msg--user .ai-bubble {
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: #fff;
  border-top-right-radius: 4px;
}

.ai-msg--ai .ai-bubble {
  background: #f5f6f8;
  color: #1f2329;
  border-top-left-radius: 4px;
}

.ai-plain,
.ai-md {
  white-space: pre-wrap;
}

.ai-md :deep(.ai-code) {
  margin: 8px 0;
  padding: 10px 12px;
  background: #1f2329;
  color: #e5e7eb;
  border-radius: 8px;
  font-size: 12.5px;
  line-height: 1.6;
  overflow-x: auto;
  white-space: pre;
}

.ai-md :deep(.ai-inline-code) {
  padding: 1px 5px;
  background: #e8eaed;
  border-radius: 4px;
  font-size: 12.5px;
  color: #c7254e;
}

.ai-md :deep(.ai-md-h) {
  font-weight: 600;
  margin: 6px 0 2px;
}

/* 打字动画 */
.ai-typing {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  height: 18px;
}

.ai-typing i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #a1a7b3;
  animation: ai-blink 1.2s infinite ease-in-out;
}

.ai-typing i:nth-child(2) { animation-delay: 0.2s; }
.ai-typing i:nth-child(3) { animation-delay: 0.4s; }

@keyframes ai-blink {
  0%, 60%, 100% { opacity: 0.25; transform: translateY(0); }
  30% { opacity: 1; transform: translateY(-3px); }
}

/* ─── 输入区 ─── */
.ai-footer {
  flex: none;
  margin: 0 12px 12px;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  transition: border-color 0.15s;
}

.ai-footer:focus-within {
  border-color: #a855f7;
}

.ai-input {
  width: 100%;
  border: none;
  outline: none;
  resize: none;
  padding: 12px 14px 4px;
  background: transparent;
  font-size: 13.5px;
  line-height: 1.6;
  color: #1f2329;
  font-family: inherit;
  box-sizing: border-box;
}

.ai-input::placeholder {
  color: #bcc0c7;
}

.ai-footer-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 10px 8px 14px;
}

.ai-hint {
  font-size: 11px;
  color: #bcc0c7;
  user-select: none;
}

.ai-send-btn {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 50%;
  background: linear-gradient(135deg, #6366f1, #a855f7);
  color: #fff;
  cursor: pointer;
  transition: opacity 0.15s, transform 0.15s;
}

.ai-send-btn:hover:not(:disabled) {
  transform: scale(1.06);
}

.ai-send-btn:disabled {
  background: #e5e7eb;
  color: #b7bcc4;
  cursor: not-allowed;
}

.ai-send-btn--stop {
  background: #f56c6c;
}

/* ─── 历史抽屉 ─── */
.ai-history {
  position: absolute;
  inset: 0;
  background: #fff;
  display: flex;
  flex-direction: column;
  z-index: 5;
}

.ai-history-header {
  flex: none;
  height: 48px;
  padding: 0 12px 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #f0f0f0;
  font-size: 15px;
  font-weight: 600;
  color: #1f2329;
}

.ai-history-body {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.ai-history-body::-webkit-scrollbar {
  width: 6px;
}

.ai-history-body::-webkit-scrollbar-thumb {
  background: #dcdfe6;
  border-radius: 3px;
}

.ai-history-empty {
  padding: 40px 0;
  text-align: center;
  font-size: 13px;
  color: #a1a7b3;
}

.ai-history-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 9px;
  cursor: pointer;
  transition: background 0.15s;
}

.ai-history-item:hover {
  background: #f5f6f8;
}

.ai-history-item--active {
  background: #f3ebff;
}

.ai-history-info {
  min-width: 0;
  flex: 1;
}

.ai-history-title {
  font-size: 13.5px;
  color: #1f2329;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ai-history-meta {
  margin-top: 3px;
  font-size: 11.5px;
  color: #a1a7b3;
}

.ai-history-del {
  flex: none;
  width: 26px;
  height: 26px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: transparent;
  border-radius: 6px;
  color: #b7bcc4;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.15s, color 0.15s, background 0.15s;
}

.ai-history-item:hover .ai-history-del {
  opacity: 1;
}

.ai-history-del:hover {
  background: #fef0f0;
  color: #f56c6c;
}

/* ─── 模型选择器浮层 ─── */
.ai-model-picker {
  position: absolute;
  top: 52px;
  right: 84px;
  z-index: 40;
  min-width: 260px;
  max-width: 320px;
  max-height: 420px;
  overflow-y: auto;
  background: #fff;
  border: 1px solid #ebeef5;
  border-radius: 10px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.12);
  padding: 8px;
}

.ai-model-picker-head {
  padding: 6px 10px 8px;
  font-size: 12px;
  color: #a1a7b3;
  border-bottom: 1px solid #f0f0f0;
}

.ai-model-group {
  padding: 8px 10px 4px;
  font-size: 11px;
  font-weight: 600;
  color: #6b7280;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.ai-model-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: 7px;
  cursor: pointer;
  font-size: 13px;
  color: #1f2329;
  transition: background 0.15s;
}

.ai-model-item:hover:not(.ai-model-item--disabled) {
  background: #f3ebff;
}

.ai-model-item--active {
  background: #f3ebff;
  color: #7c3aed;
  font-weight: 500;
}

.ai-model-item--disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.ai-model-item-hint {
  font-size: 11px;
  color: #f56c6c;
}

.ai-model-item-check {
  flex: none;
  color: #7c3aed;
}

/* ─── 消息气泡上的模型标签 ─── */
.ai-model-tag {
  margin: 2px 0 0 36px;
  font-size: 10.5px;
  color: #a1a7b3;
  user-select: none;
}

/* ─── 管理抽屉里的新增表单 ─── */
.ai-model-form {
  margin-top: 12px;
  padding: 12px;
  border: 1px dashed #e5e7eb;
  border-radius: 10px;
  background: #fafbff;
}

.ai-model-form-title {
  font-size: 13px;
  font-weight: 600;
  color: #1f2329;
  margin-bottom: 10px;
}

.ai-model-form-row {
  display: flex;
  flex-direction: column;
  margin-bottom: 8px;
}

.ai-model-form-row label {
  font-size: 11.5px;
  color: #6b7280;
  margin-bottom: 3px;
  user-select: none;
}

.ai-model-form-row--inline label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #1f2329;
  cursor: pointer;
}

.ai-model-input {
  width: 100%;
  padding: 6px 9px;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  font-size: 12.5px;
  color: #1f2329;
  background: #fff;
  outline: none;
  transition: border-color 0.15s;
  box-sizing: border-box;
  font-family: inherit;
}

.ai-model-input:focus {
  border-color: #a855f7;
}

.ai-model-form-submit {
  width: 100%;
  margin-top: 4px;
  padding: 7px 12px;
  border: none;
  border-radius: 7px;
  background: linear-gradient(135deg, #6366f1, #a855f7);
  color: #fff;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: opacity 0.15s;
}

.ai-model-form-submit:hover {
  opacity: 0.9;
}

/* ─── 过渡动画 ─── */
.ai-pop-enter-active,
.ai-pop-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.ai-pop-enter-from,
.ai-pop-leave-to {
  opacity: 0;
  transform: translateY(16px) scale(0.97);
}

.ai-history-enter-active,
.ai-history-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.ai-history-enter-from,
.ai-history-leave-to {
  opacity: 0;
  transform: translateX(24px);
}
</style>
