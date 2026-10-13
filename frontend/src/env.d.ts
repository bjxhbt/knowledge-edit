/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_BASE?: string
  readonly VITE_TENANT_ID?: string
  readonly VITE_WEBSOCKET_URL?: string
  readonly VITE_COLLAB_AI_ENABLED?: string
  readonly VITE_COS_LOGIN_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<{}, {}, any>
  export default component
}

declare module '*.ttf' {
  const src: string
  export default src
}
