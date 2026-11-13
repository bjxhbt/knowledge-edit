/**
 * useEditorPageImport — 编辑页 DOCX 导入链路（阶段3 页面 ts 化）
 *
 * 导入 = 创建协同副本式的落地：调 importDocx 拿到新文档，随后把内容/标题/
 * 基线/页边距/页面几何/格式规则等一次性灌入页面状态。页面状态经 deps 注入
 * （单一数据源仍在页面），本组合式函数只拥有导入的编排顺序与提示。
 */
import type { Ref } from 'vue'
import { ElMessage } from 'element-plus'
import { importDocx } from '../api/modules/document'
import { getApiErrorMessage } from '../api/request'
import { DEFAULT_MARGINS, type PageMargins } from '@zhishu/editor'
import { normalizePageLayout, type PageLayout } from '@zhishu/editor/extensions/pageLayout'
import type { FormatStyleRules } from '@zhishu/editor/api/modules/formatTemplate'
import type { SaveStatus } from './useEditorPageSave'

export interface EditorPageImportDeps {
  currentDocId: Ref<string>
  contentHtml: Ref<string>
  loadedBaseline: Ref<string>
  versionBaseline: Ref<string>
  docTitle: Ref<string>
  docMetadata: Ref<Record<string, any> | null>
  numberingMode: Ref<'restart' | 'continue'>
  pageMargins: Ref<PageMargins>
  pageLayout: Ref<PageLayout>
  currentFormatRules: Ref<FormatStyleRules | undefined>
  pendingFormatRules: Ref<FormatStyleRules | undefined>
  titleManuallyEdited: Ref<boolean>
  showDocList: Ref<boolean>
  saveStatusObj: Ref<SaveStatus>
  dirty: Ref<boolean>
  titleDirty: Ref<boolean>
  fmtTime: () => string
  flushPageLayoutSave: () => Promise<void> | void
  normalizeRulesFontSize: (rules: FormatStyleRules | undefined) => FormatStyleRules | undefined
  loadPageLayoutWithGeometry: (metadata: Record<string, any> | null) => PageLayout
  activeDocKey: string
}

/** 旧文档迁移：page_layout 无 geometry（节几何上线前的文档）时，用
 *  metadata.page_margins 同步各节边距，纸张回落 A4 默认。 */
export function loadPageLayoutWithGeometry(metadata: Record<string, any> | null): PageLayout {
  const raw = metadata?.page_layout
  const rawSections = raw && typeof raw === 'object' && Array.isArray((raw as Record<string, any>).sections) ? (raw as Record<string, any>).sections : []
  const hadGeometry = rawSections.some((section: unknown) => !!(section && typeof section === 'object' && (section as Record<string, any>).geometry))
  const layout = normalizePageLayout(raw)
  const margins = metadata?.page_margins
  if (!hadGeometry && margins && typeof margins === 'object') {
    for (const section of layout.sections) {
      section.geometry = { ...section.geometry, margins: { ...margins } }
    }
  }
  return layout
}

export function useEditorPageImport(deps: EditorPageImportDeps) {
  const { currentDocId, contentHtml, loadedBaseline, versionBaseline, docTitle, docMetadata, numberingMode, pageMargins, pageLayout, currentFormatRules, pendingFormatRules, titleManuallyEdited, showDocList, saveStatusObj, dirty, titleDirty, fmtTime, flushPageLayoutSave, normalizeRulesFontSize, loadPageLayoutWithGeometry, activeDocKey } = deps

  async function handleImport(file: File) {
    await flushPageLayoutSave()
    // 解析失败（.doc 老格式/加密/损坏包后端已兜 400）：给中文提示，页面状态保持原样
    let res: Awaited<ReturnType<typeof importDocx>>
    try {
      res = await importDocx(file)
    } catch (e) {
      ElMessage.error(getApiErrorMessage(e, '导入失败：请确认文件为有效的 .docx 文档'))
      return false
    }
    currentDocId.value = res.data.id
    contentHtml.value = res.data.content_html || ''
    loadedBaseline.value = res.data.content_html || ''
    versionBaseline.value = res.data.content_html || ''
    docTitle.value = res.data.title || '未命名文档'
    docMetadata.value = res.data.metadata || null
    numberingMode.value = (res.data.metadata as Record<string, any>)?.numbering_mode === 'continue' ? 'continue' : 'restart'
    pageMargins.value = (res.data.metadata as Record<string, any>)?.page_margins ?? { ...DEFAULT_MARGINS }
    pageLayout.value = loadPageLayoutWithGeometry(res.data.metadata as Record<string, any> | null)
    const importedRules = normalizeRulesFontSize((res.data.metadata as Record<string, any>)?.format_rules ?? undefined)
    // 导入规则必须立即作为当前规则：标题编号类（headingNumberingClasses）由它
    // 驱动，置空会回落 GB/T 默认编号——CSS 序号（一、二、）叠在原文自动编号
    // （1.1.）上出现双序号。原文外观仍由导入物化的 inline style 保证，规则只
    // 影响编号推导、大纲与一键排版基底，不注入模板 CSS。
    currentFormatRules.value = importedRules || {}
    pendingFormatRules.value = importedRules
    titleManuallyEdited.value = false
    showDocList.value = false
    localStorage.setItem(activeDocKey, res.data.id)
    saveStatusObj.value = { type: 'saved', text: `已导入 ${fmtTime()}` }
    setTimeout(() => {
      dirty.value = false
      titleDirty.value = false
    }, 100)
    ElMessage.success('导入成功')
    if (res.data.compressed_images?.length) {
      ElMessage.warning({
        message: `以下图片已自动压缩：\n${res.data.compressed_images.join('\n')}`,
        duration: 6000,
      })
    }
    // 知情降级：后端盘点未保留的物件（文本框/脚注/目录域…），不再静默丢弃
    if (res.data.conversion_report?.length) {
      ElMessage.warning({
        message: `以下内容未能完整转换：\n${res.data.conversion_report.join('\n')}`,
        duration: 8000,
      })
    }
    return false
  }

  return { handleImport }
}
