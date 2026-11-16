// 主壳入口：App 根组件 + 全量路由。共享装配（品牌/主题/五缝/会话校验）见
// appShell.ts——主壳与 apps/* 薄壳走同一条管线，壳只差根组件与路由表。
import { mountShell } from './appShell'
import App from './App.vue'
import router from './router'

mountShell({ app: App, router })
