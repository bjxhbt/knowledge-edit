/**
 * 版本定制声明（定制层唯一落点）：按 edition 名登记壳级差异，
 * 主壳与 apps/* 薄壳共用同一份声明（src/appShell.ts 装配时统一加载本文件）。
 *
 * 可用钩子见 ./registry 的 ShellCustomization：
 * - layoutPreset：布局预设（新预设先在 layouts/presets.ts（或此处）registerLayoutPreset 登记）
 * - home：登录后首页路由（须为无权限门槛路由）
 * - hideMenus：隐藏侧边菜单项（路由 path，如 '/plagiarism'）
 * - menuBetaBadges：企业能力菜单显示「企业版 Beta」标
 *
 * 示例——某定制版换门户布局、独立首页并隐藏查重/检索调试：
 *
 *   registerCustomization('custom1', {
 *     layoutPreset: 'portal-xtjs',
 *     home: '/portal-home',
 *     hideMenus: ['/plagiarism', '/search-debug'],
 *   })
 *
 * 说明：用量配额 / 注册验证码等行为差异属后端组合轴（TRIAL_MODE 与
 * TRIAL_QUOTA_* 等，见 docker/dockerMIT/.env.xhbt2.example），不在此声明。
 */
import { registerCustomization } from './registry'

// 体验版：企业能力菜单挂「企业版 Beta」标——定制层第一个真实消费者，
// 显式声明后不再依赖品牌缺省推断（企业线品牌非 default 自然无标）
registerCustomization('xhbt2', { menuBetaBadges: true })
