/**
 * useEditorDocument — 单篇文档生命周期管理
 *
 * 职责：
 *  - 文档加载、保存、属性同步
 *  - 标题自动检测与同步
 *  - 格式模板管理（加载/暂存/一键排版）
 *  - 公文类型动态属性（propFields/propData）
 *  - 编号模式、页边距等文档设置持久化
 *  - 保存状态展示
 *  - 版本恢复
 *
 * 不含：
 *  - 协同编辑
 *  - AI 生成流式推送
 *  - Diff 模式
 *  - 布局状态
 *  - 路由导航 / 文档列表操作
 *  - 导入/导出
 */

import { ref, computed, watch, nextTick, type Ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getDocument, saveContent, updateDocument, createDocument } from '../api/modules/document'
import { getTemplate } from '@zhishu/editor/api/modules/generation'
import { listActiveFormatTemplates, normalizeFontSize, type FormatTemplate, type FormatStyleRules } from '@zhishu/editor/api/modules/formatTemplate'
import { DOC_TYPE_OPTIONS } from '@zhishu/editor/utils/docTypes'
import { derivePropFieldsFromMetadata, sanitizePropFields } from '../utils/docProps'
import { extractH1Title } from '@zhishu/editor/utils/titleExtract'
import { DEFAULT_MARGINS } from '@zhishu/editor'

// ── 常量 ──────────────────────────────────────────────────────────

export const ACTIVE_DOC_KEY = 'gov-editor-active-doc'

// ── 类型定义 ──────────────────────────────────────────────────────

export interface PropField {
  name: string
  label: string
  type: 'string' | 'textarea' | 'date'
}

export interface SaveStatus {
  type: 'idle' | 'dirty' | 'saving' | 'saved'
  text: string
}

const DEFAULT_PROP_FIELDS: PropField[] = [
  { name: 'recipient', label: '主送机关', type: 'string' },
  { name: 'sender', label: '发文机关', type: 'string' },
  { name: 'date', label: '发文日期', type: 'date' },
]

// ── 辅助函数 ──────────────────────────────────────────────────────

/** 规范化 format_rules 中的 fontSize：去除旧数据的 "pt" 后缀 */
export function normalizeRulesFontSize(rules: FormatStyleRules | undefined): FormatStyleRules | undefined {
  if (!rules) return rules
  const normalized = { ...rules }
  for (const key of Object.keys(normalized)) {
    if (key === 'structure') continue
    const style = normalized[key as keyof FormatStyleRules] as { fontSize?: string } | undefined
    if (style?.fontSize) {
      style.fontSize = normalizeFontSize(style.fontSize)
    }
  }
  return normalized
}

function fmtTime() {
  const d = new Date()
  const h = String(d.getHours()).padStart(2, '0')
  const m = String(d.getMinutes()).padStart(2, '0')
  return `${h}:${m}`
}

// ── composable 主函数 ─────────────────────────────────────────────

export function useEditorDocument(editorRef: Ref<any>) {
  // ---- 文档核心状态 ----
  const contentHtml = ref('')
  const currentDocId = ref('')
  const docTitle = ref('')
  const isOwner = ref(true)
  const docMetadata = ref<Record<string, any> | null>(null)
  const numberingMode = ref<'restart' | 'continue'>('restart')
  const pageMargins = ref({ ...DEFAULT_MARGINS })
  const docType = ref<string | null>(null)
  const docStatus = ref('draft')

  // ---- 内部脏标记 / 锁 ----
  let dirty = false
  let titleDirty = false
  let loading = false
  let savingLock = false
  let loadedBaseline = ''
  let versionBaseline = ''
  let autoSaveTimer: ReturnType<typeof setInterval> | null = null
  let autoCheckpointTimer: ReturnType<typeof setInterval> | null = null
  let titleSyncTimer: ReturnType<typeof setTimeout> | null = null
  let titleManuallyEdited = false
  let docTitleSyncTimer: ReturnType<typeof setTimeout> | null = null

  // ---- 只读/保存状态（需要外部注入 isGenerating） ----
  const isReadonly = computed(() => docStatus.value === 'dirty')
  // 注意：原始 EditorPage 中 isReadonly 还检查 isGenerating，
  // 这里提供 setIsGenerating 注入点
  let _isGeneratingGetter: () => boolean = () => false

  function setIsGeneratingGetter(getter: () => boolean) {
    _isGeneratingGetter = getter
  }

  const isReadonlyFull = computed(() => docStatus.value === 'done' || _isGeneratingGetter())

  // ---- 格式模板状态 ----
  const formatTemplates = ref<FormatTemplate[]>([])
  const pendingFormatRules = ref<FormatStyleRules | undefined>(undefined)
  const currentFormatRules = ref<FormatStyleRules | undefined>(undefined)

  // ---- 文档属性状态 ----
  const propFields = ref<PropField[]>([])
  const propData = ref<Record<string, string>>({})
  const selectedDocType = ref<string | null>(null)
  const typeOptions = computed(() => [{ code: '', name: '未指定' }, ...DOC_TYPE_OPTIONS])

  // ---- 保存状态 ----
  const saveStatusObj = ref<SaveStatus>({ type: 'idle', text: '' })

  // ================================================================
  //  公开方法
  // ================================================================

  /** 加载文档 */
  async function loadDocument(id: string) {
    loading = true
    try {
      const res = await getDocument(id)
      currentDocId.value = res.data.id
      contentHtml.value = res.data.content_html || ''
      loadedBaseline = res.data.content_html || ''
      versionBaseline = res.data.content_html || ''
      docTitle.value = res.data.title || ''
      isOwner.value = res.data.is_owner ?? true
      docStatus.value = res.data.status || 'draft'
      docMetadata.value = res.data.metadata || null
      numberingMode.value = (res.data.metadata as Record<string, any>)?.numbering_mode === 'continue' ? 'continue' : 'restart'
      pageMargins.value = (res.data.metadata as Record<string, any>)?.page_margins ?? { ...DEFAULT_MARGINS }
      const loadedRules = normalizeRulesFontSize((res.data.metadata as Record<string, any>)?.format_rules ?? undefined)
      currentFormatRules.value = loadedRules
      pendingFormatRules.value = loadedRules
      docType.value = res.data.doc_type || null
      titleManuallyEdited = false
      saveStatusObj.value = isReadonlyFull.value ? { type: 'idle', text: '只读模式' } : { type: 'idle', text: '' }
    } finally {
      setTimeout(() => {
        dirty = false
        titleDirty = false
        loading = false
      }, 100)
    }
  }

  /** 新建文档 */
  async function createNew() {
    const res = await createDocument({ title: '未命名文档' })
    currentDocId.value = res.data.id
    docTitle.value = '未命名文档'
    contentHtml.value = ''
    loadedBaseline = ''
    versionBaseline = ''
    docType.value = null
    titleManuallyEdited = false
    localStorage.setItem(ACTIVE_DOC_KEY, res.data.id)
    saveStatusObj.value = { type: 'idle', text: '' }
    setTimeout(() => {
      dirty = false
      titleDirty = false
    }, 100)
    ElMessage.success('已新建文档')
    return res.data.id
  }

  /** 保存 */
  async function doSave(changeType: 'auto_save' | 'manual_save' | 'auto_checkpoint' | 'auto_checkpoint_exit' = 'manual_save', options: { silent?: boolean; assistantRef?: any } = {}) {
    if (!currentDocId.value || savingLock) return
    savingLock = true
    const isAutoSave = changeType === 'auto_save'
    const isCheckpoint = changeType === 'auto_checkpoint' || changeType === 'auto_checkpoint_exit'

    try {
      saveStatusObj.value = {
        type: 'saving',
        text: isAutoSave ? '自动保存中…' : '保存中…',
      }
      await saveContent(currentDocId.value, contentHtml.value, changeType)

      // 同步持久化已生效的格式规则到 metadata（仅所有者，且普通自动保存不重复写 metadata）
      if (isOwner.value && currentFormatRules.value !== undefined && !isAutoSave) {
        await updateDocument(currentDocId.value, {
          metadata: { ...docMetadata.value, format_rules: currentFormatRules.value },
        })
      }

      loadedBaseline = contentHtml.value
      dirty = false

      // 手动保存或离开页面自动版本完成后更新版本基线。
      // 定时自动版本由后端按 10 分钟窗口限流，前端不提前更新，避免被限流后不再重试。
      if (changeType === 'manual_save' || changeType === 'auto_checkpoint_exit') {
        versionBaseline = contentHtml.value
      }

      // 保存时自动提取标题（仅所有者，且普通自动保存不改标题）
      if (!isAutoSave && isOwner.value && !titleManuallyEdited && docTitle.value === '未命名文档') {
        const detectedTitle = extractH1Title(contentHtml.value)
        if (detectedTitle) {
          docTitle.value = detectedTitle
          await updateDocument(currentDocId.value, { title: detectedTitle })
          titleDirty = false
        }
      }

      if (isAutoSave) {
        saveStatusObj.value = { type: 'saved', text: `已自动保存 ${fmtTime()}` }
      } else if (isCheckpoint) {
        saveStatusObj.value = { type: 'saved', text: `已自动生成版本 ${fmtTime()}` }
      } else {
        saveStatusObj.value = { type: 'saved', text: `已保存 ${fmtTime()}` }
      }

      if (!options.silent && !isAutoSave && !isCheckpoint) {
        ElMessage.success('保存成功')
      }
      if (!isAutoSave) {
        options.assistantRef?.refreshVersions?.()
      }
    } catch (e) {
      saveStatusObj.value = { type: 'dirty', text: '保存失败' }
      if (!options.silent) {
        ElMessage.error('保存失败')
      }
      throw e
    } finally {
      savingLock = false
    }
  }

  async function handleSave(assistantRef?: any) {
    await doSave('manual_save', { assistantRef })
  }

  /** 内容变更回调（不含协同推送） */
  function onContentChange(html: string) {
    if (loading) return
    const changed = html !== loadedBaseline
    dirty = changed
    if (changed) {
      if (saveStatusObj.value.type !== 'saving') {
        saveStatusObj.value = { type: 'dirty', text: '未保存更改' }
      }
    } else if (saveStatusObj.value.type === 'dirty') {
      saveStatusObj.value = { type: 'idle', text: '' }
    }
  }

  // ---- 标题 ----

  function handleTitleInput() {
    if (!isOwner.value) return
    titleManuallyEdited = true
    titleDirty = true
    scheduleTitleSync()
  }

  function handleTitleDetected(title: string) {
    syncDocTitleToMetadata(title)
  }

  function syncDocTitleToMetadata(docTitleValue: string) {
    if (!currentDocId.value || !docTitleValue || !isOwner.value) return
    if (docTitleSyncTimer) clearTimeout(docTitleSyncTimer)
    docTitleSyncTimer = setTimeout(async () => {
      try {
        await updateDocument(currentDocId.value!, {
          metadata: { ...docMetadata.value, doc_title: docTitleValue },
        })
      } catch {
        /* ignore */
      }
    }, 1000)
  }

  function scheduleTitleSync() {
    if (titleSyncTimer) clearTimeout(titleSyncTimer)
    titleSyncTimer = setTimeout(async () => {
      if (titleDirty && currentDocId.value && !loading) {
        try {
          await updateDocument(currentDocId.value, { title: docTitle.value })
          titleDirty = false
        } catch {
          /* keep titleDirty, retry on next change */
        }
      }
    }, 1000)
  }

  // ---- 编号模式 / 页边距 ----

  async function handleNumberingModeChange(mode: 'restart' | 'continue') {
    numberingMode.value = mode
    if (!currentDocId.value || !isOwner.value) return
    try {
      await updateDocument(currentDocId.value, {
        metadata: { ...docMetadata.value, numbering_mode: mode },
      })
    } catch {
      /* ignore */
    }
  }

  async function handlePageMarginsChange(margins: { top: number; right: number; bottom: number; left: number }) {
    pageMargins.value = margins
    if (!currentDocId.value || !isOwner.value) return
    try {
      await updateDocument(currentDocId.value, {
        metadata: { ...docMetadata.value, page_margins: margins },
      })
    } catch {
      /* ignore */
    }
  }

  // ---- 公文类型 / 属性 ----

  async function handleDocTypeChangeFromOutline(code: string | null) {
    selectedDocType.value = code || null
    docType.value = code || null

    if (currentDocId.value && isOwner.value) {
      try {
        await updateDocument(currentDocId.value, { doc_type: code || undefined })
      } catch {
        /* ignore */
      }
    }

    if (!code) {
      applyFields(DEFAULT_PROP_FIELDS, propData.value)
      await savePropChanges()
      return
    }

    try {
      const res = await getTemplate(code)
      const schema = res.data.attribute_schema || []
      const fields = schema
        .filter((f: { name: string }) => f.name !== 'title')
        .map((f: { name: string; label: string; type: string }) => ({
          name: f.name,
          label: f.label,
          type: f.type as PropField['type'],
        }))
      applyFields(fields.length > 0 ? fields : DEFAULT_PROP_FIELDS, propData.value)
      await savePropChanges()
    } catch {
      applyFields(DEFAULT_PROP_FIELDS, propData.value)
    }
  }

  async function savePropChanges() {
    if (!currentDocId.value || !isOwner.value) return
    const metadata: Record<string, string> = { ...propData.value }
    if (propFields.value.length > 0) {
      metadata._schema = JSON.stringify(propFields.value)
    }
    try {
      await updateDocument(currentDocId.value, { metadata })
    } catch {
      ElMessage.error('属性保存失败')
    }
  }

  function applyFields(fields: PropField[], existingData?: Record<string, string>) {
    propFields.value = fields
    const data: Record<string, string> = {}
    for (const field of fields) {
      data[field.name] = existingData?.[field.name] || ''
    }
    propData.value = data
  }

  // ---- 格式模板 ----

  async function fetchFormatTemplates() {
    try {
      const { data } = await listActiveFormatTemplates()
      formatTemplates.value = data
    } catch {
      // Non-critical — editor falls back to default styles
    }
  }

  function handleFormatRulesChange(rules: FormatStyleRules | undefined) {
    pendingFormatRules.value = rules
  }

  async function handleOneClickFormat() {
    if (!pendingFormatRules.value) return
    currentFormatRules.value = pendingFormatRules.value
    await nextTick()
    editorRef.value?.applyFormatTemplate?.()
    ElMessage.success('排版完成')
  }

  // ---- 版本恢复 ----

  async function handleVersionRestoreInline() {
    if (currentDocId.value) {
      const res = await getDocument(currentDocId.value)
      contentHtml.value = res.data.content_html || ''
      docTitle.value = res.data.title || ''
      saveStatusObj.value = { type: 'saved', text: `已恢复 ${fmtTime()}` }
      setTimeout(() => {
        dirty = false
      }, 100)
    }
  }

  // ---- 定时器管理 ----

  function startAutoSaveTimers(getDiffMode: () => boolean, assistantRef?: any) {
    autoSaveTimer = setInterval(() => {
      if (dirty && currentDocId.value && !getDiffMode()) {
        doSave('auto_save', { silent: true, assistantRef })
      }
    }, 30000)

    autoCheckpointTimer = setInterval(() => {
      if (currentDocId.value && !getDiffMode() && contentHtml.value !== versionBaseline) {
        doSave('auto_checkpoint', { silent: true, assistantRef })
      }
    }, 600000)
  }

  function stopAutoSaveTimers() {
    if (autoSaveTimer) {
      clearInterval(autoSaveTimer)
      autoSaveTimer = null
    }
    if (autoCheckpointTimer) {
      clearInterval(autoCheckpointTimer)
      autoCheckpointTimer = null
    }
  }

  function stopTitleSyncTimer() {
    if (titleSyncTimer) {
      clearTimeout(titleSyncTimer)
      titleSyncTimer = null
    }
  }

  // ---- 内部状态访问器（供外部读取 dirty 等） ----

  function isDirty() {
    return dirty
  }

  function setDirty(value: boolean) {
    dirty = value
  }

  function isLoading() {
    return loading
  }

  function hasVersionDiff() {
    return contentHtml.value !== versionBaseline
  }

  function getLoadedBaseline() {
    return loadedBaseline
  }

  function setLoadedBaseline(html: string) {
    loadedBaseline = html
  }

  function getVersionBaseline() {
    return versionBaseline
  }

  function setVersionBaseline(html: string) {
    versionBaseline = html
  }

  // ================================================================
  //  Watchers
  // ================================================================

  // Sync propFields/propData from loaded metadata
  watch(
    () => docMetadata.value,
    meta => {
      if (!meta) {
        if (!selectedDocType.value) {
          propFields.value = [...DEFAULT_PROP_FIELDS]
        }
        const data: Record<string, string> = {}
        for (const field of propFields.value) {
          data[field.name] = ''
        }
        propData.value = data
        return
      }

      const schemaRaw = meta._schema
      if (schemaRaw) {
        try {
          // _schema 是历史快照，可能含被污染的内部字段，解析后消毒
          propFields.value = sanitizePropFields(JSON.parse(schemaRaw))
        } catch {
          propFields.value = [...DEFAULT_PROP_FIELDS]
        }
        if (propFields.value.length === 0) {
          propFields.value = [...DEFAULT_PROP_FIELDS]
        }
      } else {
        // 内部键（版式/协同/开放 API 标记等）与非原始值绝不渲染成属性字段
        propFields.value = derivePropFieldsFromMetadata(meta)
        if (propFields.value.length === 0) {
          propFields.value = [...DEFAULT_PROP_FIELDS]
        }
      }

      const data: Record<string, string> = {}
      for (const field of propFields.value) {
        data[field.name] = meta[field.name] || ''
      }
      propData.value = data
    },
    { immediate: true },
  )

  // Sync selectedDocType from docType
  watch(
    () => docType.value,
    t => {
      if (t !== selectedDocType.value) {
        selectedDocType.value = t || null
      }
    },
    { immediate: true },
  )

  // Mark titleDirty when title changes
  watch(docTitle, () => {
    if (loading) return
    titleDirty = true
  })

  // ================================================================
  //  返回
  // ================================================================

  return {
    // 状态
    contentHtml,
    currentDocId,
    docTitle,
    isOwner,
    docMetadata,
    numberingMode,
    pageMargins,
    docType,
    docStatus,
    isReadonly: isReadonlyFull,
    formatTemplates,
    pendingFormatRules,
    currentFormatRules,
    propFields,
    propData,
    selectedDocType,
    typeOptions,
    saveStatusObj,

    // 方法
    loadDocument,
    createNew,
    doSave,
    handleSave,
    onContentChange,
    handleTitleInput,
    handleTitleDetected,
    syncDocTitleToMetadata,
    scheduleTitleSync,
    handleNumberingModeChange,
    handlePageMarginsChange,
    handleDocTypeChangeFromOutline,
    savePropChanges,
    applyFields,
    fetchFormatTemplates,
    handleFormatRulesChange,
    handleOneClickFormat,
    handleVersionRestoreInline,
    startAutoSaveTimers,
    stopAutoSaveTimers,
    stopTitleSyncTimer,
    setIsGeneratingGetter,

    // 内部状态访问器
    isDirty,
    setDirty,
    isLoading,
    hasVersionDiff,
    getLoadedBaseline,
    setLoadedBaseline,
    getVersionBaseline,
    setVersionBaseline,
  }
}
