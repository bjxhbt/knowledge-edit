/**
 * useDocPrintExport — 导出/打印共享水路（单机编辑页与协同页同一份口径）
 *
 * 收敛原 EditorPage（useEditorPageSave）与 CollabPage 各自复制的导出/打印链路：
 * DOCX 导出（另存为）、分页打印（打印窗口）、打印预览、PDF/OFD 打印导出。
 * 打印 HTML 构建、纸张几何提取、文件落盘与提示只有这一份实现；页面差异经
 * deps 注入——取稿（编辑器句柄）、页面级前置（几何冲刷/脏稿先存/表格短路）、
 * 导出 API（嵌入令牌鉴权页可适配自己的端点）。
 *
 * ⚠ numberingMode 语义为「标题编号」（每级重编/全文连续，continue-numbering CSS），
 * 与 pageLayout.pageNumber.mode（页码每节重起/续前节）是两套编号，勿混。
 */
import { type Ref } from 'vue'
import { ElMessage } from 'element-plus'
import { exportDocx, exportPrintDocument } from '../api/modules/document'
import { getApiErrorMessage } from '../api/request'
import type { FormatStyleRules } from '@zhishu/editor/api/modules/formatTemplate'
import { buildPrintDocumentHtml, printGovDocument } from '@zhishu/editor/utils/printUtils'
import { saveBlobAs, ofdDroppedImageCount } from '../utils/saveFile'
import type { PageMargins } from '@zhishu/editor'

export interface DocPrintExportDeps {
  currentDocId: () => string | null | undefined
  /** 编辑器句柄：取分页稿 getPagedHtml / 平稿 getHtml */
  editorRef: Ref<{ getPagedHtml?: () => string; getHtml?: () => string } | null | undefined>
  /** getHtml 缺席时的兜底正文 */
  contentHtml: () => string
  docTitle: () => string
  pageMargins: () => PageMargins | undefined
  currentFormatRules: () => FormatStyleRules | undefined
  /** 标题编号模式（每级重编/全文连续） */
  numberingMode: () => 'restart' | 'continue'
  /** 页面版式：首节几何作打印纸张（Letter/横向/16K 不恒出 A4 纵向） */
  pageLayout: () => any | undefined
  /** DOCX 导出前置（脏稿先落库/表格短路等）；返回 false 或抛错即中止 */
  beforeDocxExport?: () => Promise<boolean | void> | boolean | void
  /** 打印/PDF/OFD 前置（几何落库冲刷等）；返回 false 即中止，抛错按场景处理 */
  beforePrint?: () => Promise<boolean | void> | boolean | void
  /** DOCX 导出是否携带修订（单机送审修订稿） */
  trackChanges?: () => boolean
  /** 注入导出 API（嵌入令牌鉴权页适配自有端点）；缺省走站内 API */
  fetchDocx?: (docId: string) => Promise<{ data: unknown }>
  fetchPrint?: (docId: string, format: 'pdf' | 'ofd', printHtml: string, title: string) => Promise<{ data: unknown; headers: unknown }>
}

const DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

export function useDocPrintExport(deps: DocPrintExportDeps) {
  /** 分页打印参数：分页稿优先（带页眉页脚页码装饰）、纸张取首节几何 */
  function printArgs() {
    const pagedHtml = deps.editorRef.value?.getPagedHtml?.() || ''
    const flatHtml = deps.editorRef.value?.getHtml?.() || deps.contentHtml()
    const usePaged = /data-pagination-page/.test(pagedHtml)
    const g = deps.pageLayout()?.sections?.[0]?.geometry
    const paper = g ? { widthMm: g.widthMm, heightMm: g.heightMm, orientation: g.orientation } : undefined
    return { html: usePaged ? pagedHtml : flatHtml, usePaged, paper }
  }

  /** 导出落盘统一走 saveBlobAs：另存为对话框优先，取消即静默；成功按落点提示 */
  async function saveExportBlob(blob: Blob, filename: string, description: string, mime: string, ext: string) {
    const result = await saveBlobAs(blob, filename, description, mime, ext)
    if (result === 'picker') ElMessage.success('已保存到所选位置')
    else if (result === 'download') ElMessage.success('导出成功')
  }

  async function handleExport() {
    const docId = deps.currentDocId()
    if (!docId) return
    if ((await deps.beforeDocxExport?.()) === false) return
    try {
      const res = deps.fetchDocx ? await deps.fetchDocx(docId) : await exportDocx(docId, deps.trackChanges?.())
      await saveExportBlob(new Blob([res.data]), `${deps.docTitle() || '文稿'}.docx`, 'Word 文档', DOCX_MIME, '.docx')
    } catch (e) {
      ElMessage.error(getApiErrorMessage(e, '导出失败，请稍后重试'))
    }
  }

  /** 打印/PDF/OFD 共用前置：返回 false 中止；前置抛错时由调用方决定吞或弹 */
  async function runBeforePrint() {
    return (await deps.beforePrint?.()) !== false
  }

  async function handlePrint() {
    if (!deps.currentDocId()) return
    try {
      if (!(await runBeforePrint())) return
    } catch {
      return // 打印不因前置（几何落库）失败而阻塞
    }
    const { html, usePaged, paper } = printArgs()
    printGovDocument(html, deps.docTitle() || '文稿', deps.pageMargins(), deps.currentFormatRules(), usePaged, deps.numberingMode(), paper)
  }

  /** 打印预览：同一分页稿开窗渲染，但不触发打印不关窗，供核对后自行 Ctrl+P */
  async function handlePrintPreview() {
    if (!deps.currentDocId()) return
    try {
      if (!(await runBeforePrint())) return
    } catch {
      return
    }
    const { html, usePaged, paper } = printArgs()
    printGovDocument(html, deps.docTitle() || '文稿', deps.pageMargins(), deps.currentFormatRules(), usePaged, deps.numberingMode(), paper, false)
  }

  /** 打印导出（PDF/OFD）公共体：与打印同一 HTML 构建口径，POST 给后端
   *  Chromium 渲染（PDF），OFD 由 PDF 文本模式转换；响应为文件流。 */
  async function exportPrint(format: 'pdf' | 'ofd') {
    const docId = deps.currentDocId()
    if (!docId) return
    if ((await deps.beforePrint?.()) === false) return
    const { html, usePaged, paper } = printArgs()
    const title = deps.docTitle() || '文稿'
    const printHtml = buildPrintDocumentHtml(html, title, deps.pageMargins(), deps.currentFormatRules(), usePaged, deps.numberingMode(), paper)
    const res = deps.fetchPrint ? await deps.fetchPrint(docId, format, printHtml, title) : await exportPrintDocument(docId, format, printHtml, title, window.location.origin)
    const dropped = ofdDroppedImageCount(res.headers)
    if (format === 'ofd' && dropped) ElMessage.warning(`OFD 格式暂不支持嵌入图片，已省略其中 ${dropped} 张图片`)
    const mime = format === 'pdf' ? 'application/pdf' : 'application/ofd'
    await saveExportBlob(new Blob([res.data], { type: mime }), `${title}.${format}`, format.toUpperCase() + ' 文档', mime, `.${format}`)
  }

  async function handleExportPdf() {
    try {
      await exportPrint('pdf')
    } catch (e) {
      ElMessage.error(getApiErrorMessage(e, 'PDF 导出失败（需服务端安装 playwright）'))
    }
  }

  async function handleExportOfd() {
    try {
      await exportPrint('ofd')
    } catch (e) {
      ElMessage.error(getApiErrorMessage(e, 'OFD 导出失败（需服务端安装 playwright/easyofd）'))
    }
  }

  return {
    printArgs,
    handleExport,
    handlePrint,
    handlePrintPreview,
    handleExportPdf,
    handleExportOfd,
  }
}
