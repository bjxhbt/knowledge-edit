# apps/ —— 应用薄壳

一个薄壳 = 一份 `index.html + main.ts + router.ts + 根组件`，经共享装配管线
`src/appShell.ts`（品牌/主题/五缝/会话校验/定制层）挂载，只差根组件与路由表。
适用场景：某版本壳结构分叉（不同首页、不同壳面）——先看定制层
（`src/customizations/editions.ts`：布局预设/首页/菜单隐藏）是否够用，超出
定制层表达力（全新壳面/独立路由体系）才加薄壳，避免无谓分叉。

## 新增一个壳

1. 复制 `_template/` 为 `apps/<name>/`（下划线前缀目录不参与构建）；
2. 改造根组件与路由（需要登录态时参考 `src/router/index.ts` 的守卫按需拷贝）；
3. 构建：`npm run build:app -- <name> --mode <edition>`（产物 `<outDir>-app-<name>/`，
   edition 组合轴沿用 editions.config.ts 表）；
4. dev 预览：起 `npm run dev` 后访问 `http://localhost:3000/apps/<name>/index.html`。

默认构建（`vite build` 各 build:* 脚本）不含 apps/——现有部署产物零变化。
