/**
 * 剪贴板写入统一出口（HTTP 非安全上下文可用）。
 *
 * navigator.clipboard 仅存在于安全上下文（HTTPS / localhost）；生产环境常以
 * http://<ip>:<端口> 访问，页面里裸调用必然抛 TypeError，表现为「复制失败，
 * 请手动选择复制」。统一走此工具：优先异步 Clipboard API（安全上下文下体验
 * 最好），失败或不存在时降级 document.execCommand('copy')——该 API 虽已废弃，
 * 但在非安全上下文是当前各浏览器唯一可用的编程复制通道。
 */

/** 复制纯文本，返回是否成功（不弹任何消息，由调用方决定提示口径）。
 *  beforeFallback：Clipboard API 失败、落入 execCommand 降级前调用（编辑器
 *  复制选区时需先重新聚焦选区，execCommand 才能复制到内容）。 */
export async function copyTextToClipboard(text: string, beforeFallback?: () => void): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 非安全上下文 / 权限被拒 / 失焦，落入 execCommand 降级
  }
  beforeFallback?.()
  return execCommandCopy(makeTextarea(text))
}

/** 复制富文本（HTML 主格式 + 纯文本降级），返回是否成功。 */
export async function copyRichTextToClipboard(html: string, text: string): Promise<boolean> {
  try {
    if (typeof ClipboardItem !== 'undefined' && navigator.clipboard?.write) {
      await navigator.clipboard.write([
        new ClipboardItem({
          'text/html': new Blob([html], { type: 'text/html' }),
          'text/plain': new Blob([text], { type: 'text/plain' }),
        }),
      ])
      return true
    }
  } catch {
    // 落入 execCommand 降级
  }
  // 选中临时富内容再 copy，多数浏览器会连带 text/html；不行再退纯文本
  return execCommandCopy(makeRichDiv(html)) || execCommandCopy(makeTextarea(text))
}

function makeTextarea(text: string): HTMLTextAreaElement {
  const el = document.createElement('textarea')
  el.value = text
  el.setAttribute('readonly', '')
  el.style.position = 'fixed'
  el.style.top = '-9999px'
  return el
}

function makeRichDiv(html: string): HTMLDivElement {
  const el = document.createElement('div')
  el.contentEditable = 'true'
  el.innerHTML = html
  el.style.position = 'fixed'
  el.style.top = '-9999px'
  return el
}

/** 挂载临时元素 → 选中内容 → execCommand 复制 → 清理并还原焦点。 */
function execCommandCopy(el: HTMLElement): boolean {
  const prevFocus = document.activeElement
  try {
    document.body.appendChild(el)
    el.focus()
    const selection = window.getSelection()
    selection?.removeAllRanges()
    if (el instanceof HTMLTextAreaElement) {
      el.select()
    } else {
      const range = document.createRange()
      range.selectNodeContents(el)
      selection?.addRange(range)
    }
    return document.execCommand('copy')
  } catch {
    return false
  } finally {
    window.getSelection()?.removeAllRanges()
    el.remove()
    if (prevFocus instanceof HTMLElement) prevFocus.focus()
  }
}
