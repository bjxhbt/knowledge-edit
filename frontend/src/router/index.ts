import { createRouter, createWebHistory } from 'vue-router'
import { popSsoReturnUrl, redirectToSsoAuth, stashSsoReturnUrl, ssoEnabled } from '../config/sso'
import { iamEnabled, redirectToOauthAuth } from '../config/iam'
import { cosEnabled, getCosLoginUrl } from '../config/cos'
import { useUserStore } from '../stores/user'
import { editorEnabled, aiEnabled, collabEnabled, knowledgeEnabled, openapiEnabled, iamAuthEnabled, ssoAuthEnabled, cosAuthEnabled, docassistEnabled } from '../config/modules'
import { editionHome } from '../customizations/registry'
import { loadWatermarkOnce } from '../composables/useWatermark'
import { routeProgressDone, routeProgressStart } from '../utils/routeProgress'

// ── 顶层独立路由（无 Layout 壳） ──────────────────────────────────
// core：登录 / 首登改密 —— 不随模块裁剪
const coreTopLevelRoutes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/login/LoginPage.vue'),
    meta: { requiresAuth: false },
  },
  {
    // 体验版注册页（TRIAL_MODE 演示部署开放；页面加载时向 /auth/register/status 确认，未开放自动回登录页）
    path: '/register',
    name: 'register',
    component: () => import('../views/login/RegisterPage.vue'),
    meta: { requiresAuth: false },
  },
  {
    // 首登强制改密页（本地账号 must_change_password=true 时路由守卫强制跳此）
    path: '/change-password',
    name: 'change-password',
    component: () => import('../views/auth/ChangePasswordPage.vue'),
    meta: { requiresAuth: true },
  },
]

// sso：新1 主平台 SSO 回调（sso 模块关闭时不注册，页面文件可随社区版剔除）
const ssoTopLevelRoutes = [
  {
    path: '/sso/callback',
    name: 'sso-callback',
    component: () => import('../views/login/SsoCallback.vue'),
    meta: { requiresAuth: false },
  },
]

// iam：xhbt1 认证中心 OAuth 回调页：authorize 302 回跳 ?code=xx，本页拿 code 换登录态
// （地址须与后端 OAUTH2_REDIRECT_URI 登记值一致：{origin}{VITE_BASE}oauth-success）。
// 兼任菜单入口：认证中心菜单登记 …/oauth-success?entry=menu，已登录直进首页、
// 未登录自动发起授权（entry 只在点菜单那一跳存在，回跳带 code/error，不构成循环）
const iamTopLevelRoutes = [
  {
    path: '/oauth-success',
    name: 'oauth-success',
    component: () => import('../views/login/OAuthSuccess.vue'),
    meta: { requiresAuth: false },
  },
]

// cos：新2（协同办公）伪单点入口：新2菜单带 token+source 访问此页
const cosTopLevelRoutes = [
  {
    path: '/cos/entry',
    name: 'cos-entry',
    component: () => import('../views/login/CosEntry.vue'),
    meta: { requiresAuth: false },
  },
]

// openapi：嵌入落地页与嵌入编辑/表格页（对接方经 edit_url/landing_url 打开，免登录）
const openapiTopLevelRoutes = [
  {
    // 嵌入协同免登录落地页：文档中台经 collab-session 拿到的 landing_url 打开此页，
    // 一次性 station-login 票据换登录态后跳目标（默认协同编辑器）。契约见
    // 《开放API嵌入协同-身份透传与专用租户方案 v3》
    path: '/embed-landing',
    name: 'embed-landing',
    component: () => import('../views/login/EmbedLanding.vue'),
    meta: { requiresAuth: false },
  },
  {
    // 开放 API 嵌入编辑页：对接方系统经 edit_url（?token=嵌入令牌）打开或 iframe
    // 嵌入，免登录；完整编辑 + 保存回传，无系统壳（协同 v1 未随嵌入开放）
    path: '/embed/editor/:id',
    name: 'embed-editor',
    component: () => import('../views/embed/EmbedEditorPage.vue'),
    meta: { requiresAuth: false },
  },
  {
    // 开放 API 嵌入表格页：xlsx intake 后的 edit_url 落点，单人编辑（Univer 快照保存），
    // 免登录 + 保存回传，无系统壳
    path: '/embed/sheet/:id',
    name: 'embed-sheet',
    component: () => import('../views/embed/EmbedSheetPage.vue'),
    meta: { requiresAuth: false },
  },
  {
    // /embed 下未匹配路径（链接残缺/被截断）：给外部访客明确的错误页，
    // 绝不白屏、绝不因守卫被甩到登录页
    path: '/embed/:pathMatch(.*)*',
    name: 'embed-not-found',
    component: () => import('../views/embed/EmbedErrorPage.vue'),
    meta: { requiresAuth: false },
  },
]

// docassist：文档中台落地页（进系统模式）：中台「编辑」按钮带 fileToken 等参数跳入，
// 登录后由后端取件建稿/续编/对账，随后转入站内编辑器。契约见《跳转公文助手方案 v3.1》
const docassistTopLevelRoutes = [
  {
    path: '/docassist/edit',
    name: 'docassist-edit',
    component: () => import('../views/docassist/DocAssistEntryPage.vue'),
    meta: { requiresAuth: true },
  },
]

// knowledge：独立文章详情页（不含 Layout 壳，检索结果打开时使用）
const knowledgeTopLevelRoutes = [
  {
    path: '/article/:id',
    name: 'article-detail',
    component: () => import('../views/knowledge-base/StandaloneArticlePage.vue'),
    meta: { requiresAuth: true },
  },
]

// ── Layout 内子路由，按模块分组 ──────────────────────────────────

// core：系统设置 / 首页 / 日志 / AI 配置（AI 配置页按模块显示分区）
const coreChildRoutes = [
  {
    // 系统设置聚合页：准入为"任一管理权限"（概览 + 用户管理 + 角色管理）
    path: 'settings',
    name: 'settings',
    component: () => import('../views/settings/SettingsPage.vue'),
    meta: { requiresPermission: ['system:manage', 'user:manage', 'role:manage'] },
  },
  {
    path: 'management',
    name: 'management',
    component: () => import('../views/management/ManagementPage.vue'),
  },
  {
    path: 'log-management',
    name: 'log-management',
    component: () => import('../views/management/LogManagementPage.vue'),
    meta: { requiresPermission: 'log:view' },
  },
  {
    path: 'ai-config',
    name: 'ai-config',
    component: () => import('../views/management/AIConfigPage.vue'),
    meta: { requiresPermission: 'ai:config' },
  },
]

// openapi：开放接口管理（调用方登记/联调台）
const openapiChildRoutes = [
  {
    // API 接口管理：调用方登记（密钥分发/回调配置）+ 联调台（模拟调用/日志），同页分页签。
    // 路由不可用 /api 前缀：dev 与生产 nginx 均把 /api 代理到后端
    path: 'openapi-manage',
    name: 'openapi-manage',
    component: () => import('../views/openapi/ApiManagementPage.vue'),
    meta: { requiresPermission: 'openapi:manage' },
  },
  {
    // 旧路径兼容：原联调台地址跳转新页
    path: 'openapi-console',
    redirect: { name: 'openapi-manage' },
  },
]

// editor：文档写作 + 文档/版本/批注/修订/审阅 + 比对 + 排版模板
const editorChildRoutes = [
  {
    path: 'editor',
    name: 'editor',
    component: () => import('../views/editor/EditorPage.vue'),
    meta: { requiresPermission: 'doc:edit' },
  },
  {
    path: 'editor/:id',
    name: 'editor-detail',
    component: () => import('../views/editor/EditorPage.vue'),
    meta: { requiresPermission: 'doc:edit' },
  },
  {
    // 独立表格编辑页（doc_type=excel，单人 Univer，站内持久化）
    path: 'sheet/:id',
    name: 'sheet-detail',
    component: () => import('../views/editor/SheetPage.vue'),
    meta: { requiresPermission: 'doc:edit' },
  },
  {
    path: 'compare',
    name: 'compare',
    component: () => import('../views/compare/ComparePage.vue'),
    meta: { requiresPermission: 'compare:use' },
  },
  {
    path: 'format-templates',
    name: 'format-templates',
    component: () => import('../views/management/FormatTemplatePage.vue'),
    meta: { requiresPermission: 'format_template:manage' },
  },
]

// ai：AI 驱动的编辑增强（AI 写作 / 文档校对 / 提示词）
const aiChildRoutes = [
  {
    path: 'generation',
    name: 'generation',
    component: () => import('../views/generation/GenerationPage.vue'),
    meta: { requiresPermission: 'generation:use' },
  },
  {
    path: 'proofread',
    name: 'proofread',
    component: () => import('../views/proofread/ProofreadPage.vue'),
    meta: { requiresPermission: 'proofread:use' },
  },
  {
    path: 'prompt-templates',
    name: 'prompt-templates',
    component: () => import('../views/management/PromptTemplatePage.vue'),
    meta: { requiresPermission: 'prompt:manage' },
  },
]

// collab：实时多人同编 + 协同办公平台对接
const collabChildRoutes = [
  {
    path: 'collab',
    name: 'collab',
    component: () => import('../views/collab/CollabPage.vue'),
    meta: { requiresPermission: 'collab:use' },
  },
  {
    path: 'collab/:id',
    name: 'collab-detail',
    component: () => import('../views/collab/CollabPage.vue'),
    meta: { requiresPermission: 'collab:use' },
  },
]

// knowledge：知识库管理 + 问答助手 + 文件库检索 + 字典/检索词 + 查重
// 注意：静态路径（add/recycle-bin/edit）须排在动态路径（:id）之前
const knowledgeChildRoutes = [
  {
    path: 'knowledge',
    name: 'knowledge',
    component: () => import('../views/knowledge/KnowledgePage.vue'),
    meta: { requiresPermission: 'knowledge:use' },
  },
  {
    path: 'search',
    name: 'search',
    component: () => import('../views/search/SearchPage.vue'),
    meta: { requiresPermission: 'search:use' },
  },
  {
    path: 'knowledge-base',
    name: 'knowledge-base',
    component: () => import('../views/knowledge-base/KnowledgeBasePage.vue'),
    meta: { requiresPermission: 'kb:manage' },
  },
  {
    path: 'knowledge-base/add',
    name: 'knowledge-base-add',
    component: () => import('../views/knowledge-base/ArticleFormPage.vue'),
    meta: { requiresPermission: 'kb:manage' },
  },
  {
    path: 'knowledge-base/recycle-bin',
    name: 'knowledge-base-recycle',
    component: () => import('../views/knowledge-base/RecycleBinPage.vue'),
    meta: { requiresPermission: 'kb:manage' },
  },
  {
    path: 'knowledge-base/:id/edit',
    name: 'knowledge-base-edit',
    component: () => import('../views/knowledge-base/ArticleFormPage.vue'),
    meta: { requiresPermission: 'kb:manage' },
  },
  {
    path: 'knowledge-base/:id',
    name: 'knowledge-base-detail',
    component: () => import('../views/knowledge-base/ArticleDetailPage.vue'),
    meta: { requiresPermission: 'kb:manage' },
  },
  {
    path: 'plagiarism',
    name: 'plagiarism',
    component: () => import('../views/plagiarism/PlagiarismPage.vue'),
    meta: { requiresPermission: 'plagiarism:use' },
  },
  {
    path: 'search-terms',
    name: 'search-terms',
    component: () => import('../views/management/SearchTermManagePage.vue'),
    meta: { requiresPermission: 'search_term:manage' },
  },
  {
    path: 'search-debug',
    name: 'search-debug',
    component: () => import('../views/management/SearchDebugPage.vue'),
    meta: { requiresPermission: 'ai:config' },
  },
  {
    path: 'classification-dict',
    name: 'classification-dict',
    component: () => import('../views/management/ClassificationManagePage.vue'),
    meta: { requiresPermission: 'classification:manage' },
  },
]

// 按模块开关组装 Layout 子路由
const layoutChildren = [...coreChildRoutes, ...(editorEnabled ? editorChildRoutes : []), ...(aiEnabled ? aiChildRoutes : []), ...(collabEnabled ? collabChildRoutes : []), ...(knowledgeEnabled ? knowledgeChildRoutes : []), ...(openapiEnabled ? openapiChildRoutes : [])]

const router = createRouter({
  history: createWebHistory(import.meta.env.VITE_BASE || '/'),
  routes: [
    ...coreTopLevelRoutes,
    ...(ssoAuthEnabled ? ssoTopLevelRoutes : []),
    ...(iamAuthEnabled ? iamTopLevelRoutes : []),
    ...(cosAuthEnabled ? cosTopLevelRoutes : []),
    ...(openapiEnabled ? openapiTopLevelRoutes : []),
    ...(docassistEnabled ? docassistTopLevelRoutes : []),
    ...(knowledgeEnabled ? knowledgeTopLevelRoutes : []),
    {
      path: '/',
      component: () => import('../layouts/Layout.vue'),
      // 首页可被定制层覆盖（customizations/editions.ts 的 home）；函数式重定向在
      // 导航期求值，登记先后不影响结果。权限不足回跳仍固定 /management（见守卫）
      redirect: () => editionHome(),
      meta: { requiresAuth: true },
      children: layoutChildren,
    },
    // 全局兜底：未知路径不再白屏，回首页（未登录者由守卫按既有规则引导）
    { path: '/:pathMatch(.*)*', redirect: () => editionHome() },
  ],
})

// 全局导航守卫
router.beforeEach(async (to, _from, next) => {
  // 路由进度条：懒加载 chunk 下载期间给「正在加载」反馈（超 150ms 才显示，
  // 预热命中的瞬时切换不闪条）；守卫重定向会再次触发 start，无缝续条
  routeProgressStart()

  const userStore = useUserStore()
  // 启动期会话校验（main.ts 的 fetchUser）未完成前不放行：登录态与权限的判定
  // 不能基于 localStorage 旧快照。校验失败时 fetchUser 自身会跳登录页，这里
  // 只是等待其定论，避免放行后登录态被清空、渲染出空壳页
  await userStore.waitBootstrapAuth()

  // /login：本地登录页（管理员/配置管理用；新2环境此页另有"协同办公由此进入"入口）。
  // 已登录直进首页；未登录始终展示本地登录页，不外跳。
  if (to.path === '/login') {
    if (userStore.isLoggedIn) {
      next('/management')
      return
    }
    next()
    return
  }

  // 需要登录但登录态不完整（无 token，或有 token 而用户信息缺失——后者说明会话
  // 未通过启动校验，如残缺/损坏的 localStorage）：
  // - 新1（ssoEnabled）：直接跳单点授权
  // - xhbt1（iamEnabled）：直接跳认证中心授权（文档中台带参落地页依赖自动续登；
  //   登录页手动入口保留，作为授权失败后的兜底）
  // - 协同办公（cosEnabled）：直接跳协同办公登录页
  // - 本地 / 测试：回本地登录页
  if (to.meta.requiresAuth !== false && !userStore.isLoggedIn) {
    if (ssoEnabled) {
      // 登录后原样回到目标页（含全部查询参数——文档中台落地页的
      // externalId/fileToken 等跳转参数不能在登录环节丢失）
      stashSsoReturnUrl(`${window.location.origin}${(import.meta.env.VITE_BASE || '/').replace(/\/$/, '')}${to.fullPath}`)
      redirectToSsoAuth()
      next(false) // 中止 SPA 导航，交给 redirectToSsoAuth 把页面跳到单点授权
      return
    }
    if (iamEnabled) {
      // 同新1：先暂存回跳地址再跳授权（自动路径不经过登录页，没人替它暂存），
      // OAuthSuccess 换到登录态后 popSsoReturnUrl() 原样回跳目标页
      stashSsoReturnUrl(`${window.location.origin}${(import.meta.env.VITE_BASE || '/').replace(/\/$/, '')}${to.fullPath}`)
      redirectToOauthAuth()
      next(false) // 中止 SPA 导航，交给 redirectToOauthAuth 把页面跳到认证中心
      return
    }
    if (cosEnabled) {
      window.location.href = getCosLoginUrl() // 直接跳协同办公登录页
      next(false)
      return
    }
    // 登录参数保留：带全参数的完整目标地址编入 redirect，登录成功后原样跳回
    // （契约《跳转公文助手方案 v3.1》§4.4；redirect 仅允许站内相对路径，防开放重定向）
    next({ path: '/login', query: { redirect: to.fullPath } })
    return
  }

  // 首登强制改密：本地账号 must_change_password=true 时强制跳改密页（SSO/COS 恒 false，不受影响）
  if (to.path !== '/change-password') {
    if (userStore.user?.must_change_password) {
      next('/change-password')
      return
    }
  }

  // 权限点校验：遍历 matched 路由（父路由 meta 子路由继承），用户持任一所需权限即可
  //（hasAnyPermission 内部超管直通；启动期 fetchUser 已刷新 permissions）
  const required = to.matched.reduce<string[]>((acc, r) => {
    const rp = r.meta.requiresPermission
    if (!rp) return acc
    return acc.concat(Array.isArray(rp) ? rp : [rp])
  }, [])
  if (required.length && !userStore.hasAnyPermission(required)) {
    next('/management')
    return
  }

  next()
})

// 导航收尾（含加载出错）：进度条走到头并淡出；守卫 next(其它路径) 造成的
// 中断会立刻跟着新一轮 beforeEach 的 start，此处收尾被其取消，不会闪断。
// 水印惰性补拉：登录页启动时匿名跳过了拉取，SPA 登录成功后的首次导航在此
// 补上（幂等，已加载/嵌入路径内部直接返回）
router.afterEach(() => {
  routeProgressDone()
  loadWatermarkOnce()
})
router.onError(() => routeProgressDone())

export default router
