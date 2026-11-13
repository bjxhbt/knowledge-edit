import { computed, ref, type Ref } from 'vue'

/**
 * AI 划词浮层共享状态（GovTiptapEditor 本地/协同两模式共用）。
 *
 * 只收状态与显隐逻辑；选区判定链（字数统计、CellSelection 守卫、权限预检、
 * 焦点守卫）两端有意不同，留在各自 updateSelection 中，通过 showAiBtn/hideAiBtn
 * 或直接写 aiBtnVisible 联动。
 */
export function useSelectionAiOverlay(options: {
  rootEl: Ref<HTMLElement | null>
  /** 视觉坐标 → fixed 定位坐标（来自 useUiZoom） */
  fixedCoord: (value: number) => number
}) {
  const { rootEl, fixedCoord } = options

  const selRect = ref<DOMRect | null>(null)
  const selectedText = ref('')
  const aiBtnVisible = ref(false)
  const aiPopoverVisible = ref(false)

  const aiBtnStyle = computed(() => {
    const r = selRect.value
    if (!r) return { display: 'none' as const }
    // zIndex 低于 EP 弹层(2000+)：即使因时序短暂残留也不盖对话框/下拉
    return { position: 'fixed' as const, top: `${fixedCoord(r.top - 36)}px`, left: `${fixedCoord(Math.max(8, r.left + r.width / 2 - 52))}px`, zIndex: 1500 }
  })

  /** updateSelection 判定链通过后调用：记录选区文本与视觉矩形并显示按钮 */
  function showAiBtn(text: string, rect: DOMRect | null) {
    selectedText.value = text
    selRect.value = rect
    aiBtnVisible.value = !!rect
  }

  function hideAiBtn() {
    aiBtnVisible.value = false
  }

  function openAiPopover() {
    aiPopoverVisible.value = true
    aiBtnVisible.value = false
  }

  /** 焦点进入编辑器以外的元素时收起 AI 悬浮按钮（blur 不触发 selectionchange） */
  function hideAiBtnWhenFocusOutside(event: FocusEvent) {
    const target = event.target
    if (target instanceof globalThis.Node && rootEl.value?.contains(target)) return
    if (aiPopoverVisible.value) return
    aiBtnVisible.value = false
  }

  return {
    selRect,
    selectedText,
    aiBtnVisible,
    aiPopoverVisible,
    aiBtnStyle,
    showAiBtn,
    hideAiBtn,
    openAiPopover,
    hideAiBtnWhenFocusOutside,
  }
}
