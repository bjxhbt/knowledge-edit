// 由 vite.config.ts 的 `define` 注入的编译期布尔字面量（全局声明，仅类型用，无运行时实现）。
// 放在 .d.ts 里避免 esbuild 的 define 替换与同文件 declare 声明冲突。
declare const __ENABLE_EDITOR__: boolean
declare const __ENABLE_AI__: boolean
declare const __ENABLE_COLLAB__: boolean
declare const __ENABLE_KNOWLEDGE__: boolean
declare const __ENABLE_OPENAPI__: boolean
declare const __ENABLE_IAM__: boolean
declare const __ENABLE_SSO__: boolean
declare const __ENABLE_COS__: boolean
declare const __ENABLE_DOCASSIST__: boolean
