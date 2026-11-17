import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import legacy from '@vitejs/plugin-legacy'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { resolveEdition } from './editions.config'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // 业务模块编译期开关：把 VITE_MODULES 拆成布尔字面量注入 define，
  // 使未启用模块的 dynamic import 被 Rollup 死代码消除（对应 chunk 与重依赖不进产物）
  const edition = resolveEdition(mode, env)
  const modules = edition.modules.split(',').map((s) => s.trim())
  // 应用薄壳（apps/<name>，见 apps/README.md）：VITE_APP 指定时只构建该壳入口，
  // 产物目录加 -app-<name> 后缀；未指定时与既往完全一致（默认入口 + 表值产物目录），
  // 现有构建矩阵与部署三线零感知。跨平台注入经 scripts/build-app.mjs（npm script
  // 无法在 Windows cmd 下带内联环境变量）
  const appName = process.env.VITE_APP?.trim() || ''
  const appEntry = appName ? fileURLToPath(new URL(`./apps/${appName}/index.html`, import.meta.url)) : ''
  if (appName && !existsSync(appEntry)) {
    throw new Error(`apps/${appName}/index.html 不存在——按 apps/README.md 建壳后再构建`)
  }
  // SSE 代理调优：忽略后端未启动时的连接错误 + 流式响应不缓冲
  const tuneSseProxy = (proxy: any) => {
    proxy.on('error', (err: any) => {
      if (err.code === 'ECONNREFUSED') return
      console.warn('[proxy]', err.message)
    })
    proxy.on('proxyRes', (proxyRes: any) => {
      if (proxyRes.headers['content-type']?.includes('text/event-stream')) {
        proxyRes.headers['cache-control'] = 'no-cache'
        proxyRes.headers['x-accel-buffering'] = 'no'
      }
    })
  }
  // xhbt1 模式（VITE_BASE=/kht/）：剥掉 /kht 前缀转发，模拟部署 nginx 的上下文路径行为
  const stripKht = (p: string) => p.replace(/^\/kht/, '')
  return {
    base: edition.base,
    // workspace 底座包：别名直指包源码（源码包无构建步骤，规避 node_modules
    // symlink 与 optimizeDeps 的歧义）；tsconfig paths 同步此映射
    resolve: {
      alias: {
        '@zhishu/editor': fileURLToPath(new URL('./packages/editor/src', import.meta.url)),
        '@zhishu/sheet': fileURLToPath(new URL('./packages/sheet/src', import.meta.url)),
      },
    },
    define: {
      __ENABLE_EDITOR__: JSON.stringify(modules.includes('editor')),
      __ENABLE_AI__: JSON.stringify(modules.includes('ai')),
      __ENABLE_COLLAB__: JSON.stringify(modules.includes('collab')),
      __ENABLE_KNOWLEDGE__: JSON.stringify(modules.includes('knowledge')),
      __ENABLE_OPENAPI__: JSON.stringify(modules.includes('openapi')),
      __ENABLE_IAM__: JSON.stringify(modules.includes('iam')),
      __ENABLE_SSO__: JSON.stringify(modules.includes('sso')),
      __ENABLE_COS__: JSON.stringify(modules.includes('cos')),
      __ENABLE_DOCASSIST__: JSON.stringify(modules.includes('docassist')),
      __EDITION__: JSON.stringify({
        name: edition.name,
        brand: edition.brand,
        layout: edition.layout,
        variant: edition.variant,
        favicon: edition.favicon,
        title: edition.title,
        sso: edition.sso,
        ssoEntry: edition.ssoEntry,
        iam: edition.iam,
        cos: edition.cos,
        adminOnlyTheme: edition.adminOnlyTheme,
      }),
    },
    plugins: [
      vue(),
      legacy({
        targets: ['chrome >= 51', 'ie >= 11'],
        additionalLegacyPolyfills: ['regenerator-runtime/runtime'],
      }),
      // 按构建模式把 index.html 的 favicon 与静态 <title> 打包期固化：
      // favicon 切对应变体且 href 跟随 VITE_BASE（非根路径部署下可达），
      // 可用 VITE_APP_FAVICON 指定文件名（按扩展名推断 type，供变体部署覆盖）；
      // title 取 VITE_APP_TITLE（缺省信恒知枢），避免首屏闪现旧名或字面占位符
      {
        name: 'brand-by-mode',
        transformIndexHtml(html) {
          // base 取 editions 表值（F3 后 VITE_BASE env 已退役为覆盖逃生门，构建环境
          // 通常不设——此前误读 env 致 favicon 丢前缀，非根路径部署下图标 404）
          const baseRaw = edition.base
          const base = baseRaw.endsWith('/') ? baseRaw : baseRaw + '/'
          const favByExt = (href: string) => ({ href, type: href.endsWith('.png') ? 'image/png' : href.endsWith('.ico') ? 'image/x-icon' : 'image/svg+xml' })
          const fav = favByExt(edition.favicon)
          const title = edition.title
          return html
            .replace(/<link\s+rel="icon"[^>]*>/, `<link rel="icon" type="${fav.type}" href="${base}${fav.href}" />`)
            .replace(/<title>[^<]*<\/title>/, `<title>${title}</title>`)
        },
      },
    ],
    build: {
      target: 'es2015',
      cssTarget: 'chrome61',
      outDir: appName ? `${edition.outDir}-app-${appName}` : edition.outDir,
      // 薄壳入口：仅 VITE_APP 构建时生效；默认构建不设 input（vite 缺省=index.html）
      ...(appEntry ? { rollupOptions: { input: { [appName]: appEntry } } } : {}),
    },
    server: {
      host: true, // 监听 0.0.0.0，允许同网段通过局域网 IP 访问
      port: 3000,
      strictPort: true, // 端口被占直接报错，避免静默跳到其他端口导致连不上
      open: true,
      cors: true,
      // xhbt1 模式代理规则（前缀剥离见上方 stripKht）
      proxy: {
        '/kht/api': {
          target: 'http://localhost:48078',
          changeOrigin: true,
          rewrite: stripKht,
          configure: tuneSseProxy,
        },
        '/kht/uploads': {
          target: 'http://localhost:48078',
          changeOrigin: true,
          rewrite: stripKht,
        },
        '/kht/ws': {
          target: 'ws://localhost:48034',
          ws: true,
          rewrite: stripKht,
        },
        '/kht/kht-files': {
          target: 'http://localhost:48078',
          changeOrigin: true,
          rewrite: stripKht,
        },
        '/api': {
          target: 'http://localhost:48078',
          changeOrigin: true,
          // SSE streams must not be buffered by the proxy
          configure: tuneSseProxy,
        },
        '/uploads': {
          target: 'http://localhost:48078',
          changeOrigin: true,
        },
        // 协同编辑 WebSocket 代理（y-websocket）
        '/ws': {
          target: 'ws://localhost:48034',
          ws: true,
        },
        // 知识库附件静态文件（kht-files 挂载）
        '/kht-files': {
          target: 'http://localhost:48078',
          changeOrigin: true,
        },
      },
    },
  }
})
