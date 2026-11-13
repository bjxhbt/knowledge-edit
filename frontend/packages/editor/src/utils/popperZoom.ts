/**
 * 根级 zoom（<1920 视口整体缩放，见 Layout applyViewportScale）下的 Popper 修正。
 *
 * 现象：浮层挂在 body 内，与整页一同被缩放——Popper 用 getBoundingClientRect
 * （已含 zoom 的视觉坐标）算出 left/top，浏览器渲染时再乘 zoom，位置偏出
 * 「坐标 × (1 - zoom)」（1280 视口 zoom 0.8 下用户下拉菜单左偏约 250px）。
 *
 * 修正：fixed 策略 + beforeWrite 修饰器把 left/top（及 transform 位移）预除
 * zoom，渲染后精确落回预期视觉位置；zoom=1（≥1920 视口）时不做任何事。
 * 浮层内容仍随整页缩放，与界面比例一致。
 */
export const popperZoomOptions = {
  strategy: 'fixed',
  modifiers: [
    {
      name: 'zoomCompensate',
      enabled: true,
      phase: 'beforeWrite',
      fn: ({ state }: { state: any }) => {
        const z = Number(document.documentElement.style.zoom) || 1
        if (z === 1) return
        const s = state.styles?.popper
        if (!s) return
        for (const k of ['left', 'top'] as const) {
          const v = parseFloat(s[k])
          if (!Number.isNaN(v)) s[k] = `${v / z}px`
        }
        const m = /translate(?:3d)?\((-?[\d.]+)px,\s*(-?[\d.]+)px/.exec(String(s.transform || ''))
        if (m) s.transform = `translate(${parseFloat(m[1]) / z}px, ${parseFloat(m[2]) / z}px)`
      },
    },
  ],
}

/** 每次返回全新对象（EP 会在 options 上派生合并 modifiers，实例间不可共享引用） */
export function createPopperZoomOptions() {
  return { strategy: popperZoomOptions.strategy, modifiers: [...popperZoomOptions.modifiers] }
}
