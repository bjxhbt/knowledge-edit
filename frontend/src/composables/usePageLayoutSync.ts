/**
 * usePageLayoutSync — 页面几何持久化（阶段3 页面 ts 化）
 *
 * 职责：页面页签的节几何更新（纸张/方向/边距/分栏/文字方向/背景）合并进
 * page_layout 并走 350ms 防抖持久化；边距变更同步 metadata.page_margins
 * （导出兜底字段与几何保持一致）；flush 供导出/打印/导入/离开页面前冲刷。
 *
 * ownedMetadata（后端 metadata 整体替换语义下的「只提交自有键」助手）由页面
 * 注入——标题/页签/格式规则等其它保存入口共用同一助手。
 */
import { type Ref, type ComputedRef } from 'vue'
import { ElMessage } from 'element-plus'
import { updateDocument } from '../api/modules/document'
import { ensurePageSection, clonePageLayout, createDefaultSectionGeometry, normalizePageLayout, type PageLayout, type PageSectionGeometry } from '../extensions/pageLayout'
import type { PageMargins } from '../components/editor/pageMargins'

export interface PageLayoutSyncDeps {
  currentDocId: Ref<string>
  isOwner: ComputedRef<boolean> | Ref<boolean>
  docMetadata: Ref<Record<string, any> | null>
  pageMargins: Ref<PageMargins>
  pageLayout: Ref<PageLayout>
  ownedMetadata: (keys: string[], extra?: Record<string, unknown>) => Record<string, any>
}

const PAGE_LAYOUT_SAVE_DEBOUNCE = 350

export function usePageLayoutSync(deps: PageLayoutSyncDeps) {
  const { currentDocId, isOwner, docMetadata, pageMargins, pageLayout, ownedMetadata } = deps
  let pageLayoutSaveTimer: ReturnType<typeof setTimeout> | null = null

  async function handlePageMarginsChange(margins: { top: number; right: number; bottom: number; left: number }) {
    pageMargins.value = margins
    docMetadata.value = { ...(docMetadata.value || {}), page_margins: margins }
    if (!currentDocId.value || !isOwner.value) return
    try {
      await updateDocument(currentDocId.value, { metadata: ownedMetadata(['page_margins'], { page_margins: margins }) })
    } catch {
      /* ignore */
    }
  }

  function handleSetSectionGeometry({ sectionId, patch }: { sectionId: string; patch: Partial<PageSectionGeometry> }) {
    const layout = ensurePageSection(clonePageLayout(pageLayout.value), sectionId)
    const index = layout.sections.findIndex(section => section.id === sectionId)
    if (index < 0) return
    const section = layout.sections[index]!
    const geometry: PageSectionGeometry = {
      ...createDefaultSectionGeometry(),
      ...(section.geometry || {}),
      ...patch,
      margins: { ...createDefaultSectionGeometry().margins, ...(section.geometry?.margins || {}), ...(patch.margins || {}) },
    }
    layout.sections[index] = { ...section, geometry }
    if (patch.margins) {
      pageMargins.value = { ...patch.margins }
      docMetadata.value = { ...(docMetadata.value || {}), page_margins: { ...patch.margins } }
    }
    handlePageLayoutChange(layout)
    if (patch.margins && currentDocId.value && isOwner.value) {
      updateDocument(currentDocId.value, { metadata: ownedMetadata(['page_margins'], { page_margins: { ...patch.margins } }) }).catch(() => {})
    }
  }

  async function persistPageLayout() {
    if (!currentDocId.value || !isOwner.value) return
    await updateDocument(currentDocId.value, { metadata: ownedMetadata(['page_layout'], { page_layout: pageLayout.value }) })
  }

  async function flushPageLayoutSave() {
    if (!pageLayoutSaveTimer) return
    clearTimeout(pageLayoutSaveTimer)
    pageLayoutSaveTimer = null
    try {
      await persistPageLayout()
    } catch {
      ElMessage.error('页眉页脚设置保存失败')
    }
  }

  function handlePageLayoutChange(layout: PageLayout) {
    pageLayout.value = normalizePageLayout(layout)
    docMetadata.value = { ...(docMetadata.value || {}), page_layout: pageLayout.value }
    if (pageLayoutSaveTimer) clearTimeout(pageLayoutSaveTimer)
    if (!currentDocId.value || !isOwner.value) return
    pageLayoutSaveTimer = setTimeout(async () => {
      pageLayoutSaveTimer = null
      try {
        await persistPageLayout()
      } catch {
        ElMessage.error('页眉页脚设置保存失败')
      }
    }, PAGE_LAYOUT_SAVE_DEBOUNCE)
  }

  /** 放弃尚未落库的防抖保存（卸载时用） */
  function cancelPageLayoutSave() {
    if (pageLayoutSaveTimer) {
      clearTimeout(pageLayoutSaveTimer)
      pageLayoutSaveTimer = null
    }
  }

  return {
    handlePageMarginsChange,
    cancelPageLayoutSave,
    handleSetSectionGeometry,
    handlePageLayoutChange,
    persistPageLayout,
    flushPageLayoutSave,
  }
}
