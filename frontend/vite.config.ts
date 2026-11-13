import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import legacy from '@vitejs/plugin-legacy'
import { fileURLToPath } from 'node:url'

// 各环境构建产物目录名（同机并存时区分；URL 仍统一走 VITE_BASE 前缀，nginx 用 alias 映射到不同物理目录）
const OUT_DIR_BY_MODE: Record<string, string> = {
  production: 'kht-prod',
  production2: 'kht-prod2',
  xhbt1: 'kht-xhbt1',
  community: 'dist',
  xhbt2: 'dist-xhbt2',
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // 业务模块编译期开关：把 VITE_MODULES 拆成布尔字面量注入 define，
  // 使未启用模块的 dynamic import 被 Rollup 死代码消除（对应 chunk 与重依赖不进产物）
  const modules = (env.VITE_MODULES || 'editor,ai,collab,knowledge,openapi,iam,sso,cos,docassist').split(',').map((s) => s.trim())
  // SSE 代理调优：忽略后端未启动时的连接错误 + 流式响应不缓冲（/api 与 /aiga/api 共用）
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
    base: env.VITE_BASE || '/',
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
          const baseRaw = env.VITE_BASE || '/'
          const base = baseRaw.endsWith('/') ? baseRaw : baseRaw + '/'
          const favByExt = (href: string) => ({ href, type: href.endsWith('.png') ? 'image/png' : href.endsWith('.ico') ? 'image/x-icon' : 'image/svg+xml' })
          const fav = env.VITE_APP_FAVICON?.trim()
            ? favByExt(env.VITE_APP_FAVICON.trim())
            : mode === 'production'
              ? favByExt('favicon-portal.ico')
              : mode === 'production2' || mode === 'development2'
                ? favByExt('favicon-xtjs.ico')
                : favByExt('favicon.svg')
          const title = (env.VITE_APP_TITLE || '').trim() || '信恒知枢'
          return html
            .replace(/<link\s+rel="icon"[^>]*>/, `<link rel="icon" type="${fav.type}" href="${base}${fav.href}" />`)
            .replace(/<title>[^<]*<\/title>/, `<title>${title}</title>`)
        },
      },
    ],
    build: {
      target: 'es2015',
      cssTarget: 'chrome61',
      outDir: OUT_DIR_BY_MODE[mode] || 'kht',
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
