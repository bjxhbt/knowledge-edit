// 路由切换顶部进度条：懒加载页面在慢链路下首跳可达数秒，此前界面毫无反馈
//（「点菜单没反应」的感知问题）。导航超过 150ms 未完成才显示——路由预热
//（routePrefetch）命中后的瞬时切换不会闪条；纯 DOM 实现，无第三方依赖。
let bar: HTMLDivElement | null = null
let showTimer: number | undefined
let doneTimer: number | undefined

// 高于 ElMessage / 弹层（2000+），任何页面切换都可见
const BAR_Z_INDEX = 4000
const SHOW_DELAY_MS = 150
// 缓爬段：6s 从 0 走到 80%，长加载时给出「在动」的观感而不触底
const TRICKLE_TRANSITION = 'width 6s cubic-bezier(0.1, 0.6, 0.3, 1)'

function ensureBar(): HTMLDivElement {
  if (bar) return bar
  bar = document.createElement('div')
  bar.setAttribute('aria-hidden', 'true')
  const s = bar.style
  s.position = 'fixed'
  s.top = '0'
  s.left = '0'
  s.height = '3px'
  s.width = '0'
  s.zIndex = String(BAR_Z_INDEX)
  s.background = 'linear-gradient(90deg, var(--color-primary, #2c73c3), var(--color-primary-dark, #174673))'
  s.boxShadow = '0 0 8px rgba(44, 115, 195, 0.55)'
  s.borderRadius = '0 2px 2px 0'
  s.opacity = '0'
  s.pointerEvents = 'none'
  s.transition = `${TRICKLE_TRANSITION}, opacity 0.2s ease`
  document.body.appendChild(bar)
  return bar
}

export function routeProgressStart() {
  const el = ensureBar()
  // 连续导航（守卫重定向等）重启进度条：取消上一次的收尾，回到隐藏态再进场
  window.clearTimeout(doneTimer)
  window.clearTimeout(showTimer)
  el.style.transition = 'none'
  el.style.width = '0'
  el.style.opacity = '0'
  void el.offsetWidth // 强制回流，让归零生效后再恢复过渡
  el.style.transition = `${TRICKLE_TRANSITION}, opacity 0.2s ease`
  showTimer = window.setTimeout(() => {
    el.style.opacity = '1'
    el.style.width = '80%'
  }, SHOW_DELAY_MS)
}

export function routeProgressDone() {
  if (!bar) return
  window.clearTimeout(showTimer)
  // 稍候再收尾：给新页面首帧渲染留时间，也让用户看清「到达」；期间若有
  // 新导航启动（start 清掉本定时器）则无缝续条
  window.clearTimeout(doneTimer)
  doneTimer = window.setTimeout(() => {
    const el = bar
    if (!el) return
    el.style.transition = 'width 0.2s ease, opacity 0.25s ease 0.15s'
    el.style.width = '100%'
    el.style.opacity = '0'
  }, 120)
}
