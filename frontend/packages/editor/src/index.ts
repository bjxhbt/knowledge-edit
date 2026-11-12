// @zhishu/editor —— 知枢编辑器底座包（Phase 0 首包：纯零依赖件 + 排版类型契约）
//
// 源码包约定：无构建步骤，app 侧 vite resolve.alias 与 tsconfig paths 直指本 src；
// 边界约束：包内禁止 import 应用层 src/（eslint 边界规则把守），对外依赖以
// peerDependencies 声明。编辑器主体（GovTiptapEditor/extensions/字体子系统等）
// 按 F1 计划后续迁入，届时经 configureEditor({ api, ... }) 注入运行时依赖。
export * from './formatTypes'
export * from './cjkNumber'
export * from './pageMargins'
export * from './headingNumbering'
export { default as FindReplacePanel } from './FindReplacePanel.vue'
