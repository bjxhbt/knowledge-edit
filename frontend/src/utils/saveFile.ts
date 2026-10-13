/**
 * 导出保存：优先弹出系统「另存为」对话框让用户选择保存位置（File System
 * Access API，Chromium 系浏览器支持），不可用时回落为浏览器直接下载。
 *
 * 必须回落的两类场景，都不应让导出失败：
 * - Firefox/Safari 等没有 showSaveFilePicker；
 * - 跨域 iframe 里浏览器安全策略禁止弹出文件对话框（嵌入页常态），
 *   此时会抛 SecurityError/NotAllowedError，静默降级为直接下载。
 *
 * 用户在对话框点了取消（AbortError）则什么都不做——尊重选择，不再触发下载。
 */
export type SaveFileResult = 'picker' | 'download' | 'cancelled'

/** File System Access API 的最小类型面（各 TS 版本 lib.dom 声明差异大，自带避免依赖） */
interface SaveFilePickerWindow {
  showSaveFilePicker?: (options?: { suggestedName?: string; types?: { description?: string; accept: Record<string, string[]> }[] }) => Promise<{ createWritable: () => Promise<{ write: (data: Blob) => Promise<void>; close: () => Promise<void> }> }>
}

/**
 * 把 Blob 保存到用户选择的位置。
 * @param suggestedName 默认文件名（含扩展名，须与 ext 一致）
 * @param typeDescription 对话框里显示的文件类型说明（如「Word 文档」）
 * @param mime 文件 MIME 类型
 * @param ext 约束的扩展名（如 '.docx'）
 */
export async function saveBlobAs(blob: Blob, suggestedName: string, typeDescription: string, mime: string, ext: string): Promise<SaveFileResult> {
  const win = window as SaveFilePickerWindow
  if (typeof win.showSaveFilePicker === 'function') {
    try {
      const handle = await win.showSaveFilePicker({
        suggestedName,
        types: [{ description: typeDescription, accept: { [mime]: [ext] } }],
      })
      const writable = await handle.createWritable()
      await writable.write(blob)
      await writable.close()
      return 'picker'
    } catch (e) {
      if ((e as DOMException)?.name === 'AbortError') return 'cancelled'
      /* 其余错误 → 回落直接下载 */
    }
  }
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = suggestedName
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
  return 'download'
}

/**
 * OFD 导出免责口径：OFD 生成器（GB/T 33190）当前只落文本+矢量线条，
 * ImageObject 未支持，正文图片会被省略。后端在 X-Ofd-Dropped-Images
 * 响应头回报导出 HTML 里的图片数，此处解析给调用方提示（>0 才提示）。
 */
export function ofdDroppedImageCount(headers: unknown): number {
  const raw = (headers as Record<string, unknown> | null | undefined)?.['x-ofd-dropped-images']
  const count = Number(raw ?? 0)
  return Number.isFinite(count) && count > 0 ? count : 0
}
