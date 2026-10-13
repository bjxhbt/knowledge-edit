import type { Ref } from 'vue'

/**
 * 大纲 scroll-spy 与标题跳转（GovTiptapEditor 本地/协同两模式共用）。
 *
 * 滚动时找出视口上 1/3 线以上最后一个标题，经 onActiveHeadingChange 通知外层
 * 面板高亮当前节；大纲跳转后有一个 spy 停用窗口，避免平滑滚动期间按 1/3 线
 * 把高亮抢到上一个标题。
 */
export function useOutlineScrollSpy(options: {
  /** 编辑器根元素（滚动容器在其内部按 scrollSelector 查找） */
  rootEl: Ref<HTMLElement | null>
  /** 滚动容器选择器，如 '.gov-tiptap-scroll' / '.collab-tiptap-scroll' */
  scrollSelector: string
  /** 当前节变化回调（通常 emit('active-heading', index)，index=-1 表示正文区） */
  onActiveHeadingChange: (index: number) => void
}) {
  const { rootEl, scrollSelector, onActiveHeadingChange } = options

  let activeHeadingIndex = -1
  let spyPauseTimer: number | undefined

  function pauseScrollSpy(ms: number) {
    if (spyPauseTimer !== undefined) window.clearTimeout(spyPauseTimer)
    spyPauseTimer = window.setTimeout(() => {
      spyPauseTimer = undefined
    }, ms)
  }

  function updateActiveHeading() {
    if (spyPauseTimer !== undefined) return
    const scrollEl = rootEl.value?.querySelector(scrollSelector)
    if (!scrollEl) return
    const rect = scrollEl.getBoundingClientRect()
    const line = rect.top + rect.height * 0.33
    const headings = Array.from(scrollEl.querySelectorAll('h1, h2, h3, h4, h5'))
    let index = -1
    for (let i = 0; i < headings.length; i += 1) {
      if (headings[i].getBoundingClientRect().top <= line) index = i
      else break
    }
    if (index !== activeHeadingIndex) {
      activeHeadingIndex = index
      onActiveHeadingChange(index)
    }
  }

  /** 大纲跳转：按正文标题顺序滚动定位并高亮（编辑态与只读兜底渲染的标题都能命中） */
  function scrollToHeading(index: number) {
    const scrollEl = rootEl.value?.querySelector(scrollSelector)
    const headings = scrollEl ? Array.from(scrollEl.querySelectorAll('h1, h2, h3, h4, h5')) : []
    const target = headings[index] as HTMLElement | undefined
    if (!target) return
    target.scrollIntoView({ behavior: 'smooth', block: 'center' })
    // 重复点击同一标题也要重新触发动画：先摘类并强制回流，再挂类
    target.classList.remove('outline-heading-flash')
    void target.offsetWidth
    target.classList.add('outline-heading-flash')
    setTimeout(() => target.classList.remove('outline-heading-flash'), 1600)
    // 点击跳转立即高亮大纲当前节，并停用 scroll-spy 一小段时间
    if (activeHeadingIndex !== index) {
      activeHeadingIndex = index
      onActiveHeadingChange(index)
    }
    pauseScrollSpy(1200)
  }

  /** 组件卸载时清理停用窗口定时器（避免卸载后仍触发） */
  function dispose() {
    if (spyPauseTimer !== undefined) {
      window.clearTimeout(spyPauseTimer)
      spyPauseTimer = undefined
    }
  }

  return {
    pauseScrollSpy,
    updateActiveHeading,
    scrollToHeading,
    dispose,
  }
}
