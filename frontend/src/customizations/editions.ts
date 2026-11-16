/**
 * 版本定制声明（定制层唯一落点）：按 edition 名登记壳级差异，
 * 主壳与 apps/* 薄壳共用同一份声明（src/appShell.ts 装配时统一加载本文件）。
 *
 * 可用钩子见 ./registry 的 ShellCustomization：
 * - layoutPreset：布局预设（新预设先在 layouts/presets.ts（或此处）registerLayoutPreset 登记）
 * - home：登录后首页路由（须为无权限门槛路由）
 * - hideMenus：隐藏侧边菜单项（路由 path，如 '/plagiarism'）
 *
 * 示例——某定制版换门户布局、独立首页并隐藏查重/检索调试：
 *
 *   import { registerCustomization } from './registry'
 *   registerCustomization('xhbt3', {
 *     layoutPreset: 'portal-xtjs',
 *     home: '/portal-home',
 *     hideMenus: ['/plagiarism', '/search-debug'],
 *   })
 *
 * 当前全部版本走 editions 表缺省，无壳级定制——声明处留空。
 */
export {}
