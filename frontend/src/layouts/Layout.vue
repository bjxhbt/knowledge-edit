<template>
  <div class="layout-container" :class="{ 'is-portal': uiStore.isPortal }">
    <el-aside :width="isCollapsed ? '64px' : '220px'" class="layout-aside">
      <div v-if="!uiStore.isPortal" class="logo-area">
        <div class="logo-icon">
          <img :src="brandMarkSrc" alt="" />
        </div>
        <span v-if="!isCollapsed" class="logo-text" :class="{ 'logo-text--long': brand.productName.length > 4 }">{{ brand.productName }}</span>
      </div>

      <el-menu :default-active="activeMenu" :collapse="isCollapsed" router class="sidebar-menu" @mouseover="onMenuMouseOver">
        <el-menu-item index="/management" data-route="/management" class="menu-home-brand">
          <el-icon><House /></el-icon>
          <template #title>{{ brand.productName }}</template>
        </el-menu-item>

        <template v-if="showCoreGroup">
          <div class="menu-divider" />
          <div class="menu-group-label">核心功能</div>
        </template>

        <el-menu-item v-if="menuVisible('/editor') && isModuleEnabled('editor') && userStore.hasPermission('doc:edit')" index="/editor" data-route="/editor">
          <el-icon><PenLine /></el-icon>
          <template #title>文档写作</template>
        </el-menu-item>
        <el-menu-item v-if="menuVisible('/collab') && isModuleEnabled('collab') && userStore.hasPermission('collab:use')" index="/collab" data-route="/collab">
          <el-icon><Users /></el-icon>
          <template #title>协同编辑<span v-if="showEnterpriseBeta" class="menu-beta-badge">企业版 Beta</span></template>
        </el-menu-item>
        <el-menu-item v-if="menuVisible('/generation') && isModuleEnabled('ai') && userStore.hasPermission('generation:use')" index="/generation" data-route="/generation">
          <el-icon><Sparkles /></el-icon>
          <template #title>AI 写作</template>
        </el-menu-item>
        <el-menu-item v-if="menuVisible('/knowledge') && isModuleEnabled('knowledge') && userStore.hasPermission('knowledge:use')" index="/knowledge" data-route="/knowledge">
          <el-icon><MessageCircle /></el-icon>
          <template #title>问答助手<span v-if="showEnterpriseBeta" class="menu-beta-badge">企业版 Beta</span></template>
        </el-menu-item>
        <el-menu-item v-if="menuVisible('/search') && canShowSearch" index="/search" data-route="/search">
          <el-icon><Search /></el-icon>
          <template #title>文件库检索<span v-if="showEnterpriseBeta" class="menu-beta-badge">企业版 Beta</span></template>
        </el-menu-item>

        <template v-if="showReviewGroup">
          <div class="menu-divider" />
          <div class="menu-group-label">文档审查</div>
        </template>

        <el-menu-item v-if="menuVisible('/proofread') && isModuleEnabled('ai') && userStore.hasPermission('proofread:use')" index="/proofread" data-route="/proofread">
          <el-icon><SpellCheck /></el-icon>
          <template #title>文档校对</template>
        </el-menu-item>
        <el-menu-item v-if="menuVisible('/compare') && isModuleEnabled('editor') && userStore.hasPermission('compare:use')" index="/compare" data-route="/compare">
          <el-icon><FileDiff /></el-icon>
          <template #title>文档比对</template>
        </el-menu-item>
        <el-menu-item v-if="menuVisible('/plagiarism') && isModuleEnabled('knowledge') && userStore.hasPermission('plagiarism:use')" index="/plagiarism" data-route="/plagiarism">
          <el-icon><FileSearch /></el-icon>
          <template #title>查重检测<span v-if="showEnterpriseBeta" class="menu-beta-badge">企业版 Beta</span></template>
        </el-menu-item>

        <template v-if="showAdminGroup">
          <div v-if="!isCollapsed" class="menu-divider" />
          <div v-if="!isCollapsed" class="menu-group-label">系统管理</div>

          <el-menu-item v-if="menuVisible('/settings') && (userStore.hasAnyPermission(['system:manage', 'user:manage', 'role:manage']) || isTrialUser)" :disabled="isTrialUser && !userStore.hasAnyPermission(['system:manage', 'user:manage', 'role:manage'])" index="/settings" data-route="/settings">
            <el-icon><Settings /></el-icon>
            <template #title>系统设置</template><span v-if="isTrialUser && !userStore.hasAnyPermission(['system:manage', 'user:manage', 'role:manage'])" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/log-management') && (userStore.hasPermission('log:view') || isTrialUser)" :disabled="isTrialUser && !userStore.hasPermission('log:view')" index="/log-management" data-route="/log-management">
            <el-icon><ScrollText /></el-icon>
            <template #title>日志管理</template><span v-if="isTrialUser && !userStore.hasPermission('log:view')" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/ai-config') && (userStore.hasPermission('ai:config') || isTrialUser)" :disabled="isTrialUser && !userStore.hasPermission('ai:config')" index="/ai-config" data-route="/ai-config">
            <el-icon><Cpu /></el-icon>
            <template #title>AI 配置</template><span v-if="isTrialUser && !userStore.hasPermission('ai:config')" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/search-debug') && (canShowSearchDebug || isTrialUser)" :disabled="isTrialUser && !canShowSearchDebug" index="/search-debug" data-route="/search-debug">
            <el-icon><FlaskConical /></el-icon>
            <template #title>检索调试</template><span v-if="isTrialUser && !canShowSearchDebug" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/openapi-manage') && ((isModuleEnabled('openapi') && userStore.hasPermission('openapi:manage')) || isTrialUser)" :disabled="isTrialUser && !userStore.hasPermission('openapi:manage')" index="/openapi-manage" data-route="/openapi-manage">
            <el-icon><Webhook /></el-icon>
            <template #title>API 接口管理</template><span v-if="isTrialUser && !userStore.hasPermission('openapi:manage')" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/prompt-templates') && ((isModuleEnabled('ai') && userStore.hasPermission('prompt:manage')) || isTrialUser)" :disabled="isTrialUser && !userStore.hasPermission('prompt:manage')" index="/prompt-templates" data-route="/prompt-templates">
            <el-icon><Terminal /></el-icon>
            <template #title>提示词管理</template><span v-if="isTrialUser && !userStore.hasPermission('prompt:manage')" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/search-terms') && (canShowSearchTerms || isTrialUser)" :disabled="isTrialUser && !canShowSearchTerms" index="/search-terms" data-route="/search-terms">
            <el-icon><TextSearch /></el-icon>
            <template #title>检索词管理</template><span v-if="isTrialUser && !canShowSearchTerms" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/knowledge-base') && (canShowKnowledgeBaseMenu || isTrialUser)" :disabled="isTrialUser && !canShowKnowledgeBaseMenu" index="/knowledge-base" data-route="/knowledge-base">
            <el-icon><FolderOpen /></el-icon>
            <template #title>知识库</template><span v-if="isTrialUser && !canShowKnowledgeBaseMenu" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/classification-dict') && ((isModuleEnabled('knowledge') && userStore.hasPermission('classification:manage')) || isTrialUser)" :disabled="isTrialUser && !userStore.hasPermission('classification:manage')" index="/classification-dict" data-route="/classification-dict">
            <el-icon><BookA /></el-icon>
            <template #title>知识库字典管理</template><span v-if="isTrialUser && !userStore.hasPermission('classification:manage')" class="menu-lock-badge">企业版</span>
          </el-menu-item>
          <el-menu-item v-if="menuVisible('/format-templates') && ((isModuleEnabled('editor') && userStore.hasPermission('format_template:manage')) || isTrialUser)" :disabled="isTrialUser && !userStore.hasPermission('format_template:manage')" index="/format-templates" data-route="/format-templates">
            <el-icon><LayoutTemplate /></el-icon>
            <template #title>排版模板管理</template><span v-if="isTrialUser && !userStore.hasPermission('format_template:manage')" class="menu-lock-badge">企业版</span>
          </el-menu-item>
        </template>
      </el-menu>

      <div class="sidebar-footer">
        <div class="collapse-btn" :class="{ 'is-collapsed': isCollapsed }" role="button" tabindex="0" :title="isCollapsed ? '展开菜单' : '收起菜单'" :aria-label="isCollapsed ? '展开菜单' : '收起菜单'" @click="toggleSidebar" @keydown.enter.prevent="toggleSidebar" @keydown.space.prevent="toggleSidebar">
          <el-icon>
            <ChevronsLeft v-if="!isCollapsed" />
            <ChevronsRight v-else />
          </el-icon>
        </div>
      </div>
    </el-aside>

    <el-header class="layout-header" :class="{ 'is-portal': uiStore.isPortal }" :style="portalHeaderStyle">
      <div v-if="uiStore.isPortal" class="header-brand" :class="`header-brand--${uiStore.variant}`">
        <img class="header-logo" :src="portalLogo" alt="logo" />
        <img class="header-name" :src="portalTitle" alt="名称" />
        <span v-if="isKjb" class="header-portal-tag">工作网</span>
      </div>
      <span v-else class="page-title">{{ currentPageTitle }}</span>
      <!-- 编辑器文件名/保存状态的挂载点（EditorPage Teleport 到此，紧随页面标题） -->
      <span class="layout-title-extra" aria-live="polite"></span>

      <div class="header-right" :class="{ 'header-right--portal': uiStore.isPortal }">
        <el-tooltip v-if="isDev" content="点击循环切换：旧 → 新1 → 新2" placement="bottom">
          <button type="button" class="ui-toggle-btn" @click="uiStore.toggle">
            <el-icon><RefreshCw /></el-icon>
            <span>{{ uiStore.layoutLabel }}</span>
          </button>
        </el-tooltip>
        <!-- 主题切换：科慧通 prod1/prod2 限超管，其余环境全员可用 -->
        <el-popover v-if="!themeSwitchAdminOnly || userStore.isSuperAdmin" :width="180" placement="bottom-end" trigger="click" popper-class="theme-popover">
          <template #reference>
            <button type="button" class="theme-toggle-btn" aria-label="切换主题外观">
              <el-icon><Paintbrush /></el-icon>
            </button>
          </template>
          <div class="theme-options">
            <button v-for="t in themeOptions" :key="t.id" type="button" class="theme-option" :class="{ 'is-active': t.id === currentTheme }" @click="selectTheme(t.id)">
              <span class="theme-swatch" :style="{ background: t.swatch }" />
              <span class="theme-name">{{ t.name }}</span>
              <el-icon v-if="t.id === currentTheme" class="theme-check"><Check /></el-icon>
            </button>
          </div>
        </el-popover>
        <!-- 根级 zoom（<1920 视口）下 Popper 定位双重缩放会偏出数百像素，popperZoomOptions 预除 zoom 修正 -->
        <el-dropdown trigger="click" :popper-options="popperZoomOptions" @command="handleUserCommand">
          <span class="user-dropdown">
            <el-icon><CircleUserRound /></el-icon>
            <span class="user-name">{{ userStore.user?.display_name || userStore.user?.username || '' }}</span>
            <el-icon class="el-icon--right"><ChevronDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="settings"
                ><el-icon><Settings /></el-icon>系统设置</el-dropdown-item
              >
              <el-dropdown-item v-if="!userStore.isSso" command="changePassword"
                ><el-icon><Lock /></el-icon>修改密码</el-dropdown-item
              >
              <el-dropdown-item v-if="!userStore.isSso" command="toggleDiscoverable"
                ><el-icon><Eye /></el-icon>协作可被搜索：{{ userStore.user?.discoverable === false ? '关' : '开' }}</el-dropdown-item
              >
              <el-dropdown-item command="logout" :divided="!userStore.isSso"
                ><el-icon><LogOut /></el-icon><span>{{ userStore.isSso ? '返回主系统' : '退出登录' }}</span></el-dropdown-item
              >
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </el-header>
    <el-main class="layout-main" :class="{ 'is-editor': route.path.startsWith('/editor') }">
      <router-view />
    </el-main>
    <footer v-if="uiStore.isPortal" class="layout-footer">
      <div class="footer-line">{{ footerInfo.copyright }}</div>
      <div class="footer-line">
        <span>技术支持电话：{{ footerInfo.phone }}</span>
        <span>咨询邮箱：{{ footerInfo.email }}</span>
      </div>
      <div class="footer-line footer-browsers">
        <span class="browser-label">国产浏览器适配</span>
        <span class="browser-item"> <img :src="tongxinImg" alt="" /><span>统信浏览器</span> </span>
        <span class="browser-item"> <img :src="qianxinImg" alt="" /><span>奇安信可信浏览器</span> </span>
        <span class="browser-item"> <img :src="img360" alt="" /><span>360安全浏览器</span> </span>
      </div>
    </footer>

    <!-- 系统设置：暗黑模式独立开关（叠加在配色主题之上）与键盘模式（焦点轮廓） -->
    <el-dialog v-model="settingsVisible" title="系统设置" width="420px" append-to-body :close-on-click-modal="false">
      <div class="settings-form">
        <div class="settings-form__item">
          <div class="settings-form__text">
            <div class="settings-form__name">暗黑模式</div>
            <div class="settings-form__desc">深色界面叠加在当前配色主题上，关闭后恢复主题配色</div>
          </div>
          <el-switch :model-value="darkMode" @change="(v: string | number | boolean) => setDarkMode(Boolean(v))" />
        </div>
        <div class="settings-form__item">
          <div class="settings-form__text">
            <div class="settings-form__name">键盘模式</div>
            <div class="settings-form__desc">显示控件焦点轮廓，按 Tab 键可依次选中界面上全部按钮</div>
          </div>
          <el-switch :model-value="keyboardMode" @change="(v: string | number | boolean) => applyKeyboardMode(Boolean(v))" />
        </div>
      </div>
      <template #footer>
        <el-button type="primary" @click="settingsVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- Change Password Dialog -->
    <el-dialog v-model="showPasswordDialog" title="修改密码" width="400px" :append-to-body="true">
      <el-form ref="pwdFormRef" :model="pwdForm" :rules="pwdRules" label-width="80px">
        <el-form-item label="原密码" prop="old_password">
          <el-input v-model="pwdForm.old_password" type="password" show-password />
        </el-form-item>
        <el-form-item label="新密码" prop="new_password">
          <el-input v-model="pwdForm.new_password" type="password" show-password />
        </el-form-item>
        <el-form-item label="确认密码" prop="confirm_password">
          <el-input v-model="pwdForm.confirm_password" type="password" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showPasswordDialog = false">取消</el-button>
        <el-button type="primary" :loading="changingPassword" @click="handleChangePassword">确认修改</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, reactive, onBeforeUnmount, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { House, PenLine, Users, Sparkles, MessageCircle, Search, SpellCheck, FileDiff, FileSearch, Settings, ScrollText, Cpu, Webhook, Terminal, TextSearch, FlaskConical, FolderOpen, BookA, LayoutTemplate, ChevronsLeft, ChevronsRight, RefreshCw, Paintbrush, Check, CircleUserRound, ChevronDown, Lock, LogOut, Eye } from 'lucide-vue-next'
import { FOOTER_KJB, FOOTER_XTJS } from '../config/app'
import { getInitialBrand, brandLogoSrc } from '../config/branding'
import { resolveCustomization } from '../customizations/registry'

// 侧边栏统一品牌标（与 favicon/登录/注册页同源），按部署前缀取 public 产物
const brand = getInitialBrand()
const brandMarkSrc = brandLogoSrc(brand)

// 定制层 hideMenus：版本级隐藏菜单项（customizations/editions.ts 声明）；空集=全显。
// 只影响入口可见性，不动路由与权限——直链访问仍按守卫规则放行
const hiddenMenuPaths = new Set(resolveCustomization().hideMenus ?? [])
const menuVisible = (path: string) => !hiddenMenuPaths.has(path)

// 企业能力菜单（协同/知识库组）的「企业版 Beta」标：定制层 menuBetaBadges 显式
// 声明优先（体验版，customizations/editions.ts），未声明回退品牌缺省
// （default 品牌即体验/社区形态）；kjb/xtjs 生产租户不挂营销标
const showEnterpriseBeta = resolveCustomization().menuBetaBadges ?? getInitialBrand().id === 'default'
import { getExitTarget } from '../config/exit'
import { isModuleEnabled } from '../config/modules'
import { useUserStore } from '../stores/user'
import { useUiStore } from '../stores/ui'
import { useTheme, useDarkMode, themeSwitchAdminOnly } from '../config/themes'
import { changePassword, setDiscoverability } from '../api/modules/auth'
import { canShowKnowledgeBase, canShowKnowledgeSearch, canShowSearchTermManage } from '../utils/knowledgeMenuPermission'
import { prefetchRoutes, queueIdlePrefetch } from '../utils/routePrefetch'
import { popperZoomOptions } from '@zhishu/editor/utils/popperZoom'
import tongxinImg from '../assets/footer/tongxin.png'
import qianxinImg from '../assets/footer/qianxin.png'
import img360 from '../assets/footer/360.png'
import header2Img from '../assets/header/header2.jpg'
import headerXtjsImg from '../assets/header/header-xtjs.png'
import logoImg from '../assets/header/logo.png'
import nameImg from '../assets/header/name80.svg'
import logoXtjsImg from '../assets/header/logo-xtjs.png'
import titleXtjsImg from '../assets/header/title-xtjs.png'
import { getApiErrorMessage } from '../api/request'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const isTrialUser = computed(() => userStore.user?.role_code === 'trial')
const uiStore = useUiStore()
const { theme: currentTheme, options: themeOptions, applyTheme } = useTheme()
// ===== 系统设置（用户下拉入口）：暗黑模式独立开关 + 键盘模式（焦点轮廓） =====
const { darkMode, setDarkMode } = useDarkMode()
const settingsVisible = ref(false)
const KEYBOARD_MODE_KEY = 'gov-keyboard-mode'
const keyboardMode = ref(false)
function applyKeyboardMode(on: boolean) {
  keyboardMode.value = on
  document.documentElement.classList.toggle('keyboard-mode', on)
  try {
    window.localStorage.setItem(KEYBOARD_MODE_KEY, on ? '1' : '')
  } catch {
    /* ignore */
  }
}
function openSettings() {
  settingsVisible.value = true
}
// 启动恢复键盘模式（暗黑模式由 initTheme 统一恢复）
try {
  if (window.localStorage.getItem(KEYBOARD_MODE_KEY) === '1') applyKeyboardMode(true)
} catch {
  /* ignore */
}
const isDev = import.meta.env.DEV
const isCollapsed = ref(false)
// 用户最近一次手动收起偏好：回到宽屏时沿用
let userCollapsed = false
// <1920 窄窗口自动收起侧边栏为图标模式，给编辑器三栏等工作台让出正文宽度
const narrowViewport = window.matchMedia('(max-width: 1919px)')
function syncSidebarToViewport() {
  if (narrowViewport.matches) isCollapsed.value = true
  else isCollapsed.value = userCollapsed
}
function toggleSidebar() {
  isCollapsed.value = !isCollapsed.value
  userCollapsed = isCollapsed.value
}
syncSidebarToViewport()
narrowViewport.addEventListener('change', syncSidebarToViewport)
onBeforeUnmount(() => narrowViewport.removeEventListener('change', syncSidebarToViewport))

// 整体视口缩放：界面按 1920 设计宽度排版，视口更窄时把根节点整体缩小
// （等价浏览器 Ctrl+减号），字体/面板/纸张等比变小，编辑器恢复完整显示。
// 必须用根节点 zoom 而非 transform: scale——根级 zoom 是页面级坐标系缩放，
// 编辑器内 getBoundingClientRect + fixed 定位的浮层（缩放手柄/表格条/修订条）不会错位。
// 比例按 5% 步进取整并留死区，避免拖拽窗口在步进边界来回震荡。
const VIEWPORT_DESIGN_WIDTH = 1920
const VIEWPORT_ZOOM_MIN = 0.8
// 根级 zoom 是否同步改变 innerWidth 口径：新内核（CSS Viewport 规范）改变，旧内核不变。
// 启动时同步探针标定一次（同帧设置并还原，无可见闪烁）；旧内核按原口径取 innerWidth，避免比例逐次衰减
const zoomAffectsInnerWidth = (() => {
  const before = window.innerWidth
  document.documentElement.style.zoom = '0.5'
  const after = window.innerWidth
  document.documentElement.style.zoom = ''
  return Math.abs(after - before) > 1
})()
function applyViewportScale() {
  // 缩放豁免（CollabPage excel 编辑页）：Univer 的指针命中/编辑器绘制把视觉偏移直接当
  // 本地坐标用（不感知祖先 zoom），任何非 1 的根 zoom 都会让选区与编辑框偏左上
  // （实测 zoom 0.8 下 4 点映射全部偏小 20%）——该页面必须保持视觉=本地 1:1
  if (document.body.dataset.viewportScaleExempt === '1') {
    document.documentElement.style.zoom = ''
    document.documentElement.style.setProperty('--app-height', `${window.innerHeight}px`)
    return
  }
  const current = Number(document.documentElement.style.zoom) || 1
  // 视口读数必须在改动 zoom 前一次性取齐：读取会强制布局，改后再读口径已变
  const innerW = window.innerWidth
  const innerH = window.innerHeight
  const physicalWidth = Math.round(zoomAffectsInnerWidth ? innerW * current : innerW)
  let target = physicalWidth / VIEWPORT_DESIGN_WIDTH
  if (target > 1) target = 1
  if (target < VIEWPORT_ZOOM_MIN) target = VIEWPORT_ZOOM_MIN
  target = Math.round(target * 20) / 20
  if (Math.abs(target - current) >= 0.05) {
    document.documentElement.style.zoom = target >= 1 ? '' : String(target)
  }
  // 100vh 在根级 zoom 下按未缩放视口取值、渲染再被缩小，应用壳会矮一截；
  // 显式换算"本地单位"的应用高度供 .layout-container 使用
  const appliedZoom = Number(document.documentElement.style.zoom) || 1
  const physicalHeight = Math.round(zoomAffectsInnerWidth ? innerH * current : innerH)
  document.documentElement.style.setProperty('--app-height', `${Math.round(physicalHeight / appliedZoom)}px`)
}
applyViewportScale()
window.addEventListener('resize', applyViewportScale)
onBeforeUnmount(() => window.removeEventListener('resize', applyViewportScale))
const canShowSearch = computed(() => isModuleEnabled('knowledge') && canShowKnowledgeSearch(userStore.user, userStore.hasPermission))
const canShowKnowledgeBaseMenu = computed(() => isModuleEnabled('knowledge') && canShowKnowledgeBase(userStore.user, userStore.hasPermission))
const canShowSearchTerms = computed(() => isModuleEnabled('knowledge') && canShowSearchTermManage(userStore.user, userStore.hasPermission))
// 检索调试：调的是 AI 配置口径的 search-debug 接口，按 ai:config 权限显示
const canShowSearchDebug = computed(() => isModuleEnabled('knowledge') && userStore.hasPermission('ai:config'))
const canShowKnowledgeAdminGroup = computed(() => canShowKnowledgeBaseMenu.value || canShowSearchTerms.value)
// 核心功能分组：模块开关 + 权限双重条件
// 分组内菜单 path（定制层 hideMenus 把整组藏空时，分组标签/分隔线一并消失）
const CORE_MENU_PATHS = ['/editor', '/collab', '/generation', '/knowledge', '/search']
const REVIEW_MENU_PATHS = ['/proofread', '/compare', '/plagiarism']
const ADMIN_MENU_PATHS = ['/settings', '/log-management', '/ai-config', '/search-debug', '/openapi-manage', '/prompt-templates', '/search-terms', '/knowledge-base', '/classification-dict', '/format-templates']

const showCoreGroup = computed(() => !isCollapsed.value && CORE_MENU_PATHS.some(menuVisible) && ((isModuleEnabled('editor') && userStore.hasPermission('doc:edit')) || (isModuleEnabled('ai') && userStore.hasPermission('generation:use')) || (isModuleEnabled('collab') && userStore.hasPermission('collab:use')) || (isModuleEnabled('knowledge') && (userStore.hasPermission('knowledge:use') || canShowSearch.value))))
// 文档审查分组：校对/比对属编辑器，查重属知识库
const showReviewGroup = computed(() => !isCollapsed.value && REVIEW_MENU_PATHS.some(menuVisible) && ((isModuleEnabled('ai') && userStore.hasPermission('proofread:use')) || (isModuleEnabled('editor') && userStore.hasPermission('compare:use')) || (isModuleEnabled('knowledge') && userStore.hasPermission('plagiarism:use'))))
// 系统管理分组：core 管理项恒显，编辑器/知识库管理项按模块开关
const showAdminGroup = computed(() => ADMIN_MENU_PATHS.some(menuVisible) && (userStore.hasAnyPermission(['system:manage', 'user:manage', 'role:manage', 'log:view', 'ai:config']) || (isModuleEnabled('ai') && userStore.hasPermission('prompt:manage')) || (isModuleEnabled('editor') && userStore.hasPermission('format_template:manage')) || (isModuleEnabled('knowledge') && (userStore.hasPermission('classification:manage') || canShowKnowledgeAdminGroup.value))))

// ── 路由预热：全部页面路由都是懒加载 chunk，登录后首次点击菜单要现下代码
//（内网下秒级卡顿、点菜单无反馈）。菜单 li 上落 data-route，DOM 即菜单可见性
// 的唯一事实源（权限/模块开关过滤自动跟随）：hover 立即预热（悬停→点击的
// 意图窗口提前触发），进系统后空闲时按菜单顺序批量预热剩余项
function onMenuMouseOver(e: MouseEvent) {
  const path = (e.target as Element | null)?.closest?.('[data-route]')?.getAttribute('data-route')
  if (path) prefetchRoutes(router, [path])
}

onMounted(() => {
  // 稍等首屏数据请求起步后再排队，让出带宽；队列内部串行 + 空闲调度
  window.setTimeout(() => {
    const paths = Array.from(document.querySelectorAll<HTMLElement>('.sidebar-menu [data-route]'))
      .map(el => el.dataset.route || '')
      .filter(Boolean)
    queueIdlePrefetch(router, paths)
  }, 1000)
})

function selectTheme(id: string) {
  applyTheme(id)
}

const portalHeaderStyle = computed(() =>
  uiStore.isPortal
    ? {
        backgroundImage: `url(${uiStore.variant === 'xtjs' ? headerXtjsImg : header2Img})`,
        backgroundSize: 'cover',
        backgroundPosition: 'center 30%',
        backgroundRepeat: 'no-repeat',
      }
    : undefined,
)

const isKjb = computed(() => uiStore.variant !== 'xtjs')
const portalLogo = computed(() => (isKjb.value ? logoImg : logoXtjsImg))
const portalTitle = computed(() => (isKjb.value ? nameImg : titleXtjsImg))
const footerInfo = computed(() => (isKjb.value ? FOOTER_KJB : FOOTER_XTJS))

const activeMenu = computed(() => {
  const path = route.path
  if (path.startsWith('/editor')) return '/editor'
  if (path.startsWith('/knowledge-base')) return '/knowledge-base'
  if (path.startsWith('/collab')) return '/collab'
  return path
})

const titleMap: Record<string, string> = {
  '/editor': '文档写作',
  '/generation': 'AI 写作',
  '/knowledge': '问答助手',
  '/search': '文件库检索',
  '/knowledge-base': '知识库',
  '/proofread': '文档校对',
  '/compare': '文档比对',
  '/plagiarism': '查重检测',
  '/collab': '协同编辑',
  '/management': '首页',
  '/settings': '系统设置',
  '/log-management': '日志管理',
  '/openapi-manage': 'API 接口管理',
  '/classification-dict': '知识库字典管理',
  '/search-terms': '检索词管理',
  '/search-debug': '检索调试',
}

const currentPageTitle = computed(() => {
  const path = route.path
  if (path.startsWith('/editor')) return titleMap['/editor']
  if (path.startsWith('/knowledge-base')) {
    if (path.includes('/recycle-bin')) return '回收站'
    if (path.includes('/add')) return '新增文章'
    if (path.includes('/edit')) return '编辑文章'
    return '知识库'
  }
  if (path.startsWith('/collab')) return titleMap['/collab']
  return titleMap[path] || brand.productName
})

// 注销并跳转：按登录类型跳「返回主系统」目标（sso→主平台门户根、oauth/xhbt1→认证中心门户根、cos→新2登录页、local→本地登录页）
function logoutAndRedirect() {
  const loginType = userStore.logout()
  window.location.href = getExitTarget(loginType)
}

// User menu actions
async function handleUserCommand(command: string) {
  if (command === 'settings') {
    openSettings()
    return
  }
  if (command === 'logout') {
    try {
      const isSso = userStore.isSso
      await ElMessageBox.confirm(isSso ? '确定要返回主系统吗？' : '确定要退出登录吗？', isSso ? '返回主系统' : '退出确认', {
        confirmButtonText: isSso ? '返回' : '退出',
        cancelButtonText: '取消',
        type: 'warning',
      })
      logoutAndRedirect()
    } catch {
      // cancelled
    }
  } else if (command === 'changePassword') {
    showPasswordDialog.value = true
  } else if (command === 'toggleDiscoverable') {
    const enabled = userStore.user?.discoverable === false
    setDiscoverability(enabled)
      .then(() => {
        if (userStore.user) userStore.user.discoverable = enabled
        ElMessage.success(enabled ? '已允许出现在协作者搜索中' : '已隐藏：不再出现在协作者搜索中')
      })
      .catch(() => ElMessage.error('设置失败'))
  }
}

// Change password
const showPasswordDialog = ref(false)
const changingPassword = ref(false)
const pwdFormRef = ref()
const pwdForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})

const pwdRules = {
  old_password: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, message: '密码至少6个字符', trigger: 'blur' },
  ],
  confirm_password: [
    { required: true, message: '请确认新密码', trigger: 'blur' },
    {
      validator: (_rule: unknown, value: string, callback: (err?: Error) => void) => {
        if (value !== pwdForm.new_password) {
          callback(new Error('两次输入的密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur',
    },
  ],
}

async function handleChangePassword() {
  const valid = await pwdFormRef.value?.validate().catch(() => false)
  if (!valid) return

  changingPassword.value = true
  try {
    await changePassword(pwdForm.old_password, pwdForm.new_password)
    ElMessage.success('密码修改成功，请重新登录')
    showPasswordDialog.value = false
    logoutAndRedirect()
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '修改失败'))
  } finally {
    changingPassword.value = false
  }
}
</script>

<style scoped>
/* 体验版：置灰企业/管理菜单 + 角标 */
.sidebar-menu :deep(.el-menu-item.menu-locked),
.sidebar-menu :deep(.el-menu-item.menu-locked .el-icon) {
  opacity: 0.45;
}
.menu-beta-badge {
  display: inline-block;
  margin-left: 6px;
  padding: 0 6px;
  font-size: 10px;
  line-height: 16px;
  border-radius: 8px;
  background: linear-gradient(135deg, #f6ecd4, #ecdba8);
  border: 1px solid #e0cb90;
  color: #8a6d1f;
  letter-spacing: 0.5px;
  vertical-align: middle;
  white-space: nowrap;
}

.menu-lock-badge {
  float: right;
  font-size: 10px;
  line-height: 1;
  padding: 2px 5px;
  border-radius: 3px;
  border: 1px solid var(--el-color-primary-light-5, #a0cfff);
  color: var(--el-color-primary, #409eff);
}
/* 系统设置弹窗条目：左说明右开关 */
.settings-form {
  display: flex;
  flex-direction: column;
}
.settings-form__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 0;
}

@supports not (gap: 1px) {
  .settings-form__item > * + * {
    margin-left: 16px;
  }
}
.settings-form__item + .settings-form__item {
  border-top: 1px solid var(--color-border-light);
}
.settings-form__name {
  color: var(--color-text-primary);
  font-size: 14px;
}
.settings-form__desc {
  margin-top: 2px;
  color: var(--color-text-muted);
  font-size: 12px;
}

.layout-container {
  /* 100vh 与根级 zoom 的口径不一致（见 applyViewportScale），用 JS 换算的应用高度兜底 */
  height: var(--app-height, 100vh);
  overflow: hidden;
  display: grid;
  grid-template-columns: auto 1fr;
  grid-template-rows: var(--header-height) 1fr;
  grid-template-areas:
    'aside header'
    'aside main';
}

.layout-container.is-portal {
  grid-template-rows: 80px 1fr auto;
  grid-template-areas:
    'header header'
    'aside main'
    'footer footer';
}

/* ---- Sidebar ---- */
.layout-aside {
  grid-area: aside;
  min-width: 0;
  background: var(--sidebar-bg);
  display: flex;
  flex-direction: column;
  transition: width var(--transition-base);
  overflow: hidden;
  border-right: 1px solid var(--color-border);
  box-shadow: 1px 0 0 var(--color-border-light);
}

.logo-area {
  height: 56px;
  display: flex;
  align-items: center;
  padding: 0 16px;
  border-bottom: 1px solid var(--color-border);
  flex-shrink: 0;
}

.logo-area > * + * {
  margin-left: 10px;
}

.logo-icon {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-primary);
}

.logo-icon img {
  display: block;
  width: 28px;
  height: 28px;
}

.logo-text {
  color: var(--color-text-primary);
  font-family: '长城小标宋体A', '宋体', 'SimSun', serif;
  font-size: 25px;
  font-weight: normal;
  letter-spacing: 1px;
  white-space: nowrap;
}

/* 长产品名（如「信恒知枢·文档」7 字）按可用宽度收字号，避免溢出裁字；
   4 字以内的名字不受影响，仍用 25px */
.logo-text--long {
  font-size: 17px;
  letter-spacing: 0.5px;
}

/* ---- Menu ---- */
.sidebar-menu {
  flex: 1;
  border-right: none;
  overflow-y: auto;
  padding: 8px 0;
}

.sidebar-menu::-webkit-scrollbar {
  width: 0;
}

.menu-group-label {
  padding: 12px 20px 6px;
  font-size: 11px;
  font-weight: 500;
  color: var(--color-text-placeholder);
  text-transform: uppercase;
  letter-spacing: 1px;
  user-select: none;
}

.menu-divider {
  height: 1px;
  background: var(--color-divider);
  margin: 8px 16px;
}

/* Override Element Plus menu styles for our design */
.sidebar-menu :deep(.el-menu-item) {
  height: 44px;
  line-height: 44px;
  margin: 2px 8px;
  border-radius: var(--radius-md);
  color: var(--sidebar-text);
  font-size: var(--font-size-base);
  transition: all var(--transition-fast);
}

.sidebar-menu :deep(.el-menu-item .el-icon) {
  color: var(--sidebar-icon);
  font-size: 18px;
  transition: color var(--transition-fast);
}

.sidebar-menu :deep(.el-menu-item:hover) {
  background: var(--sidebar-hover-bg);
  color: var(--color-text-primary);
}

.sidebar-menu :deep(.el-menu-item:hover .el-icon) {
  color: var(--color-primary);
}

.sidebar-menu :deep(.el-menu-item.is-active) {
  background: var(--sidebar-active-bg);
  color: var(--sidebar-active-text);
  font-weight: 500;
  border-left: 3px solid var(--color-primary);
  padding-left: 13px;
}

.sidebar-menu :deep(.el-menu-item.is-active .el-icon) {
  color: var(--color-primary);
}

/* Home / brand menu item — system name, emphasized as the entry identifier.
   Default = soft brand tint; hover/active = solid brand so selection reads clearly. */
.sidebar-menu :deep(.el-menu-item.menu-home-brand) {
  background: var(--color-primary-light);
  color: var(--color-primary);
  font-weight: 600;
  font-size: 15px;
  letter-spacing: 1px;
  border-left: none;
  padding-left: 20px;
}

.sidebar-menu :deep(.el-menu-item.menu-home-brand .el-icon) {
  color: var(--color-primary);
}

.sidebar-menu :deep(.el-menu-item.menu-home-brand:hover),
.sidebar-menu :deep(.el-menu-item.menu-home-brand.is-active) {
  background: var(--color-primary);
  color: #ffffff;
}

.sidebar-menu :deep(.el-menu-item.menu-home-brand:hover .el-icon),
.sidebar-menu :deep(.el-menu-item.menu-home-brand.is-active .el-icon) {
  color: #ffffff;
}

.sidebar-menu :deep(.el-menu-item.menu-home-brand.is-active) {
  box-shadow: 0 2px 6px var(--brand-focus-ring);
}

/* Collapsed state adjustments
   注意：el-menu--collapse 与 sidebar-menu 同挂根 ul，必须用复合选择器并列，
   写成「.sidebar-menu :deep(.el-menu--collapse …)」后代形式永远匹配不上 */
.sidebar-menu.el-menu--collapse :deep(.el-menu-item) {
  margin: 2px 6px;
  padding-left: 0;
  padding-right: 0;
  justify-content: center;
  border-left: none;
}

.sidebar-menu.el-menu--collapse :deep(.el-menu-item.is-active) {
  border-left: none;
  border-bottom: 2px solid var(--color-primary);
  padding-left: 0;
}

/* 收起态内容被 EP 包进 tooltip 触发器（绝对定位撑满、自带 20px 左右 padding 且左对齐），
   图标因此偏移：去 padding 并居中 */
.sidebar-menu.el-menu--collapse :deep(.el-menu-item .el-menu-tooltip__trigger) {
  padding: 0;
  justify-content: center;
}

/* ---- 收起/展开动效同步 ----
   EP 折叠是「整树 out-in 重建」：离场 ul 无任何淡出（文字一帧消失），
   且 EP 默认 300ms 与侧栏 200ms 不同步产生拖影感。
   令牌压到 200ms 对齐侧栏；给离场 ul 补透明度过渡（1→0.2），
   与 EP 进场自带的 0.2→1 淡入衔接成交叉淡化，文字切换不再跳变。 */
.sidebar-menu {
  --el-transition-duration: 200ms;
}
.sidebar-menu.horizontal-collapse-transition {
  opacity: 0.2;
  transition:
    width var(--el-transition-duration) ease-in-out,
    padding-left var(--el-transition-duration) ease-in-out,
    padding-right var(--el-transition-duration) ease-in-out,
    opacity var(--el-transition-duration) ease-in-out;
}

/* ---- Sidebar Footer ---- */
.sidebar-footer {
  border-top: 1px solid var(--color-border);
  flex-shrink: 0;
}

/* 收起/展开按钮：整个底部区块就是按钮（全宽条带面），不做仅图标周边的小热区。
   常态铺一层极浅主色底让区块从灰侧栏里浮出来；hover 整条加深 + 箭头朝收起方向轻推；
   按下整条变实心主色，点击反馈明确。 */
.collapse-btn {
  height: 42px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--color-primary);
  background: var(--color-primary-lighter);
  transition: all var(--transition-fast);
}

.collapse-btn .el-icon {
  font-size: 15px;
  transition: transform var(--transition-fast);
}

.collapse-btn:hover {
  background: var(--color-primary-light);
  color: var(--color-primary-dark);
}

/* 箭头朝点击后的方向轻推一下，暗示行为 */
.collapse-btn:hover .el-icon {
  transform: translateX(-1px);
}
.collapse-btn.is-collapsed:hover .el-icon {
  transform: translateX(1px);
}

.collapse-btn:active {
  background: var(--color-primary);
  color: var(--color-text-on-primary);
}

.collapse-btn:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
}

/* ---- Header ---- */
.layout-header {
  grid-area: header;
  height: 100%;
  background: var(--header-bg);
  border-bottom: 1px solid var(--header-border);
  display: flex;
  align-items: center;
  padding: 0 24px;
  box-shadow: var(--shadow-sm);
  z-index: 1;
}

/* ---- Portal Header (正式环境门户风格) ---- */
.layout-header.is-portal {
  background-color: var(--header-portal-bg);
  border-bottom: none;
  box-shadow: 0 2px 8px rgba(70, 140, 218, 0.25);
}

.header-brand {
  display: flex;
  align-items: center;
}

.header-brand > * + * {
  margin-left: 15px;
}

.header-logo {
  height: 52px;
  width: auto;
}

.header-name {
  height: 30px;
  width: auto;
}

.header-brand--xtjs .header-name {
  height: 74px;
  margin-left: 0;
}

.header-portal-tag {
  margin-left: 20px;
  padding: 6px 14px;
  font-size: 16px;
  color: #ffffff;
  background: rgba(255, 255, 255, 0.18);
  border-radius: 22px;
}

.header-right--portal .user-dropdown {
  color: #ffffff;
}

.header-right--portal .user-dropdown:hover {
  background: rgba(255, 255, 255, 0.18);
  color: #ffffff;
}

.ui-toggle-btn {
  display: inline-flex;
  align-items: center;
  height: 28px;
  margin-right: 12px;
  padding: 0 10px;
  border: 1px solid var(--color-border);
  border-radius: 14px;
  background: var(--color-bg);
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: background var(--transition-fast);
}

.ui-toggle-btn > * + * {
  margin-left: 4px;
}

.ui-toggle-btn:hover {
  background: var(--color-primary-light);
  color: var(--color-primary);
}

.layout-header.is-portal .ui-toggle-btn {
  border-color: rgba(255, 255, 255, 0.5);
  background: rgba(255, 255, 255, 0.15);
  color: #ffffff;
}

.layout-header.is-portal .ui-toggle-btn:hover {
  background: rgba(255, 255, 255, 0.28);
  color: #ffffff;
}

.theme-toggle-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  margin-right: 12px;
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-text-secondary);
  cursor: pointer;
  transition:
    background var(--transition-fast),
    color var(--transition-fast);
}

.theme-toggle-btn:hover {
  background: var(--color-primary-light);
  color: var(--color-primary);
}

.theme-toggle-btn:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: -2px;
}

.layout-header.is-portal .theme-toggle-btn {
  border-color: rgba(255, 255, 255, 0.5);
  background: rgba(255, 255, 255, 0.15);
  color: #ffffff;
}

.layout-header.is-portal .theme-toggle-btn:hover {
  background: rgba(255, 255, 255, 0.28);
  color: #ffffff;
}

/* ---- Footer (portal) ---- */
.layout-footer {
  grid-area: footer;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 84px;
  padding: 12px 24px;
  background: var(--footer-bg);
  border-top: 1px solid var(--color-border);
  color: var(--footer-text);
  font-size: var(--font-size-sm);
  line-height: 1.9;
}

.footer-line {
  text-align: center;
}

.footer-line > * + * {
  margin-left: 24px;
}

.footer-browsers {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
}

.footer-browsers > * + * {
  margin-left: 20px;
}

.browser-item {
  display: inline-flex;
  align-items: center;
}

.browser-item img {
  margin-right: 5px;
  height: 14px;
  width: auto;
  vertical-align: middle;
}

.page-title {
  font-size: var(--font-size-lg);
  font-weight: 600;
  color: var(--color-text-primary);
  letter-spacing: 0.3px;
}

.header-right {
  margin-left: auto;
  display: flex;
  align-items: center;
}

.user-dropdown {
  display: flex;
  align-items: center;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: var(--radius-md);
  transition: background var(--transition-fast);
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
}

.user-dropdown > * + * {
  margin-left: 6px;
}

.user-dropdown:hover {
  background: var(--color-bg);
  color: var(--color-primary);
}

.user-name {
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ---- Main Content ---- */
.layout-main {
  grid-area: main;
  min-width: 0;
  padding: 0;
  overflow-y: auto;
  background: var(--color-bg);
}

/* Full-screen workbenches manage their own internal scroll regions. */
.layout-main.is-editor {
  overflow: hidden;
}
</style>
