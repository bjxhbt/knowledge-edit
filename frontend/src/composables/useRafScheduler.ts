/**
 * rAF 合帧调度器：把高频触发（ResizeObserver/watch/输入事件）的同一任务
 * 合并到下一动画帧执行一次。分页引擎的 schedule 与页眉页脚覆盖层的
 * scheduleMeasure 共用此实现。
 *
 * 注意只用于「合并重复调用」场景：一次性延迟（如渲染后校正）应直接用
 * requestAnimationFrame；「静默 N ms 后完成」的 settle 语义应使用
 * setTimeout 防抖——三者语义不同，不做伪装统一。
 */
export interface RafScheduler {
  /** 空闲时在本帧排队 job；已有排队任务时本次调用被吞掉（合帧） */
  run(job: () => void): void
  /** 取消尚未执行的排队任务 */
  cancel(): void
  /** cancel 的别名，语义上表示不再使用 */
  dispose(): void
}

export function createRafScheduler(): RafScheduler {
  let frame: number | null = null
  return {
    run(job: () => void) {
      if (typeof window === 'undefined' || frame !== null) return
      frame = window.requestAnimationFrame(() => {
        frame = null
        job()
      })
    },
    cancel() {
      if (frame !== null) {
        window.cancelAnimationFrame(frame)
        frame = null
      }
    },
    dispose() {
      this.cancel()
    },
  }
}
