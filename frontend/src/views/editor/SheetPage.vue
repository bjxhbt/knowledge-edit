<template>
  <div class="sheet-page">
    <SheetRibbon v-if="ready" :api="apiRef" :title="docTitle" :saving="saving" :can-save="true" @update:title="onRibbonTitle" @save="handleSave(true)" @back-list="goList" @file-command="onFileCommand">
      <template #actions>
        <span v-if="dirty" class="sheet-bar__dirty" title="有未保存修改"></span>
        <span class="sheet-bar__status" :class="`is-${saveStatus.type}`">{{ saveStatus.text }}</span>
      </template>
    </SheetRibbon>

    <!-- Univer 表格编辑区：滚到底继续滚自动加行、滚到最右继续滚自动加列（useGridExpand） -->
    <div v-show="ready" class="sheet-wrap">
      <div ref="containerRef" class="sheet-container"></div>
    </div>

    <div v-if="ready && emptyContent" class="sheet-empty-note">此表格内容为空</div>

    <div v-if="!ready && !fatal" class="sheet-mask sheet-mask--loading">
      <div class="sheet-mask__note">
        <el-icon class="is-loading"><Loading /></el-icon><span>正在打开表格…</span>
      </div>
    </div>

    <div v-if="fatal" class="sheet-mask sheet-mask--error">
      <p class="sheet-mask__title">{{ fatal }}</p>
      <div class="sheet-mask__actions">
        <el-button size="small" @click="reload"
          ><el-icon><RefreshCw /></el-icon><span>重新加载</span></el-button
        >
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 独立表格编辑页（/sheet/:id，doc_type=excel 文档）。
 *
 * 与嵌入表格页（EmbedSheetPage）同一套单机 Univer 装配（无协同桥），差异在持久化：
 * 走站内 documents API（GET/PUT /documents/{id}/excel，快照 JSON + xlsx 原件存 metadata）。
 * 手动保存附前端导出的 xlsx 原件（作为下次打开的解析源），30s 静默暂存只落快照。
 */
import { ref, computed, shallowRef, onErrorCaptured, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import { RefreshCw } from 'lucide-vue-next'
import ExcelJS from 'exceljs'
import { createSheetUniver, ensureMinGridSize } from '@zhishu/sheet/components/sheet/univerSetup'
import SheetRibbon from '@zhishu/sheet/components/sheet/SheetRibbon.vue'
import { useGridExpand } from '@zhishu/sheet/components/sheet/useGridExpand'
import { buildWorkbookDataFromExcelJS } from '../../utils/xlsx/importXlsx'
import { downloadWorkbookBuffer } from '../../utils/xlsx/exportXlsx'
import { saveBlobAs } from '../../utils/saveFile'
import { useEmbedSaveGuard } from '../../composables/useEmbedSaveGuard'
import { getExcelDoc, saveExcelDoc } from '../../api/modules/document'

const route = useRoute()
const router = useRouter()

const ready = ref(false)
const fatal = ref('')
const docId = String(route.params.id || '')

const containerRef = ref<HTMLDivElement | null>(null)
// Univer 实例严禁进 Vue 响应式（官方警告），普通变量持有
let univerInstance: import('@univerjs/core').Univer | null = null
let univerApi: import('@univerjs/presets').FUniver | null = null
// SheetRibbon 的 api 入参：mountEditor 装配完成后才有值（shallowRef 传递，不深代理）
const apiRef = shallowRef<import('@univerjs/core/facade').FUniver | null>(null)
// 网格动态扩容（滚边自动追加 + 右下角入口）
const { attachWheel } = useGridExpand({
  getUniver: () => univerInstance,
  getApi: () => apiRef.value,
  enabled: () => ready.value,
})

const docTitle = ref('')
const dirty = ref(false)
let autosaveTimer: ReturnType<typeof setTimeout> | null = null

// 保存守卫：内容指纹（标题+快照）基线比对 + 在途合并，规则见 composable 注释
const saveGuard = useEmbedSaveGuard(() => JSON.stringify([docTitle.value.trim() || '', univerApi?.getActiveWorkbook()?.getSnapshot() ?? {}]))

const liveSaveStatus = ref<{ type: 'idle' | 'dirty' | 'saving' | 'saved' | 'error'; text: string }>({ type: 'idle', text: '就绪' })
const saveStatus = computed(() => (ready.value ? liveSaveStatus.value : { type: 'idle' as const, text: '就绪' }))
const saving = computed(() => liveSaveStatus.value.type === 'saving')

const emptyContent = computed(() => {
  if (!univerApi) return false
  const snap = univerApi.getActiveWorkbook()?.getSnapshot()
  if (!snap) return true
  const sheets = Object.values((snap as Record<string, any>).sheets || {}) as Array<{ cellData?: Record<string, unknown> }>
  return sheets.every(s => !s.cellData || Object.keys(s.cellData).length === 0)
})

async function loadDoc() {
  if (!docId) {
    fatal.value = '链接不完整。'
    return
  }
  try {
    const res = await getExcelDoc(docId)
    docTitle.value = res.data.title
    await mountEditor(res.data.content_json, res.data.xlsx_base64)
    ready.value = true
  } catch (e: unknown) {
    const status = (e as { response?: { status?: number } }).response?.status
    fatal.value = status === 404 ? '表格不存在或已被删除。' : status === 403 ? '没有权限访问该表格。' : '表格加载失败，请稍后重试。'
  }
}

/** 挂载 Univer：优先已保存快照，否则用 xlsx 原件解析建稿，再退空白工作簿 */
async function mountEditor(contentJson: string | null, xlsxBase64: string | null) {
  if (!containerRef.value) throw new Error('容器未就绪')
  const { univer, univerAPI: api } = createSheetUniver(containerRef.value)
  univerInstance = univer
  univerApi = api
  apiRef.value = api
  if (containerRef.value) attachWheel(containerRef.value)

  let snapshot: Record<string, unknown> | null = null
  if (contentJson) {
    try {
      snapshot = JSON.parse(contentJson) as Record<string, unknown>
    } catch {
      snapshot = null
    }
  }
  if (!snapshot && xlsxBase64) {
    const bytes = Uint8Array.from(atob(xlsxBase64), ch => ch.charCodeAt(0))
    const wb = new ExcelJS.Workbook()
    await wb.xlsx.load(bytes.buffer as ArrayBuffer)
    snapshot = (await buildWorkbookDataFromExcelJS(wb)) as unknown as Record<string, unknown>
  }
  if (snapshot) {
    api.createWorkbook(ensureMinGridSize(snapshot as never) as unknown as Parameters<typeof api.createWorkbook>[0])
  } else {
    api.createWorkbook({ id: 'sheet-doc', sheetOrder: ['sheet-1'], name: '表格', sheets: { 'sheet-1': { id: 'sheet-1', name: 'Sheet1', rowCount: 200, columnCount: 26, cellData: {}, status: 1 } } } as never)
  }
  // 建稿后的快照即基线：此后无改动（含空表格）的保存不发请求
  saveGuard.initBaseline()
  api.onCommandExecuted(() => {
    if (!ready.value) return
    onContentChange()
  })
  // 挂载完成后重算 Univer 场景：容器尺寸未定型时 scene 偏小会使命中/绘制整体偏移
  window.dispatchEvent(new Event('resize'))
}

function onContentChange() {
  dirty.value = !saveGuard.isUnchanged()
  if (dirty.value) {
    liveSaveStatus.value = { type: 'dirty', text: '有未保存修改' }
    scheduleAutosave()
  }
}

function onRibbonTitle(value: string) {
  docTitle.value = value
  onContentChange()
}

function onFileCommand(command: 'save' | 'export') {
  if (command === 'export') void handleExport()
}

function scheduleAutosave() {
  if (autosaveTimer) clearTimeout(autosaveTimer)
  autosaveTimer = setTimeout(() => {
    void handleSave(false, true)
  }, 30_000)
}

/** 保存：手动保存附 xlsx 原件；静默暂存只落快照。无改动/在途合并语义见 saveGuard */
async function handleSave(notify: boolean, silent = false) {
  if (!ready.value || !univerApi) return
  if (!saveGuard.begin()) {
    if (notify && !silent) ElMessage.info('正在保存中，请稍候')
    return
  }
  if (saveGuard.isUnchanged()) {
    saveGuard.end(false)
    dirty.value = false
    liveSaveStatus.value = { type: 'saved', text: '内容无改动' }
    if (notify && !silent) ElMessage.info('内容无改动，无需重复保存')
    return
  }
  liveSaveStatus.value = { type: 'saving', text: '正在保存…' }
  try {
    const snapshotObj = (univerApi.getActiveWorkbook()?.getSnapshot() ?? {}) as Record<string, unknown>
    const snapshotJson = JSON.stringify(snapshotObj)
    let exportXlsxBase64: string | undefined
    if (notify) {
      const bytes = await downloadWorkbookBuffer(snapshotObj)
      exportXlsxBase64 = arrayBufferToBase64(bytes)
    }
    await saveExcelDoc(docId, { title: docTitle.value.trim() || undefined, content_json: snapshotJson, export_xlsx_base64: exportXlsxBase64 })
    dirty.value = false
    const time = new Date().toLocaleTimeString('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit' })
    liveSaveStatus.value = { type: 'saved', text: `已保存 ${time}` }
    if (notify && !silent) ElMessage.success('已保存')
  } catch {
    liveSaveStatus.value = { type: 'error', text: '保存失败，请重试' }
    if (!silent) ElMessage.error('保存失败，请重试')
  } finally {
    // 失败不推进基线：改动仍可再次保存
    saveGuard.end(!liveSaveStatus.value.text.startsWith('保存失败'))
    if (autosaveTimer) {
      clearTimeout(autosaveTimer)
      autosaveTimer = null
    }
  }
}

async function handleExport() {
  if (!univerApi) return
  try {
    const snapshotObj = (univerApi.getActiveWorkbook()?.getSnapshot() ?? {}) as Record<string, unknown>
    const bytes = await downloadWorkbookBuffer(snapshotObj)
    const blob = new Blob([new Uint8Array(bytes)], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    const result = await saveBlobAs(blob, `${docTitle.value.trim() || '表格'}.xlsx`, 'Excel 工作簿', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', '.xlsx')
    if (result === 'picker') ElMessage.success('已保存到所选位置')
    else if (result === 'download') ElMessage.success('已开始下载')
  } catch {
    ElMessage.error('导出失败，请重试')
  }
}

function goList() {
  if (dirty.value && !window.confirm('有未保存修改，确定离开吗？')) return
  void router.push({ name: 'editor' })
}

function arrayBufferToBase64(buffer: ArrayBuffer | Uint8Array): string {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer)
  let binary = ''
  const chunk = 0x8000
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk))
  }
  return btoa(binary)
}

function reload() {
  window.location.reload()
}

function handleKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    void handleSave(true)
  }
}

onMounted(() => {
  // 表格编辑页豁免根级缩放：Univer 命中/绘制不感知祖先 zoom（同 CollabPage excel 视图）
  document.body.dataset.viewportScaleExempt = '1'
  window.addEventListener('keydown', handleKeydown)
  // 等 Layout 清掉根 zoom、容器到达最终尺寸后再挂 Univer（scene 按挂载瞬间尺寸初始化）
  setTimeout(() => {
    window.dispatchEvent(new Event('resize'))
    void loadDoc()
  }, 80)
})

onBeforeUnmount(() => {
  delete document.body.dataset.viewportScaleExempt
  window.dispatchEvent(new Event('resize'))
  window.removeEventListener('keydown', handleKeydown)
  if (autosaveTimer) clearTimeout(autosaveTimer)
  univerInstance?.dispose()
})

onErrorCaptured(err => {
  fatal.value = `页面发生异常：${String((err as Error)?.message || err).slice(0, 120)}`
  return false
})
</script>

<style scoped>
.sheet-page {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--color-bg, #f5f6f8);
  overflow: hidden;
}

.sheet-bar__dirty {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-error, #f54a45);
  flex-shrink: 0;
}

.sheet-bar__status {
  margin-left: auto;
  font-size: 12px;
  color: var(--color-text-secondary, #646a73);
}

.sheet-bar__status.is-error {
  color: var(--color-error, #f54a45);
}

.sheet-bar__status.is-saved {
  color: var(--color-success, #00b578);
}

.sheet-wrap {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
}

.sheet-container {
  flex: 1;
  min-height: 0;
}

.sheet-empty-note {
  position: absolute;
  right: 0;
  bottom: 20%;
  left: 0;
  text-align: center;
  color: var(--color-text-secondary, #646a73);
  font-size: 13px;
}

.sheet-mask {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  background: var(--color-surface, #fff);
  z-index: 10;
}

@supports not (gap: 1px) {
  .sheet-mask > * + * {
    margin-top: 12px;
  }
}

.sheet-mask__title {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary, #1f2329);
  margin: 0;
}

.sheet-mask__note {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text-secondary, #646a73);
}

@supports not (gap: 1px) {
  .sheet-mask__note > * + * {
    margin-left: 8px;
  }
}

.sheet-mask__actions {
  display: flex;
  gap: 8px;
}

@supports not (gap: 1px) {
  .sheet-mask__actions > * + * {
    margin-left: 8px;
  }
}
</style>
