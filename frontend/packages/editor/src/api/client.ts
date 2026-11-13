/**
 * 编辑器底座包 HTTP 客户端缝：包内 api 模块不自带 axios 实例（认证拦截/401 跳转/
 * 会话策略是应用域职责），应用启动时经 configureEditorHttp 注入自家 request 实例。
 */
import type { AxiosInstance } from 'axios'

let _http: AxiosInstance | null = null

export function configureEditorHttp(client: AxiosInstance): void {
  _http = client
}

export function editorHttp(): AxiosInstance {
  if (!_http) {
    throw new Error('编辑器包 HTTP 客户端未初始化：应用启动时须调用 configureEditorHttp(request)')
  }
  return _http
}

// aiChat 模块走 fetch 流式接口（SSE），fetch 包装函数同样经缝注入
let _fetch: ((url: string, init?: RequestInit) => Promise<Response>) | null = null

export function configureEditorFetch(fn: (url: string, init?: RequestInit) => Promise<Response>): void {
  _fetch = fn
}

export function editorFetch(url: string, init?: RequestInit): Promise<Response> {
  if (!_fetch) {
    throw new Error('编辑器包 fetch 未初始化：应用启动时须调用 configureEditorFetch(fetchWithAuth)')
  }
  return _fetch(url, init)
}
