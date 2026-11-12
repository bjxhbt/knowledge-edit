<template>
  <div class="login-page">
    <!-- 品牌区（≥960px 显示）：渐变背景 + 特性点 -->
    <aside class="login-brand">
      <div class="login-brand__body">
        <p class="login-brand__sub">从素材准备到成稿交付，写作全流程智能化</p>
        <ul class="login-brand__features">
          <li>
            <span class="feature-icon"
              ><el-icon><EditPen /></el-icon
            ></span>
            <div><strong>专业排版</strong><span>公文国标与通用版式，所见即所得分页</span></div>
          </li>
          <li>
            <span class="feature-icon"
              ><el-icon><Connection /></el-icon
            ></span>
            <div><strong>实时协同</strong><span>多人同编一稿，光标同步、版本可溯</span></div>
          </li>
          <li>
            <span class="feature-icon"
              ><el-icon><MagicStick /></el-icon
            ></span>
            <div><strong>AI 写作</strong><span>模板成稿、智能改写、全文校对</span></div>
          </li>
          <li>
            <span class="feature-icon"
              ><el-icon><Lock /></el-icon
            ></span>
            <div><strong>安全开放</strong><span>多租户隔离，开放 API 与外部系统互通</span></div>
          </li>
        </ul>
      </div>
      <div class="login-brand__foot">© {{ new Date().getFullYear() }} {{ brand.productName || APP_NAME }}</div>
      <div class="login-brand__deco login-brand__deco--1" aria-hidden="true"></div>
      <div class="login-brand__deco login-brand__deco--2" aria-hidden="true"></div>
    </aside>

    <!-- 正中主角：竖排品牌大字，骑在明暗交界上 -->
    <div class="login-hero-mark" role="img" :aria-label="brand.productName || APP_NAME">
      <span class="hero-char hero-char--left" aria-hidden="true" :data-ch="heroText[0]">{{ heroText[0] }}</span>
      <span class="hero-char hero-char--right" aria-hidden="true" :data-ch="heroText[1]">{{ heroText[1] }}</span>
    </div>

    <!-- 表单区 -->
    <main class="login-main">
      <div class="login-card">
        <div class="login-card__brand">
          <img :src="loginLogoSrc" alt="" />
          <span>{{ brand.productName }}</span>
        </div>
        <p class="login-lead">请登录以继续使用</p>

        <el-form ref="formRef" :model="form" :rules="rules" @submit.prevent="handleLogin" class="login-form">
          <el-form-item prop="username">
            <el-input v-model="form.username" placeholder="用户名" size="large" :prefix-icon="User" />
          </el-form-item>
          <el-form-item prop="password">
            <el-input v-model="form.password" type="password" placeholder="密码" size="large" :prefix-icon="Lock" show-password @keyup.enter="handleLogin" />
          </el-form-item>
          <el-form-item>
            <el-checkbox v-model="rememberMe">记住用户名</el-checkbox>
          </el-form-item>
          <el-form-item v-if="captchaEnabled">
            <div class="captcha-row">
              <el-input v-model="captchaCode" placeholder="图形验证码" maxlength="4" size="large" />
              <img v-if="captchaImage" :src="captchaImage" class="captcha-img" title="看不清？点击刷新" @click="refreshCaptcha" alt="验证码" />
              <span v-else class="captcha-img captcha-loading">…</span>
            </div>
          </el-form-item>
          <el-form-item>
            <el-button type="primary" size="large" :loading="loading" :disabled="loading" class="login-btn" @click="handleLogin">
              <span>{{ loading ? '登录中...' : '登 录' }}</span>
            </el-button>
          </el-form-item>
          <el-form-item v-if="registerEnabled">
            <el-button size="large" class="sso-btn" @click="router.push('/register')">
              <span>注册体验账号</span>
            </el-button>
          </el-form-item>
          <template v-if="ssoEntryEnabled || iamEnabled">
            <div class="sso-divider">或</div>
            <el-form-item>
              <el-button size="large" class="sso-btn" @click="handleSso">
                <el-icon><Connection /></el-icon>
                <span>{{ iamEnabled ? '认证中心登录' : '单点登录' }}</span>
              </el-button>
            </el-form-item>
          </template>
          <template v-if="cosEnabled">
            <div class="sso-divider">或</div>
            <el-form-item>
              <el-button size="large" class="sso-btn" @click="handleCos">
                <el-icon><Connection /></el-icon>
                <span>协同办公用户由此进入</span>
              </el-button>
            </el-form-item>
          </template>
        </el-form>
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onBeforeMount, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock, Connection, EditPen, MagicStick } from '@element-plus/icons-vue'
import { useUserStore } from '../../stores/user'
import { APP_NAME } from '../../config/app'
import { useBranding, brandLogoSrc } from '../../config/branding'
import { registerStatus, getCaptcha } from '../../api/modules/auth'
import { redirectToSsoAuth, ssoEntryEnabled, stashSsoReturnUrl } from '../../config/sso'
import { redirectToOauthAuth, iamEnabled } from '../../config/iam'
import { cosEnabled, getCosLoginUrl } from '../../config/cos'
import { STORAGE_KEYS } from '../../config/storage'
import { applyThemeVisual, initTheme, DEFAULT_THEME } from '../../config/themes'
import { prefetchRoutes } from '../../utils/routePrefetch'
import { getApiErrorMessage } from '../../api/request'

// 登录页不受用户所选配色主题影响：进入时强制默认主题（仅视觉，不落盘），离开时从存储还原
onBeforeMount(() => applyThemeVisual(DEFAULT_THEME))
onBeforeUnmount(() => initTheme())

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const { brand } = useBranding()
const loginLogoSrc = computed(() => brandLogoSrc(brand.value))
const registerEnabled = ref(false)
const captchaEnabled = ref(false)
const captchaId = ref('')
const captchaImage = ref('')
const captchaCode = ref('')

async function refreshCaptcha() {
  try {
    const res = await getCaptcha()
    captchaId.value = res.data.captcha_id
    captchaImage.value = res.data.image_base64
  } catch {
    /* 忽略：提交时服务端会给出明确提示 */
  }
}
void registerStatus()
  .then(r => {
    registerEnabled.value = !!r.data?.enabled
    captchaEnabled.value = registerEnabled.value
    if (captchaEnabled.value) void refreshCaptcha()
  })
  .catch(() => {})
const formRef = ref()
const loading = ref(false)
const rememberMe = ref(localStorage.getItem(STORAGE_KEYS.rememberUsername) === 'true')
// 竖排大字取品牌名前两字，保持版式
// （brand 是 ref：模板自动解包，脚本里要 .value）
// 登录页大字取简称（知枢）：productName 为全称「信恒知枢」，取前两字会显示公司前缀
const heroText = computed(() => (brand.value.shortName || brand.value.productName || APP_NAME).slice(0, 2))
// ssoEntryEnabled（登录页 SSO 按钮）= production + 本地 development；与 ssoEnabled（自动跳 SSO）区分

const form = reactive({
  username: localStorage.getItem(STORAGE_KEYS.savedUsername) || '',
  password: '',
})

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function handleLogin() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await userStore.login(form.username, form.password, captchaEnabled.value ? { captcha_id: captchaId.value, captcha_code: captchaCode.value } : undefined)
    if (rememberMe.value) {
      localStorage.setItem(STORAGE_KEYS.savedUsername, form.username)
      localStorage.setItem(STORAGE_KEYS.rememberUsername, 'true')
    } else {
      localStorage.removeItem(STORAGE_KEYS.savedUsername)
      localStorage.removeItem(STORAGE_KEYS.rememberUsername)
    }
    ElMessage.success('登录成功')
    // 登录参数保留（契约 §4.4）：守卫跳登录时带 redirect（仅站内相对路径，防开放重定向）
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    const landing = redirect && redirect.startsWith('/') && !redirect.startsWith('//') ? redirect : '/management'
    // 登录成功即预热落地页 chunk（Layout 壳 + 页面组件）：与下方 router.push 竞速下载，
    // 模块缓存去重，把首跳「点登录→现下两个 chunk」的串行瀑布提前展开
    prefetchRoutes(router, [landing])
    router.push(landing)
  } catch (e: any) {
    const msg = getApiErrorMessage(e, '登录失败，请检查用户名和密码')
    ElMessage.error(msg)
    if (captchaEnabled.value) {
      void refreshCaptcha()
      captchaCode.value = ''
    }
  } finally {
    loading.value = false
  }
}

async function handleSso() {
  // 授权 URL 由后端生成（client_id 等配置只在后端），获取后跳转。
  // 认证中心模式走 OAuth，其余走新1 SSO（两模式互斥，不会同时启用）
  // 登录参数保留（文档中台落地页等带参直达页）：跳授权前暂存回跳地址（仅站内相对路径）
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  if (redirect && redirect.startsWith('/') && !redirect.startsWith('//')) {
    stashSsoReturnUrl(`${window.location.origin}${(import.meta.env.VITE_BASE || '/').replace(/\/$/, '')}${redirect}`)
  }
  if (iamEnabled) {
    await redirectToOauthAuth()
    return
  }
  await redirectToSsoAuth()
}

function handleCos() {
  // 协同办公伪单点：跳协同办公登录页（用户登录后从协同办公菜单带 token+source 回 /cos/entry）
  window.location.href = getCosLoginUrl()
}
</script>

<style scoped>
.login-page {
  position: relative;
  min-height: 100vh;
  display: flex;
  background: var(--color-bg);
}

/* ── 正中大字：骑在明暗交界 ──────────────────────────── */
.login-hero-mark {
  position: absolute;
  /* 与品牌区宽度一致：宽屏落在渐变/留白的交界上；窄屏品牌区隐藏后居中 */
  left: 46%;
  top: 50%;
  transform: translate(-50%, -50%);
  z-index: 5;
  /* 显式纵向堆叠：不依赖 writing-mode 流方向（vertical-rl 的块轴是横向，
     两个块级字会左右分列）；每字独立成行再水平错位 */
  display: flex;
  flex-direction: column;
  align-items: center;
  font-size: clamp(96px, 16vh, 160px);
  font-weight: 900;
  font-synthesis: weight;
  line-height: 1.06;
  font-family: '长城小标宋体A', 'Noto Serif SC', 'STZhongsong', 'SimSun', serif;
  pointer-events: none;
}

/* 窄屏：品牌区隐藏后页面改为纵向排布，大字退出绝对定位（否则居中即压住
   登录卡片），改为文档流置顶在卡片上方并收小一档——保留标题又不挡表单。
   全局 html/body/#app 锁高 overflow:hidden，大字进流后超矮视口（手机横屏等）
   装不下，需本页自带滚动兜底 */
@media (max-width: 959px) {
  .login-page {
    flex-direction: column;
    height: 100%;
    overflow-y: auto;
  }

  .login-hero-mark {
    position: static;
    transform: none;
    margin: 40px 24px 0;
    font-size: clamp(56px, 11vh, 84px);
  }

  /* .login-main 的窄屏覆写不能放这里：base .login-main 在文件更靠后处，
     同优先级后者胜，写在前面会被 flex:1/padding 覆盖——见文件末尾的媒体查询块 */
}

/* 单字层：
   - 主体颜色沿明暗交界硬切（同位双停靠点，零过渡带）：左半冰白、右半墨蓝
   - transform 错位与分界补偿共用同一个 --offset（em，随字号等比）：
     分界 = calc(50% ± offset)。无论字号随视口 clamp 到多大，切线都精确
     落在元素未偏移时的中心（即页面交界缝）上——百分比按固定字宽硬算
     会在别的屏幕尺寸上漂移，calc 同变量换算不会
   - 各自叠一层纵向色彩漂移让字色「不纯粹」
   - ::after 光照层：斜向高光带周期性扫过 */
.hero-char {
  --c-light: #ffffff;
  /* 右半字色取品牌主色的深色调（暗部），随主题走，不再写死墨蓝 */
  --c-dark: var(--brand-primary-active, #174673);
  --split: 50%;
  --offset: 0.11em;
  position: relative;
  display: block;
  color: transparent;
  background: linear-gradient(180deg, rgba(214, 232, 250, 0.34) 0%, rgba(23, 70, 115, 0.08) 52%, rgba(74, 144, 212, 0.2) 100%), linear-gradient(90deg, var(--c-light) var(--split), var(--c-dark) var(--split));
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.14) 0%, #000 22%, #000 100%);
  mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.14) 0%, #000 22%, #000 100%);
}

/* 「文」向左让、「枢」向右出：两字扇形错位；分界反向补偿（左移的字
   其本地分界右移同样的量，才能落回页面缝），偏移与补偿同源同量 */
.hero-char--left {
  transform: translateX(calc(-1 * var(--offset)));
  --split: calc(50% + var(--offset));
}

.hero-char--right {
  transform: translateX(var(--offset));
  --split: calc(50% - var(--offset));
}

.hero-char::after {
  content: attr(data-ch);
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  background: linear-gradient(105deg, transparent 38%, rgba(255, 255, 255, 0.95) 50%, transparent 62%);
  background-size: 260% 100%;
  background-position: 130% 0;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: hero-shine 4.6s cubic-bezier(0.4, 0, 0.2, 1) infinite;
  pointer-events: none;
}

/* 第二个字的光照稍晚进场，形成扫过两字的节奏 */
.hero-char--right::after {
  animation-delay: 0.14s;
}

@keyframes hero-shine {
  0%,
  58% {
    background-position: 130% 0;
  }
  88%,
  100% {
    background-position: -60% 0;
  }
}

/* 减少动效偏好：停用扫光，保留静态渐变 */
@media (prefers-reduced-motion: reduce) {
  .hero-char::after {
    animation: none;
    background: none;
  }
}

/* 窄屏：品牌区隐藏、整页浅底——大字从「骑界水印」转为前台标题：
   实心墨蓝渐变（原渐变头尾透明 + 顶部 mask 褪色，浅底上呈残缺发虚）；
   取消扇形错位与扫光（无明暗界可骑，错位只显没对齐、白扫光会闪没），
   两字居中与下方登录卡片对齐。
   注意 background 简写会把 base 规则的 background-clip 重置回 border-box，
   字会被 color:transparent 藏成实心色块——简写后必须重新声明 clip: text */
@media (max-width: 959px) {
  .hero-char {
    background: linear-gradient(180deg, var(--brand-primary, #2c73c3) 0%, var(--brand-primary-hover, #1e5a9e) 45%, var(--brand-primary-active, #174673) 100%);
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-mask-image: none;
    mask-image: none;
  }

  .hero-char--left,
  .hero-char--right {
    transform: none;
  }

  .hero-char::after {
    animation: none;
    background: none;
  }
}

/* ── 品牌区 ─────────────────────────────────────────── */
.login-brand {
  display: none;
  position: relative;
  flex: 0 0 46%;
  flex-direction: column;
  justify-content: space-between;
  padding: 48px 56px;
  color: #fff;
  overflow: hidden;
  background: radial-gradient(1200px 600px at -10% -20%, rgba(255, 255, 255, 0.22), transparent 55%), radial-gradient(900px 500px at 110% 115%, rgba(0, 0, 0, 0.3), transparent 60%), linear-gradient(135deg, var(--brand-primary-active, #174673) 0%, var(--brand-primary, #2c73c3) 58%, var(--brand-primary-light-3, #3d84d4) 100%);
}

@media (min-width: 960px) {
  .login-brand {
    display: flex;
  }
}

.login-brand__body {
  position: relative;
  z-index: 1;
  max-width: 420px;
  margin-top: auto;
  margin-bottom: auto;
}

.login-brand__sub {
  margin: 0 0 36px;
  font-size: 15px;
  color: rgba(255, 255, 255, 0.78);
}

.login-brand__features {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-gap: 18px;
  gap: 18px;
}

.login-brand__features li {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}

@supports not (gap: 1px) {
  .login-brand__features li > * + * {
    margin-left: 14px;
  }
}

.feature-icon {
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  color: #fff;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(4px);
}

.login-brand__features strong {
  display: block;
  font-size: 15px;
  margin-bottom: 2px;
}

.login-brand__features span {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.72);
}

.login-brand__foot {
  position: relative;
  z-index: 1;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
}

/* 装饰圆环（纯 CSS，不抢内容） */
.login-brand__deco {
  position: absolute;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.14);
  pointer-events: none;
}

.login-brand__deco--1 {
  width: 420px;
  height: 420px;
  right: -140px;
  top: 18%;
}

.login-brand__deco--2 {
  width: 260px;
  height: 260px;
  right: -40px;
  top: 32%;
  border-color: rgba(255, 255, 255, 0.1);
}

/* ── 表单区 ─────────────────────────────────────────── */
.login-main {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 24px;
}

.login-card {
  width: 400px;
  max-width: 100%;
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-xl);
  padding: 40px 36px;
  box-shadow:
    0 4px 6px -2px rgba(16, 24, 40, 0.03),
    0 18px 44px -12px rgba(16, 24, 40, 0.14);
}

.login-card__brand {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  margin-bottom: 16px;
}

.login-card__brand img {
  width: 34px;
  height: 34px;
  display: block;
}

.login-card__brand span {
  font-size: 20px;
  font-weight: 600;
  letter-spacing: 2px;
  color: var(--el-text-color-primary);
}

.login-lead {
  margin: 0 0 24px;
  text-align: center;
  font-size: 14px;
  color: var(--color-text-muted);
}

.login-form :deep(.el-input__wrapper) {
  border-radius: var(--radius-md);
}

.login-btn {
  width: 100%;
  border-radius: var(--radius-md);
  font-size: 15px;
  background: linear-gradient(135deg, var(--brand-primary) 0%, var(--brand-primary-active, #174673) 130%);
  border: none;
  transition:
    transform 0.15s ease,
    box-shadow 0.15s ease;
}

.login-btn:not(:disabled):hover {
  transform: translateY(-1px);
  box-shadow: 0 8px 18px -6px rgba(44, 115, 195, 0.5);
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

.sso-divider {
  text-align: center;
  font-size: 13px;
  color: var(--color-text-muted);
  margin: 4px 0 12px;
}

.sso-btn {
  width: 100%;
  border-radius: var(--radius-md);
  font-size: 15px;
}

.sso-btn :deep(.el-icon) {
  margin-right: 6px;
}

/* 窄屏表单区：弃弹性居中改固定节奏纵流——卡片若在剩余高度里垂直居中，
   视口越高 hero 与卡片之间的无结构空白越大（806×1082 档可达 210px）；
   hero→卡片固定 48px（4px 网格），多余留白全部落到页尾。
   本块必须位于 base .login-main 之后：同优先级后者胜，放前面会被
   base 的 flex:1 + align-items:center + padding 覆盖而不生效 */
@media (max-width: 959px) {
  .login-main {
    flex: 0 0 auto;
    padding: 48px 24px;
  }
}
</style>
