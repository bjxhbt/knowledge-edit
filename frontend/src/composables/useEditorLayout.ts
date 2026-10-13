/**
 * useEditorLayout — 编辑器布局状态管理
 *
 * 职责：
 *  - 管理 showDocList、pageWidth、outlineVisible、assistantVisible、shortcutVisible 等布局状态
 *  - 将布局偏好持久化到 localStorage
 *  - 提供 beforeUnload handler 工厂函数
 */

import { ref, watch } from 'vue'

export const LAYOUT_KEY = 'gov-editor-layout'

export interface LayoutState {
  pageWidth: 'a4' | 'wide' | 'fit'
  outlineVisible: boolean
  assistantVisible: boolean
}

export function loadLayout(): LayoutState {
  const defaults: LayoutState = {
    pageWidth: 'a4',
    outlineVisible: window.innerWidth >= 1200,
    assistantVisible: window.innerWidth >= 1600,
  }
  try {
    const raw = localStorage.getItem(LAYOUT_KEY)
    if (raw) return { ...defaults, ...JSON.parse(raw) }
  } catch {
    /* ignore */
  }
  return defaults
}

export function useEditorLayout() {
  const initialLayout = loadLayout()

  const showDocList = ref(true)
  const pageWidth = ref<'a4' | 'wide' | 'fit'>(initialLayout.pageWidth)
  const outlineVisible = ref<boolean>(initialLayout.outlineVisible)
  const assistantVisible = ref<boolean>(initialLayout.assistantVisible)
  // 快捷键面板默认不弹（用户反馈：不点击不自动出现），仅经状态栏「快捷键?」按钮手动开启
  const shortcutVisible = ref(false)

  // 持久化布局偏好到 localStorage
  watch([pageWidth, outlineVisible, assistantVisible], () => {
    try {
      localStorage.setItem(
        LAYOUT_KEY,
        JSON.stringify({
          pageWidth: pageWidth.value,
          outlineVisible: outlineVisible.value,
          assistantVisible: assistantVisible.value,
        }),
      )
    } catch {
      /* ignore */
    }
  })

  function backToList() {
    showDocList.value = true
  }

  /**
   * 创建 beforeunload handler。
   * 调用方传入判断条件，返回可绑定/解绑的事件处理函数。
   */
  function beforeUnloadHandlerFactory(shouldWarn: () => boolean) {
    return (e: BeforeUnloadEvent) => {
      if (shouldWarn()) {
        e.preventDefault()
        e.returnValue = ''
      }
    }
  }

  return {
    showDocList,
    pageWidth,
    outlineVisible,
    assistantVisible,
    shortcutVisible,
    backToList,
    beforeUnloadHandlerFactory,
  }
}
