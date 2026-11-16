/**
 * 应用壳共享装配管线：主壳（src/main.ts）与 apps/* 薄壳共用的同一条
 * createApp 流水线——品牌 / 主题 / Pinia / 路由 / ElementPlus / 启动期会话校验，
 * 以及全局副作用（编辑器五缝装配、字体与样式、Popper zoom 修正）。
 * 壳只提供 App 根组件与路由表；装配顺序与全局补丁在此单点维护，
 * editorBootstrap 必须最先执行（缝配置先于任何消费方）。
 */
import './editorBootstrap'
import { createApp, type Component } from 'vue'
import type { Router } from 'vue-router'
import { createPinia } from 'pinia'
import ElementPlus, { ElTooltip, ElPopover, ElSelect, ElDropdown, ElDatePicker, ElTimePicker, ElMention } from 'element-plus'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
import 'element-plus/dist/index.css'
import '@zhishu/editor/styles/fonts.css'
import './styles/theme.css'
import './styles/diff.css'
import '@zhishu/editor/styles/govDocContent.css'
import '@zhishu/editor/styles/print.css'
// 版本定制声明（定制层）：任何壳统一加载同一份（钩子见 customizations/registry）
import './customizations/editions'
import { initializeBranding } from './config/branding'
import { initTheme } from './config/themes'
import { isEmbedPath } from './config/embed'
import { useUserStore } from './stores/user'
import { createPopperZoomOptions } from '@zhishu/editor/utils/popperZoom'

// 浮层定位全局修正：根级 zoom（<1920 视口，见 Layout applyViewportScale）下 Popper 用
// 含 zoom 的视觉坐标算 fixed 定位、渲染再乘一次 zoom，浮层偏出「坐标 × (1 - zoom)」。
// 对全部 popper 系组件覆写 popperOptions 默认值注入 zoom 预补偿——默认值只在缺省时生效，
// 显式传了 popper-options 的组件不受影响。ElCascader/ElAutocomplete 无此 prop，
// 其内部浮层走 ElTooltip 承载时由 tooltip 覆写兜底。
;(Object.values({ ElTooltip, ElPopover, ElSelect, ElDropdown, ElDatePicker, ElTimePicker, ElMention }) as unknown as Array<{ props: Record<string, unknown> }>).forEach(component => {
  component.props.popperOptions = {
    type: Object,
    default: () => createPopperZoomOptions(),
  }
})

export interface ShellOptions {
  /** 壳的根组件（主壳=App.vue，薄壳=apps/<name> 下自有根组件） */
  app: Component
  /** 壳的路由实例（薄壳自带最小路由表，勿复用主壳 router 单例） */
  router: Router
}

export async function mountShell(options: ShellOptions): Promise<void> {
  await initializeBranding()
  initTheme()
  const app = createApp(options.app)
  const pinia = createPinia()
  app.use(pinia)
  app.use(options.router)
  app.use(ElementPlus, { locale: zhCn })
  // 启动即用 /me 校验旧登录态：RBAC permissions 实时性 + 兼容旧 localStorage（无 permissions
  // 字段）。只要还有 token 就校验——用户对象缺失/损坏的残缺态也能借机修复（校验成功）或
  // 清除并跳登录页（校验失败，见 fetchUser）。嵌入页例外：外部访客无账号体系，同源残留
  // 的过期登录态在此刷新会 401 并被拦截器跳去登录页。
  // 无论成败都要 finishBootstrapAuth：路由守卫等这个信号，不放开它应用会永远卡在首个导航
  const userStore = useUserStore(pinia)
  try {
    if (userStore.token && !isEmbedPath()) {
      await userStore.fetchUser()
    }
  } finally {
    userStore.finishBootstrapAuth()
  }
  app.mount('#app')
}
