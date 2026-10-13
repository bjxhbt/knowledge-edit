import request from '../api/request'

/**
 * Export raw HTML as a DOCX file via backend conversion.
 * Does NOT require a stored document — sends HTML directly.
 * docId 提供时后端按该文档的版式 metadata（纸张/页边距/标题编号/格式规则）
 * 导出，报告与原文档主导出同一口径。
 */
export async function exportHtmlAsDocx(html: string, filename: string, docId?: string) {
  const res = await request.post('/documents/export-html', { html, title: filename, doc_id: docId || undefined }, { responseType: 'blob' })
  const blob = new Blob([res.data as Blob])
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename.endsWith('.docx') ? filename : `${filename}.docx`
  a.click()
  URL.revokeObjectURL(url)
}

/**
 * Download plain text content as a .txt file.
 */
export function exportAsText(content: string, filename: string) {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename.endsWith('.txt') ? filename : `${filename}.txt`
  a.click()
  URL.revokeObjectURL(url)
}
