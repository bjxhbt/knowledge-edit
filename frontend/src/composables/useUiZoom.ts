import { onBeforeUnmount, onMounted, ref } from 'vue'

/**
 * 小屏视口整体缩放（Layout 在 <html> 上设置 zoom）的坐标换算。
 *
 * fixed 定位的 left/top 会被根级 zoom 再乘一次渲染，而 getBoundingClientRect /
 * 鼠标 clientX 给的是视觉坐标——写入 fixed 前必须除以 zoom，否则所有 fixed 浮层
 * （缩放手柄/浮动条/右键菜单/AI 划词按钮）错位。GovTiptapEditor 与
 * 编辑器本地/协同两模式共用；observer 随组件挂载/卸载自动管理。
 */
export function useUiZoom() {
  const uiZoom = ref(1)

  function syncUiZoom() {
    const z = Number(document.documentElement?.style?.zoom) || 1
    uiZoom.value = z > 0 ? z : 1
  }

  /** 视觉坐标 → fixed 定位坐标（抵消根级 zoom 的二次缩放） */
  function fixedCoord(value: number) {
    return value / uiZoom.value
  }

  let zoomObserver: MutationObserver | null = null

  onMounted(() => {
    syncUiZoom()
    // Layout 的响应式缩放直接改 <html style="zoom">，observe 其 style 变化保持同步
    if (typeof MutationObserver !== 'undefined') {
      zoomObserver = new MutationObserver(syncUiZoom)
      zoomObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['style'] })
    }
  })

  onBeforeUnmount(() => {
    zoomObserver?.disconnect()
    zoomObserver = null
  })

  return { uiZoom, fixedCoord }
}
