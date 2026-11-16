// 应用壳模板：复制本目录为 apps/<name>（下划线前缀目录不构建），按需改造后
// 经 `npm run build:app -- <name> --mode <edition>` 构建；dev 下直接访问
// http://localhost:3000/apps/<name>/index.html
import { mountShell } from '../../src/appShell'
import ShellApp from './ShellApp.vue'
import router from './router'

mountShell({ app: ShellApp, router })
