// 路由组件预热：本应用全部页面路由都是懒加载 chunk，登录后首次点击菜单
// 才开始下载/解析该页代码，内网 HTTP 下表现为「点菜单长时间没反应」。
// 这里把下载成本提前移出点击路径：登录成功即预热落地页，进入系统后利用
// 浏览器空闲分批预热可见菜单（quicklink / instant.page 同类策略）。
import type { Router } from 'vue-router'

// 已预热路径：dynamic import 自带模块缓存（重复触发零代价），
// 记录用在入队/触发前去重，避免空闲队列堆积重复任务
const warmed = new Set<string>()

// 触发 path 命中路由链上全部懒加载组件的 import（父子两级：Layout 壳 + 页面
// 组件各一个 chunk，一次拉齐）。vue-router 路由记录的 components.default
// 原样保留动态 import 函数，直接调用即触发下载，与点击菜单后走的是同一缓存
function warmPath(router: Router, path: string) {
  for (const record of router.resolve(path).matched) {
    const loader: unknown = record.components?.default
    if (typeof loader === 'function') void (loader as () => Promise<unknown>)()
  }
}

// 立即预热（登录落地页 / 菜单 hover 意图预判）：fire-and-forget，
// 与 router.push 竞速不冲突——模块缓存保证同一 chunk 只下载一次
export function prefetchRoutes(router: Router, paths: string[]) {
  for (const path of paths) {
    if (warmed.has(path)) continue
    warmed.add(path)
    warmPath(router, path)
  }
}

// 空闲预热队列：逐条串行 + 每条之间让出主线程，不与当前页面的首屏渲染
// 和数据请求抢带宽（HTTP/1.1 下并发拉 chunk 会挤占同源连接数）
const idleQueue: string[] = []
let pumping = false

function schedule(router: Router) {
  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(() => pump(router), { timeout: 2000 })
  } else {
    // 旧内核无 requestIdleCallback：短延时近似空闲调度
    window.setTimeout(() => pump(router), 200)
  }
}

function pump(router: Router) {
  const path = idleQueue.shift()
  if (path === undefined) {
    pumping = false
    return
  }
  warmPath(router, path)
  schedule(router)
}

// 排入空闲预热队列：进系统、权限判定完成后由布局调用，
// 传入当前用户可见的菜单路径（顺序即菜单顺序，高优先级先预热）
export function queueIdlePrefetch(router: Router, paths: string[]) {
  for (const path of paths) {
    if (warmed.has(path)) continue
    warmed.add(path)
    idleQueue.push(path)
  }
  if (idleQueue.length > 0 && !pumping) {
    pumping = true
    schedule(router)
  }
}
