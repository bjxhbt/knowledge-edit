// 显式引用：tsconfig 的 include 里 "*.ts" 与 "*.d.ts" 通配同列时，子目录 d.ts
// 不会被收进程序（TS glob 匹配怪癖），三斜线引用不依赖 include 行为；
// 不能改成 import 形式（会失去「仅纳入编译程序」的语义），对 lint 规则单独豁免
// eslint-disable-next-line @typescript-eslint/triple-slash-reference
/// <reference path="./modules.d.ts" />

// 业务模块开关：编译期由 vite.config.ts 的 `define` 注入布尔字面量。
//
// 关键点：必须是编译期常量，而非运行时 Set 判断 —— 只有 `if (false)` 这样的
// 死分支才能让 Rollup 消除未启用模块的 dynamic import()，从而使其 chunk 与
// 重依赖（yjs / y-websocket / y-prosemirror 等）不进产物。
//
// 模块边界（与后端 ENABLED_MODULES 保持一致）：
// - editor：文档写作 + 文档/版本/批注/修订/审阅 + 比对 + 排版模板
// - ai：AI 驱动的编辑增强（AI 写作 / AI 改写 / 文档校对 / 提示词）
// - collab：实时多人同编（yjs + y-websocket）+ 协同办公平台对接
// - knowledge：知识库管理 + 问答助手 + 文件库检索 + 字典/检索词 + 查重
// - openapi：开放 API 嵌入（embed 页面 + 接口管理）
// - iam：xhbt1 认证中心 OAuth 登录对接
// - sso：新1 主平台 SSO 登录对接
// - cos：新2 协同办公伪单点对接
// - docassist：文档中台对接（取件建稿/定稿回传）
// - core（编辑内核/AI 底座/认证/RBAC 等共享能力）恒启用，不在此开关内。
//
// 打包裁剪：npm run build:no-kb 等脚本通过 .env.[mode] 注入 VITE_MODULES，
// vite.config.ts 据此生成对应布尔值。

export type ModuleId = 'editor' | 'ai' | 'collab' | 'knowledge' | 'openapi' | 'iam' | 'sso' | 'cos' | 'docassist'

// 编译期布尔常量：router 直接以三元展开使用，保证 dynamic import 可被消除
// （__ENABLE_*__ 由 vite.config.ts 的 define 注入，类型声明见 modules.d.ts）
export const editorEnabled = __ENABLE_EDITOR__
export const aiEnabled = __ENABLE_AI__
export const collabEnabled = __ENABLE_COLLAB__
export const knowledgeEnabled = __ENABLE_KNOWLEDGE__
export const openapiEnabled = __ENABLE_OPENAPI__
export const iamAuthEnabled = __ENABLE_IAM__
export const ssoAuthEnabled = __ENABLE_SSO__
export const cosAuthEnabled = __ENABLE_COS__
export const docassistEnabled = __ENABLE_DOCASSIST__

// 运行时便捷判断（供 Layout 菜单 / AIConfigPage 分区等 v-if 使用）
export function isModuleEnabled(m: ModuleId): boolean {
  if (m === 'editor') return editorEnabled
  if (m === 'ai') return aiEnabled
  if (m === 'collab') return collabEnabled
  if (m === 'openapi') return openapiEnabled
  if (m === 'iam') return iamAuthEnabled
  if (m === 'sso') return ssoAuthEnabled
  if (m === 'cos') return cosAuthEnabled
  if (m === 'docassist') return docassistEnabled
  return knowledgeEnabled
}
