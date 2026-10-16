<template>
  <div class="register-page">
    <div class="register-panel">
      <div class="register-brand">
        <img :src="brandLogoSrc(brand)" alt="logo" class="register-logo" />
        <h1 class="register-title">{{ brand.productName }}</h1>
        <p class="register-sub">注册体验账号 · 即开即用</p>
      </div>

      <el-form ref="formRef" :model="form" :rules="rules" size="large" @submit.prevent>
        <el-form-item prop="username">
          <el-input v-model="form.username" placeholder="用户名（3-30 位字母数字）" :prefix-icon="User" autocomplete="username" />
          <div v-if="usernameState === 'checking'" class="username-hint username-hint--checking">正在检测可用性…</div>
          <div v-else-if="usernameState === 'free'" class="username-hint username-hint--free">该用户名可用</div>
          <div v-else-if="usernameState === 'taken'" class="username-hint username-hint--taken">该用户名已被占用，换一个试试</div>
        </el-form-item>
        <el-form-item prop="display_name">
          <el-input v-model="form.display_name" placeholder="昵称（可选）" :prefix-icon="EditPen" />
        </el-form-item>
        <el-form-item prop="password">
          <el-input v-model="form.password" type="password" placeholder="密码（至少 8 位）" show-password :prefix-icon="Lock" autocomplete="new-password" />
        </el-form-item>
        <el-form-item prop="confirm">
          <el-input v-model="form.confirm" type="password" placeholder="再输入一次密码" show-password :prefix-icon="Lock" autocomplete="new-password" />
        </el-form-item>
        <el-form-item prop="captcha_code">
          <div class="captcha-row">
            <el-input v-model="form.captcha_code" placeholder="图形验证码" maxlength="4" :prefix-icon="Key" />
            <img v-if="captchaImage" :src="captchaImage" class="captcha-img" title="看不清？点击刷新" @click="refreshCaptcha" alt="验证码" />
            <span v-else class="captcha-img captcha-loading">…</span>
          </div>
        </el-form-item>
        <el-button type="primary" class="register-btn" :loading="loading" :disabled="usernameState === 'checking' || usernameState === 'taken'" @click="handleRegister">注册并进入</el-button>
        <div class="register-foot">
          <RouterLink to="/login">已有账号？返回登录</RouterLink>
        </div>
      </el-form>

      <p class="register-note">体验账号可使用文档编辑、表格、AI 辅助等基础能力（每账号 AI 调用 10 次、文档/表格各 5 份）； 协同、知识库等组织级能力为企业版，欢迎联系我们了解。</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { User, Lock, EditPen, Key } from '@element-plus/icons-vue'
import { registerStatus, register as apiRegister, getCaptcha, checkUsername } from '../../api/modules/auth'
import { useUserStore } from '../../stores/user'
import { useBranding, brandLogoSrc } from '../../config/branding'

const router = useRouter()
const userStore = useUserStore()
const { brand } = useBranding()

const formRef = ref<FormInstance>()
const loading = ref(false)
const enabled = ref(true)
const captchaId = ref('')
const captchaImage = ref('')

async function refreshCaptcha() {
  try {
    const res = await getCaptcha()
    captchaId.value = res.data.captcha_id
    captchaImage.value = res.data.image_base64
  } catch {
    /* 加载失败时提交会得到明确报错 */
  }
}

const form = reactive({
  username: '',
  display_name: '',
  password: '',
  confirm: '',
  captcha_code: '',
})

// 用户名占用即时检测：格式通过后防抖 500ms 查询，序号防旧响应覆盖新输入
type UsernameState = 'idle' | 'checking' | 'free' | 'taken'
const usernameState = ref<UsernameState>('idle')
let usernameCheckSeq = 0
let usernameDebounce: ReturnType<typeof setTimeout> | undefined
watch(
  () => form.username,
  v => {
    usernameState.value = 'idle'
    clearTimeout(usernameDebounce)
    const name = v.trim()
    if (!/^[A-Za-z0-9_.@-]{3,30}$/.test(name)) return // 格式问题交给表单校验提示
    usernameState.value = 'checking'
    usernameDebounce = setTimeout(async () => {
      const seq = ++usernameCheckSeq
      try {
        const res = await checkUsername(name)
        if (seq !== usernameCheckSeq) return
        usernameState.value = res.data?.available === false ? 'taken' : 'free'
      } catch {
        if (seq === usernameCheckSeq) usernameState.value = 'idle'
      }
    }, 500)
  },
)

const rules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_.@-]{3,30}$/, message: '3-30 位字母、数字或 _ . @ -', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 8, message: '密码长度至少 8 位', trigger: 'blur' },
  ],
  confirm: [
    {
      validator: (_r, v: string, cb) => {
        if (v !== form.password) cb(new Error('两次输入的密码不一致'))
        else cb()
      },
      trigger: 'blur',
    },
  ],
  captcha_code: [{ required: true, message: '请输入图形验证码', trigger: 'blur' }],
}

async function handleRegister() {
  if (!formRef.value) return
  await formRef.value.validate(async valid => {
    if (!valid) return
    loading.value = true
    try {
      await userStore.register(form.username, form.password, form.display_name || undefined, {
        captcha_id: captchaId.value,
        captcha_code: form.captcha_code,
      })
      ElMessage.success('注册成功，欢迎使用')
      void router.push('/management')
    } catch (e: unknown) {
      const status = (e as { response?: { status?: number } }).response?.status
      const detail = (e as { response?: { data?: { detail?: string } } }).response?.data?.detail
      // 非「用户名占用」的失败先探测一次：网络瞬断等场景账号可能已建成，
      // 此时引导直接登录，避免用户反复注册只撞「用户名被占用」
      if (status !== 409) {
        try {
          const probe = await checkUsername(form.username.trim())
          if (probe.data?.available === false) {
            ElMessage.warning('该用户名已注册成功，请直接登录')
            void router.push('/login')
            return
          }
        } catch {
          /* 探测失败按原样提示 */
        }
      }
      ElMessage.error(detail || '注册失败，请稍后再试')
      void refreshCaptcha()
      form.captcha_code = ''
    } finally {
      loading.value = false
    }
  })
}

onMounted(async () => {
  try {
    const res = await registerStatus()
    enabled.value = !!res.data?.enabled
    if (!enabled.value) {
      ElMessage.warning('当前未开放注册')
      void router.push('/login')
    }
    await refreshCaptcha()
  } catch {
    enabled.value = false
  }
})
</script>

<style scoped>
.register-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--el-bg-color-page, #f2f4f7);
  padding: 24px;
}

.register-panel {
  width: 400px;
  max-width: 100%;
  background: var(--el-bg-color, #fff);
  border-radius: 10px;
  padding: 32px 32px 24px;
  box-shadow: 0 6px 24px rgba(31, 35, 41, 0.08);
}

.register-brand {
  text-align: center;
  margin-bottom: 20px;
}

.register-logo {
  width: 44px;
  height: 44px;
}

.register-title {
  font-size: 22px;
  margin: 8px 0 4px;
  color: var(--el-text-color-primary);
}

.register-sub {
  color: var(--el-text-color-secondary);
  font-size: 13px;
  margin: 0 0 8px;
}

.register-btn {
  width: 100%;
  margin-top: 4px;
}

.register-foot {
  text-align: center;
  margin-top: 12px;
  font-size: 13px;
}

.register-foot a {
  color: var(--el-color-primary);
  text-decoration: none;
}

.captcha-row {
  display: flex;
  gap: 10px;
  width: 100%;
  align-items: center;
}

.captcha-img {
  height: 40px;
  border-radius: 4px;
  cursor: pointer;
  flex-shrink: 0;
}

.captcha-loading {
  width: 110px;
  text-align: center;
}

.username-hint {
  width: 100%;
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.4;
}

.username-hint--checking {
  color: var(--el-text-color-secondary);
}

.username-hint--free {
  color: var(--el-color-success);
}

.username-hint--taken {
  color: var(--el-color-danger);
}

.register-note {
  margin: 16px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--el-text-color-secondary);
  border-top: 1px solid var(--el-border-color-lighter);
  padding-top: 12px;
}
</style>
