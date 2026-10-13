/**
 * useEditorPageSave — 编辑页保存链路（阶段3 页面 ts 化）
 *
 * 职责：自动保存（编辑静默 3s 落工作稿）、手动保存、导出 DOCX（另存为对话框）、
 * 打印（分页稿优先）、文档中台定稿回传、标题→metadata 同步与文件名提取。
 * 内容/标题/基线等页面状态经 deps 注入（单一数据源仍在页面），本组合式函数
 * 只拥有保存链路自身的状态（saveStatusObj、dirty、titleDirty、savingLock、
 * 自动保存定时器、格式规则同步游标）。
 */
import { ref, type Ref, type ComputedRef } from 'vue'
import { ElMessage } from 'element-plus'
import { saveContent, updateDocument } from '../api/modules/document'
import { finalizeDoc } from '../api/modules/docassist'
import { getApiErrorMessage } from '../api/request'
import { extractH1Title } from '../utils/titleExtract'
import { useDocPrintExport } from './useDocPrintExport'
import type { PageMargins } from '../components/editor/pageMargins'

export interface SaveStatus {
  type: 'idle' | 'dirty' | 'saving' | 'saved'
  text: string
}

export interface EditorPageSaveDeps {
  editorRef: Ref<any>
  currentDocId: Ref<string>
  contentHtml: Ref<string>
  docTitle: Ref<string>
  isOwner: ComputedRef<boolean> | Ref<boolean>
  /** 页面加载中标记（普通 let，经 getter 注入） */
  loading: () => boolean
  isGenerating: ComputedRef<boolean> | Ref<boolean>
  diffMode: Ref<boolean>
  isReadonly: ComputedRef<boolean> | Ref<boolean>
  trackChanges: Ref<boolean>
  activeReview: Ref<any>
  collabPermission: ComputedRef<string | null | undefined> | Ref<string | null | undefined>
  currentFormatRules: Ref<any | undefined>
  docMetadata: Ref<Record<string, any> | null>
  loadedBaseline: Ref<string>
  versionBaseline: Ref<string>
  pageMargins: Ref<PageMargins>
  pageLayout: Ref<any>
  numberingMode: Ref<'restart' | 'continue'>
  /** 用户是否手动改过文件名（保存时是否自动提取标题的依据），页面持有 */
  titleManuallyEdited: () => boolean
  /** 送审修订稿保存（导出/手动保存分支用），页面持有 */
  saveTrackChanges: () => Promise<void>
  refreshOrphanComments: () => void
  /** 页面几何保存冲刷（导出/打印/导入前调用），页面持有 */
  flushPageLayoutSave: () => Promise<void> | void
  assistantRef: Ref<any>
  docassistFinalizing: Ref<boolean>
  /** 保存互斥锁：页面（saveTrackChanges）与 composable（doSave）共享读写 */
  savingLock: Ref<boolean>
}

const AUTO_SAVE_DELAY = 3000

export function useEditorPageSave(deps: EditorPageSaveDeps) {
  const { editorRef, currentDocId, contentHtml, docTitle, isOwner, loading, isGenerating, diffMode, isReadonly, trackChanges, activeReview, collabPermission, currentFormatRules, docMetadata, pageMargins, pageLayout, numberingMode, titleManuallyEdited, saveTrackChanges, refreshOrphanComments, flushPageLayoutSave, assistantRef, docassistFinalizing, savingLock } = deps

  const saveStatusObj = ref<SaveStatus>({ type: 'idle', text: '' })
  const dirty = ref(false)
  const titleDirty = ref(false)
  let autoSaveTimer: ReturnType<typeof setTimeout> | null = null
  let lastSyncedRulesJson = ''
  let titleSyncTimer: ReturnType<typeof setTimeout> | null = null

  function fmtTime() {
    const d = new Date()
    const h = String(d.getHours()).padStart(2, '0')
    const m = String(d.getMinutes()).padStart(2, '0')
    return `${h}:${m}`
  }

  // ---- Content change ----
  function onContentChange(html: string) {
    if (loading()) return
    const changed = html !== deps.loadedBaseline.value
    dirty.value = changed
    if (changed) {
      if (saveStatusObj.value.type !== 'saving') {
        saveStatusObj.value = { type: 'dirty', text: '未保存更改' }
      }
      scheduleAutoSave()
    } else {
      cancelAutoSave()
      if (saveStatusObj.value.type === 'dirty') {
        saveStatusObj.value = { type: 'idle', text: '' }
      }
    }
  }

  // ---- 自动保存（编辑停 3s 后静默落工作稿；auto_save 不产生版本、不弹提示） ----
  function autoSaveEligible() {
    if (!currentDocId.value || loading() || isGenerating.value) return false
    if (diffMode.value || isReadonly.value) return false
    // 送审留痕走 track_save 版本链（覆盖同轮版本），保持手动触发
    if (trackChanges.value && activeReview.value) return false
    if (!isOwner.value && collabPermission.value !== 'edit') return false
    return true
  }

  function scheduleAutoSave() {
    if (autoSaveTimer) clearTimeout(autoSaveTimer)
    autoSaveTimer = setTimeout(() => {
      autoSaveTimer = null
      if (!dirty.value || savingLock.value || !autoSaveEligible()) return
      doSave('auto_save', { silent: true }).catch(() => {})
    }, AUTO_SAVE_DELAY)
  }

  function cancelAutoSave() {
    if (autoSaveTimer) {
      clearTimeout(autoSaveTimer)
      autoSaveTimer = null
    }
  }

  async function doSave(changeType: 'manual_save' | 'auto_save' = 'manual_save', opts: { silent?: boolean } = {}) {
    if (!currentDocId.value || savingLock.value) return
    savingLock.value = true
    const silent = !!opts.silent

    try {
      saveStatusObj.value = { type: 'saving', text: silent ? '自动保存中…' : '保存中…' }
      await saveContent(currentDocId.value, contentHtml.value, changeType)

      // 同步持久化已生效的格式规则到 metadata（仅所有者；内容未变时跳过重复请求）
      if (isOwner.value && currentFormatRules.value !== undefined) {
        const rulesJson = JSON.stringify(currentFormatRules.value)
        if (rulesJson !== lastSyncedRulesJson) {
          await updateDocument(currentDocId.value, {
            metadata: { ...docMetadata.value, format_rules: currentFormatRules.value },
          })
          lastSyncedRulesJson = rulesJson
        }
      }

      deps.loadedBaseline.value = contentHtml.value
      dirty.value = false
      deps.versionBaseline.value = contentHtml.value

      // 保存时自动提取标题（仅所有者、仅手动保存；实体解码+空格归一，防 &nbsp; 入文件名）
      if (!silent && isOwner.value && !titleManuallyEdited() && docTitle.value === '未命名文档') {
        const detectedTitle = extractH1Title(contentHtml.value)
        if (detectedTitle) {
          docTitle.value = detectedTitle
          await updateDocument(currentDocId.value, { title: detectedTitle })
          titleDirty.value = false
        }
      }

      saveStatusObj.value = { type: 'saved', text: `${silent ? '已自动保存' : '已保存'} ${fmtTime()}` }
      if (!silent) ElMessage.success('保存成功')
      assistantRef.value?.refreshVersions?.()
    } catch (e) {
      saveStatusObj.value = { type: 'dirty', text: silent ? '自动保存失败' : '保存失败' }
      if (!silent) ElMessage.error('保存失败')
      throw e
    } finally {
      savingLock.value = false
    }
  }

  async function handleSave() {
    if (isReadonly.value) return
    await flushPageLayoutSave()
    // 送审流程内的留痕修改存修订稿；手动修订模式直接保存工作稿（留痕随正文保存）
    if (trackChanges.value && activeReview.value) {
      await saveTrackChanges()
      refreshOrphanComments()
      return
    }
    await doSave('manual_save')
    refreshOrphanComments()
  }

  // ---- 导出/打印：委托共享水路 useDocPrintExport（与协同页同一份实现），
  //      页面差异只在注入钩子——导出前脏稿先落库、前置冲刷页面几何 ----
  const docPrintExport = useDocPrintExport({
    currentDocId: () => currentDocId.value,
    editorRef,
    contentHtml: () => contentHtml.value,
    docTitle: () => docTitle.value,
    pageMargins: () => pageMargins.value,
    currentFormatRules: () => currentFormatRules.value,
    numberingMode: () => numberingMode.value,
    pageLayout: () => pageLayout.value,
    trackChanges: () => trackChanges.value,
    beforeDocxExport: async () => {
      await flushPageLayoutSave()
      // 导出导的是服务端落库稿：脏着导必导旧稿，任何文档导出前先把未保存修改落盘
      if (dirty.value) {
        try {
          if (trackChanges.value && activeReview.value) await saveTrackChanges()
          else await doSave('manual_save')
        } catch {
          return false // doSave/saveTrackChanges 已就地提示保存失败
        }
        if (dirty.value) {
          ElMessage.warning('修订稿尚未保存，暂不能导出')
          return false
        }
      }
    },
    beforePrint: () => flushPageLayoutSave(),
  })

  async function handleExport() {
    await docPrintExport.handleExport()
  }

  function handlePrint() {
    void docPrintExport.handlePrint()
  }

  function handlePrintPreview() {
    void docPrintExport.handlePrintPreview()
  }

  async function handleExportPdf() {
    await docPrintExport.handleExportPdf()
  }

  async function handleExportOfd() {
    await docPrintExport.handleExportOfd()
  }

  /** 定稿（仅文档中台导入文档）：先保存本地工作版本，再回传中台生成新版本 */
  async function handleDocassistFinalize() {
    if (!currentDocId.value || docassistFinalizing.value) return
    if (isReadonly.value) {
      ElMessage.warning('当前文档为只读，无法定稿')
      return
    }
    docassistFinalizing.value = true
    try {
      await handleSave()
      const res = await finalizeDoc(currentDocId.value)
      const d = res.data
      if (d.skipped) ElMessage.info(d.message || '自上次定稿后内容无修改')
      else if (d.queued) ElMessage.warning(d.message || '回传失败已入重试队列，稍后自动重试')
      else {
        ElMessage.success(`已定稿，文档中台生成新版本 v${d.newVersionNo ?? ''}`)
        // 中台在编辑期间另有更新：本次定稿已追加为最新版本，但不含那些中间改动——长时警示供用户到中台核对
        if (d.currentWasUpdated) {
          ElMessage({
            type: 'warning',
            message: `注意：编辑期间文档中台另有 ${d.skippedBaseVersions || ''} 个新版本，本次定稿已追加为最新版本（不含这些改动），请到中台版本历史核对`,
            duration: 8000,
            showClose: true,
          })
        }
      }
    } catch (e: any) {
      ElMessage.error(getApiErrorMessage(e, '定稿失败，请稍后重试'))
    } finally {
      docassistFinalizing.value = false
    }
  }

  // ---- Title ----
  function handleTitleDetected(title: string) {
    // 公文标题始终写入 metadata（不在编辑时自动填充文件名，改在保存时处理）
    syncDocTitleToMetadata(title)
  }

  function syncDocTitleToMetadata(docTitleValue: string) {
    if (!currentDocId.value || !docTitleValue || !isOwner.value) return
    if (titleSyncTimer) clearTimeout(titleSyncTimer)
    titleSyncTimer = setTimeout(async () => {
      if (titleDirty.value && currentDocId.value && !loading()) {
        try {
          await updateDocument(currentDocId.value, { title: docTitleValue })
          titleDirty.value = false
        } catch {
          /* keep titleDirty, retry on next change */
        }
      }
    }, 1000)
  }

  /** 切换文档时重置格式规则同步游标（新文档的规则需要重新同步） */
  function resetFormatRulesSync() {
    lastSyncedRulesJson = ''
  }

  return {
    saveStatusObj,
    resetFormatRulesSync,
    dirty,
    titleDirty,
    fmtTime,
    onContentChange,
    autoSaveEligible,
    scheduleAutoSave,
    cancelAutoSave,
    doSave,
    handleSave,
    handleExport,
    handleExportPdf,
    handleExportOfd,
    handlePrint,
    handlePrintPreview,
    handleDocassistFinalize,
    handleTitleDetected,
  }
}
