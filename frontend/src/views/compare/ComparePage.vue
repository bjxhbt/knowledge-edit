<template>
  <div class="compare-page app-page">
    <!-- Top Toolbar -->
    <div class="page-toolbar">
      <div class="toolbar-left">
        <span class="page-title">AI 智能比对</span>
        <el-tag v-if="result" type="success" effect="plain" size="small" round>比对完成</el-tag>
      </div>
      <div class="toolbar-right">
        <el-radio-group v-model="compareMode" size="default" :disabled="!!result">
          <el-radio-button value="document">选择文档</el-radio-button>
          <el-radio-button value="text">手动输入</el-radio-button>
        </el-radio-group>
      </div>
    </div>

    <!-- History Bar -->
    <div class="history-bar">
      <div class="history-bar-header" @click="historyExpanded = !historyExpanded">
        <div class="history-bar-header-left">
          <el-icon :size="14"><Clock /></el-icon>
          <span class="history-bar-title">历史记录</span>
        </div>
        <span v-if="historyList.length" class="history-bar-count">{{ historyList.length }}</span>
        <el-icon class="history-bar-toggle"><ArrowUp v-if="historyExpanded" /><ArrowDown v-else /></el-icon>
      </div>
      <div v-if="historyExpanded && historyList.length" class="history-bar-list">
        <div v-for="item in historyList" :key="item.id" class="history-bar-item" :class="{ active: currentRecordId === item.id }" @click="restoreCompareHistory(item)">
          <span class="hbi-time">{{ formatHistoryTime(item.created_at) }}</span>
          <span class="hbi-summary">{{ (item.input_summary || '').slice(0, 40) }}</span>
          <span v-if="item.metadata_?.result?.stats" class="hbi-similarity"> {{ item.metadata_.result.stats.similarity }}% </span>
          <el-button text size="small" class="hbi-delete" @click.stop="handleDeleteHistory(item.id)">
            <el-icon><Delete /></el-icon>
          </el-button>
        </div>
      </div>
      <div v-if="historyExpanded && !historyList.length" class="history-bar-empty">暂无记录</div>
    </div>

    <!-- Main Content: Two panels -->
    <div class="compare-body">
      <!-- Left: Original -->
      <div class="compare-panel">
        <div class="panel-header">
          <div class="panel-header-left">
            <span class="panel-title">原文 <span class="panel-hint">（基准文档）</span></span>
            <span v-if="charCountA" class="panel-meta">{{ charCountA }} 字</span>
          </div>
          <template v-if="compareMode === 'document'">
            <el-select v-model="docIdA" filterable placeholder="选择文档..." size="default" style="width: 200px" :disabled="!!result" @change="loadVersionsA">
              <el-option v-for="doc in documents" :key="doc.id" :label="doc.title" :value="doc.id" />
            </el-select>
            <el-select v-if="versionsA.length > 0" v-model="versionA" placeholder="选择版本" clearable size="default" style="width: 220px" :disabled="!!result">
              <el-option v-for="ver in versionsA" :key="ver.version_number" :label="`v${ver.version_number} - ${changeTypeLabel(ver.change_type)} (${formatTime(ver.created_at)})`" :value="ver.version_number" />
            </el-select>
          </template>
        </div>
        <div class="panel-content">
          <!-- Empty state -->
          <div v-if="compareMode === 'document' && !previewA && !htmlA" class="doc-empty">
            <BaseEmptyState title="选择基准文档" description="从上方下拉框选择一篇文档作为比对基准" :icon="Document" compact>
              <template #hint>
                <el-icon :size="14"><ArrowUp /></el-icon>
                点击上方「选择文档...」下拉框
              </template>
            </BaseEmptyState>
          </div>
          <!-- Text input mode -->
          <template v-else-if="compareMode === 'text' && !result">
            <GovTiptapEditor v-model="htmlA" :page-width="'a4'" :readonly="!!result" :show-immersive="false" />
          </template>
          <!-- Document preview -->
          <template v-else>
            <div class="doc-paper-wrapper">
              <DocPaper>
                <div class="doc-paper-content gov-doc-content" v-html="displayHtmlA" />
              </DocPaper>
            </div>
          </template>
        </div>
      </div>

      <!-- Right: Modified with inline diff -->
      <div class="compare-panel">
        <div class="panel-header">
          <div class="panel-header-left">
            <span class="panel-title">
              {{ result ? '比对结果' : '修改后' }}
              <span class="panel-hint">（{{ result ? '高亮处为差异内容，点击查看详情' : '待比对' }}）</span>
            </span>
            <span v-if="charCountB" class="panel-meta">{{ charCountB }} 字</span>
          </div>
          <template v-if="compareMode === 'document'">
            <el-select v-model="docIdB" filterable placeholder="选择文档..." size="default" style="width: 200px" :disabled="!!result" @change="loadVersionsB">
              <el-option v-for="doc in documents" :key="doc.id" :label="doc.title" :value="doc.id" />
            </el-select>
            <el-select v-if="versionsB.length > 0" v-model="versionB" placeholder="选择版本" clearable size="default" style="width: 220px" :disabled="!!result">
              <el-option v-for="ver in versionsB" :key="ver.version_number" :label="`v${ver.version_number} - ${changeTypeLabel(ver.change_type)} (${formatTime(ver.created_at)})`" :value="ver.version_number" />
            </el-select>
          </template>
        </div>

        <!-- Stats row inside right panel when result exists -->
        <div v-if="result" class="stats-strip">
          <BaseStatCard :value="`${result.stats.similarity}%`" label="相似度" tone="primary" compact />
          <BaseStatCard :value="result.stats.inserted" label="新增" tone="success" compact />
          <BaseStatCard :value="result.stats.deleted" label="删除" tone="danger" compact />
          <BaseStatCard v-if="result.stats.replaced" :value="result.stats.replaced" label="修改" tone="warning" compact />
          <BaseStatCard v-if="result.stats.format_changed" :value="result.stats.format_changed" label="格式" compact />
        </div>

        <!-- Toolbar when result exists -->
        <div v-if="result" class="action-bar">
          <div class="action-bar-left">
            <span class="action-bar-hint">共发现 {{ totalChanges }} 处差异</span>
          </div>
          <div class="action-bar-right">
            <el-button @click="handleExportCompare">
              <el-icon><Download /></el-icon><span>导出</span>
            </el-button>
            <el-button @click="handlePrintCompare">
              <el-icon><Printer /></el-icon><span>打印</span>
            </el-button>
            <el-button @click="handleReset">重新比对</el-button>
          </div>
        </div>

        <div class="panel-content">
          <!-- Loading state -->
          <div v-if="comparing && !result" class="panel-loading">
            <div class="loading-animation">
              <span class="pulse-dot"></span>
              <span class="pulse-dot"></span>
              <span class="pulse-dot"></span>
            </div>
            <p>AI 正在智能比对</p>
            <span class="loading-timer">{{ elapsedSeconds }}s</span>
          </div>

          <!-- Empty state for document mode -->
          <div v-else-if="compareMode === 'document' && !previewB && !htmlB && !result" class="doc-empty">
            <BaseEmptyState title="选择待比对文档" description="选择第二篇文档或不同版本" :icon="Document" compact>
              <template #hint>
                <el-icon :size="14"><ArrowUp /></el-icon>
                点击上方「选择文档...」下拉框
              </template>
            </BaseEmptyState>
          </div>

          <!-- Text input mode without result -->
          <template v-else-if="compareMode === 'text' && !result">
            <GovTiptapEditor v-model="htmlB" :page-width="'a4'" :show-immersive="false" />
          </template>

          <!-- Result view: inline diff in document -->
          <template v-else-if="result">
            <div class="doc-paper-wrapper">
              <DocPaper>
                <div class="doc-paper-content gov-doc-content" v-html="inlineDiffHtml" @click="handleDiffClick" />
              </DocPaper>
            </div>
          </template>

          <!-- Document mode preview without result -->
          <template v-else>
            <div class="doc-paper-wrapper">
              <DocPaper>
                <div class="doc-paper-content gov-doc-content" v-html="previewB" />
              </DocPaper>
            </div>
          </template>
        </div>
      </div>
    </div>

    <!-- Start Compare Action -->
    <div v-if="!result && !comparing" class="compare-footer">
      <el-button type="primary" size="large" :disabled="!canCompare" @click="handleCompare">
        <el-icon><EditPen /></el-icon>
        <span>开始 AI 智能比对</span>
      </el-button>
    </div>

    <!-- Streaming progress bar -->
    <div v-if="comparing && result" class="streaming-bar">
      <span class="pulse-dot-sm"></span>
      <span>正在接收结果...</span>
      <span class="streaming-timer">{{ elapsedSeconds }}s</span>
    </div>

    <!-- AI Analysis Panel inside right panel footer -->
    <div v-if="aiAnalysis && result" class="ai-analysis-bar">
      <div class="ai-analysis-inner">
        <div class="ai-analysis-header">
          <el-icon :size="16" color="var(--color-primary)"><InfoFilled /></el-icon>
          <span class="ai-analysis-title">AI 智能分析</span>
        </div>
        <p class="ai-analysis-text">{{ aiAnalysis }}</p>
      </div>
    </div>

    <!-- Diff tooltip -->
    <Teleport to="body">
      <div v-if="tooltip.visible" class="diff-tooltip" :style="tooltipStyle" @click.stop>
        <div class="diff-tooltip-header">
          <el-tag size="default" effect="plain">{{ tooltip.changeType }}</el-tag>
          <el-button text size="small" class="diff-tooltip-close" @click="tooltip.visible = false">
            <el-icon><Close /></el-icon>
          </el-button>
        </div>
        <div v-if="tooltip.reason" class="diff-tooltip-reason">{{ tooltip.reason }}</div>
        <div class="diff-tooltip-diff">
          <span v-if="tooltip.oldText" class="diff-tooltip-del">{{ tooltip.oldText }}</span>
          <span v-if="tooltip.oldText && tooltip.newText" class="diff-tooltip-arrow">→</span>
          <span v-if="tooltip.newText" class="diff-tooltip-ins">{{ tooltip.newText }}</span>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch, nextTick, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Delete, ArrowUp, ArrowDown, EditPen, InfoFilled, Close, Clock, Document, Download, Printer } from '@element-plus/icons-vue'
import BaseEmptyState from '@zhishu/editor/ui/BaseEmptyState.vue'
import BaseStatCard from '../../components/base/BaseStatCard.vue'
import DocPaper from '@zhishu/editor/ui/DocPaper.vue'
import { compareDocuments, compareStoredDocuments, type CompareResult } from '../../api/modules/compare'
import { listDocuments, type DocumentItem } from '../../api/modules/document'
import { listVersions, getVersion, type VersionItem } from '@zhishu/editor/api/modules/version'
import { listOperations, deleteOperation, type OperationRecord } from '../../api/modules/operations'
import { exportHtmlAsDocx } from '../../utils/exportUtils'
import { printGovDocument } from '@zhishu/editor/utils/printUtils'
import { formatShortDateTime as formatTime } from '../../utils/date'
import GovTiptapEditor from '@zhishu/editor/components/editor/GovTiptapEditor.vue'

const route = useRoute()

// ---- Mode & State ----
const compareMode = ref<'text' | 'document'>('document')
const htmlA = ref('')
const htmlB = ref('')
const comparing = ref(false)
const result = ref<CompareResult | null>(null)
const currentRecordId = ref('')
const elapsedSeconds = ref(0)
const aiAnalysis = ref('')
let timerHandle: ReturnType<typeof setInterval> | null = null

// Document mode
const documents = ref<DocumentItem[]>([])
const docIdA = ref('')
const docIdB = ref('')
const versionA = ref<number | undefined>(undefined)
const versionB = ref<number | undefined>(undefined)
const versionsA = ref<VersionItem[]>([])
const versionsB = ref<VersionItem[]>([])
const previewA = ref('')
const previewB = ref('')

// Tooltip
const tooltip = ref({
  visible: false,
  diffIdx: -1,
  changeType: '',
  reason: '',
  oldText: '',
  newText: '',
  top: 0,
  left: 0,
})

// ---- Computed ----
function stripHtml(html: string): string {
  return html
    .replace(/<[^>]+>/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

const charCountA = computed(() => stripHtml(compareMode.value === 'text' ? htmlA.value : previewA.value).length)
const charCountB = computed(() => stripHtml(compareMode.value === 'text' ? htmlB.value : previewB.value).length)

const canCompare = computed(() => {
  if (comparing.value) return false
  if (compareMode.value === 'text') {
    return !!stripHtml(htmlA.value) && !!stripHtml(htmlB.value)
  }
  return !!docIdA.value && !!docIdB.value
})

const totalChanges = computed(() => {
  if (!result.value) return 0
  return result.value.diffs.filter(d => d.type !== 'equal').length
})

const displayHtmlA = computed(() => {
  if (compareMode.value === 'text') return htmlA.value
  return previewA.value
})

// Build inline diff HTML for the modified document
const inlineDiffHtml = computed(() => {
  if (!result.value) return ''
  const diffs = result.value.diffs
  const parts: string[] = []

  for (let i = 0; i < diffs.length; i++) {
    const d = diffs[i]

    if (d.type === 'equal') {
      parts.push(d.html_a || d.text_a || '')
    } else if (d.type === 'delete') {
      parts.push(`<span class="cmp-inline cmp-del" data-idx="${i}">${d.html_a || d.text_a || ''}</span>`)
    } else if (d.type === 'insert') {
      parts.push(`<span class="cmp-inline cmp-ins" data-idx="${i}">${d.html_b || d.text_b || ''}</span>`)
    } else if (d.type === 'replace') {
      const inlineParts: string[] = []
      if (d.inline_diffs && d.inline_diffs.length > 0) {
        for (const id of d.inline_diffs) {
          if (id.type === 'equal') {
            inlineParts.push(escapeHtml(id.text))
          } else if (id.type === 'delete') {
            inlineParts.push(`<del class="cmp-char-del">${escapeHtml(id.text)}</del>`)
          } else if (id.type === 'insert') {
            inlineParts.push(`<ins class="cmp-char-ins">${escapeHtml(id.text)}</ins>`)
          }
        }
      } else {
        inlineParts.push(`<del class="cmp-char-del">${d.html_a || d.text_a || ''}</del>`)
        inlineParts.push(`<ins class="cmp-char-ins">${d.html_b || d.text_b || ''}</ins>`)
      }
      parts.push(`<span class="cmp-inline cmp-replace" data-idx="${i}">${inlineParts.join('')}</span>`)
    } else if (d.type === 'format') {
      parts.push(`<span class="cmp-inline cmp-format" data-idx="${i}"><span class="cmp-fmt-badge">格式变更</span>${d.html_b || d.text_b || ''}</span>`)
    }
  }

  return parts.join('')
})

function escapeHtml(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

const tooltipStyle = computed(() => ({
  top: `${tooltip.value.top}px`,
  left: `${tooltip.value.left}px`,
}))

// ---- Timer ----
function startTimer() {
  elapsedSeconds.value = 0
  timerHandle = setInterval(() => {
    elapsedSeconds.value++
  }, 1000)
}

function stopTimer() {
  if (timerHandle) {
    clearInterval(timerHandle)
    timerHandle = null
  }
}

// ---- History ----
const historyList = ref<OperationRecord[]>([])
const historyExpanded = ref(false)

async function loadHistory() {
  try {
    const res = await listOperations('compare')
    historyList.value = res.data?.data || []
  } catch {
    // ignore
  }
}

function formatHistoryTime(t: string | null) {
  if (!t) return ''
  return new Date(t).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function restoreCompareHistory(item: OperationRecord) {
  if (!item.metadata_) {
    ElMessage.info('该记录无详细数据')
    return
  }

  const meta = item.metadata_
  currentRecordId.value = item.id

  if (meta.mode === 'document' && meta.doc_id_a && meta.doc_id_b) {
    compareMode.value = 'document'
    docIdA.value = meta.doc_id_a
    docIdB.value = meta.doc_id_b
    versionA.value = meta.version_a
    versionB.value = meta.version_b
    nextTick(async () => {
      await loadVersionsA()
      await loadVersionsB()
      await loadPreviewA()
      await loadPreviewB()
      if (meta.result) {
        result.value = meta.result as CompareResult
        if (meta.ai_analysis) aiAnalysis.value = meta.ai_analysis
      }
    })
  } else {
    compareMode.value = 'text'
    if (meta.text_a) htmlA.value = meta.text_a
    if (meta.text_b) htmlB.value = meta.text_b
    if (meta.result) {
      result.value = meta.result as CompareResult
      if (meta.ai_analysis) aiAnalysis.value = meta.ai_analysis
    }
  }
}

async function handleDeleteHistory(id: string) {
  try {
    await deleteOperation(id)
    historyList.value = historyList.value.filter(h => h.id !== id)
  } catch {
    // ignore
  }
}

// ---- Version Loading ----
async function loadVersionsA() {
  if (!docIdA.value) {
    versionsA.value = []
    previewA.value = ''
    return
  }
  try {
    const res = await listVersions(docIdA.value)
    versionsA.value = res.data
    await loadPreviewA()
  } catch {
    versionsA.value = []
  }
}

async function loadVersionsB() {
  if (!docIdB.value) {
    versionsB.value = []
    previewB.value = ''
    return
  }
  try {
    const res = await listVersions(docIdB.value)
    versionsB.value = res.data
    await loadPreviewB()
  } catch {
    versionsB.value = []
  }
}

async function loadPreviewA() {
  if (!docIdA.value) {
    previewA.value = ''
    return
  }
  if (versionA.value != null) {
    try {
      const res = await getVersion(docIdA.value, versionA.value)
      previewA.value = res.data.content_html || ''
    } catch {
      previewA.value = ''
    }
  } else {
    const doc = documents.value.find(d => d.id === docIdA.value)
    previewA.value = doc?.content_html || ''
  }
}

async function loadPreviewB() {
  if (!docIdB.value) {
    previewB.value = ''
    return
  }
  if (versionB.value != null) {
    try {
      const res = await getVersion(docIdB.value, versionB.value)
      previewB.value = res.data.content_html || ''
    } catch {
      previewB.value = ''
    }
  } else {
    const doc = documents.value.find(d => d.id === docIdB.value)
    previewB.value = doc?.content_html || ''
  }
}

watch(versionA, () => loadPreviewA())
watch(versionB, () => loadPreviewB())

// ---- Compare Actions ----
async function handleCompare() {
  comparing.value = true
  result.value = null
  aiAnalysis.value = ''
  startTimer()

  try {
    let res: { data: CompareResult }
    if (compareMode.value === 'text') {
      res = await compareDocuments(htmlA.value, htmlB.value)
    } else {
      res = await compareStoredDocuments({ doc_id: docIdA.value, version_number: versionA.value }, { doc_id: docIdB.value, version_number: versionB.value })
    }
    result.value = res.data
    generateAiAnalysis(res.data)
    loadHistory()
  } catch {
    ElMessage.error('比对失败')
  } finally {
    stopTimer()
    comparing.value = false
  }
}

function generateAiAnalysis(data: CompareResult) {
  const stats = data.stats
  const parts: string[] = []

  parts.push(`文档相似度 ${stats.similarity}%，`)

  const changes: string[] = []
  if (stats.inserted > 0) changes.push(`${stats.inserted} 处新增`)
  if (stats.deleted > 0) changes.push(`${stats.deleted} 处删除`)
  if (stats.replaced) changes.push(`${stats.replaced} 处修改`)
  if (stats.format_changed) changes.push(`${stats.format_changed} 处格式调整`)
  if (changes.length) parts.push(`共 ${changes.join('、')}。`)

  if (stats.similarity >= 95) {
    parts.push('两篇文档高度相似，仅有少量调整，无需过多关注。')
  } else if (stats.similarity >= 80) {
    parts.push('文档有一定修改，建议逐项审核变更内容。')
  } else if (stats.similarity >= 50) {
    parts.push('文档差异较大，建议仔细核对关键内容是否遗漏。')
  } else {
    parts.push('两篇文档差异显著，请确认是否选择了正确的文档版本。')
  }

  const replaceDiffs = data.diffs.filter(d => d.type === 'replace')
  if (replaceDiffs.length > 0 && replaceDiffs.length <= 5) {
    parts.push(' 主要修改：')
    for (const rd of replaceDiffs) {
      const oldT = stripHtml(rd.text_a || rd.html_a || '').slice(0, 20)
      const newT = stripHtml(rd.text_b || rd.html_b || '').slice(0, 20)
      parts.push(`「${oldT}」→「${newT}」；`)
    }
  }

  aiAnalysis.value = parts.join('')
}

// ---- Diff Tooltip ----
function handleDiffClick(e: MouseEvent) {
  const target = (e.target as HTMLElement).closest('.cmp-inline') as HTMLElement | null
  if (!target) {
    tooltip.value.visible = false
    return
  }
  const idx = Number(target.dataset.idx)
  if (isNaN(idx) || !result.value) return

  const d = result.value.diffs[idx]
  if (!d) {
    tooltip.value.visible = false
    return
  }

  const rect = target.getBoundingClientRect()
  const changeTypeMap: Record<string, string> = {
    insert: '新增内容',
    delete: '删除内容',
    replace: '内容修改',
    format: '格式变更',
  }

  tooltip.value = {
    visible: true,
    diffIdx: idx,
    changeType: changeTypeMap[d.type] || d.type,
    reason: d.type === 'replace' && d.inline_diffs?.length ? `共 ${d.inline_diffs.filter(id => id.type !== 'equal').length} 处字符级差异` : '',
    oldText: d.text_a || stripHtml(d.html_a || '') || '',
    newText: d.text_b || stripHtml(d.html_b || '') || '',
    top: rect.bottom + 6,
    left: Math.min(rect.left, window.innerWidth - 400),
  }
}

function closeTooltipOnOutside(e: MouseEvent) {
  if (!tooltip.value.visible) return
  const target = e.target as HTMLElement
  if (target.closest('.diff-tooltip') || target.closest('.cmp-inline')) return
  tooltip.value.visible = false
}

function handleReset() {
  result.value = null
  aiAnalysis.value = ''
  currentRecordId.value = ''
}

// ---- Export & Print ----
function buildMergedHtml(): string {
  if (!result.value) return ''
  return result.value.diffs
    .map(d => {
      if (d.type === 'equal') return d.html_a || ''
      if (d.type === 'delete') return ''
      if (d.type === 'insert') return d.html_b || ''
      if (d.type === 'replace') return d.html_b || ''
      if (d.type === 'format') return d.html_b || ''
      return d.html_b || ''
    })
    .join('')
}

function handleExportCompare() {
  const html = buildMergedHtml()
  if (!html) return
  exportHtmlAsDocx(html, '文档比对结果', docIdA.value || undefined)
}

function handlePrintCompare() {
  const html = buildMergedHtml()
  if (!html) return
  printGovDocument(html, '文档比对结果')
}

function changeTypeLabel(type: string): string {
  const map: Record<string, string> = {
    save: '保存',
    manual_save: '手动保存',
    auto_checkpoint: '自动版本',
    import: '导入',
    ai_generate: 'AI 生成',
    restore: '恢复',
    accept_changes: '接受修订',
    reject_changes: '拒绝修订',
    track_save: '修订稿',
    proofread: '校对',
    collab_save: '来源于协同办公',
    collab_import: '从原文档导入',
  }
  return map[type] || type
}

// ---- Lifecycle ----
onMounted(async () => {
  document.addEventListener('click', closeTooltipOnOutside, true)
  try {
    const res = await listDocuments()
    documents.value = res.data
  } catch {
    // ignore
  }
  loadHistory()

  const queryDocId = route.query.doc_id as string
  const queryVersionA = route.query.version_a as string
  const queryVersionB = route.query.version_b as string

  if (queryDocId && queryVersionA && queryVersionB) {
    compareMode.value = 'document'
    docIdA.value = queryDocId
    docIdB.value = queryDocId
    versionA.value = parseInt(queryVersionA)
    versionB.value = parseInt(queryVersionB)
    await loadVersionsA()
    await loadVersionsB()
    await handleCompare()
  }
})

onUnmounted(() => {
  stopTimer()
  document.removeEventListener('click', closeTooltipOnOutside, true)
})
</script>

<style scoped>
.compare-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--color-bg);
}

/* ========== Toolbar ========== */
.page-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-3) var(--space-5);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
  flex-shrink: 0;
}

.toolbar-left {
  display: flex;
  align-items: center;
}

.toolbar-left > * + * {
  margin-left: var(--space-3);
}

.page-title {
  font-size: var(--font-size-lg);
  font-weight: 600;
  color: var(--color-text-primary);
}

/* ========== History Bar ========== */
.history-bar {
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.history-bar-header {
  display: flex;
  align-items: center;
  padding: var(--space-2) var(--space-5);
  cursor: pointer;
  user-select: none;
}

.history-bar-header > * + * {
  margin-left: var(--space-2);
}

.history-bar-header:hover {
  background: var(--color-bg);
}

.history-bar-header-left {
  display: flex;
  align-items: center;
  color: var(--color-text-placeholder);
}

.history-bar-header-left > * + * {
  margin-left: 6px;
}

.history-bar-title {
  font-size: var(--font-size-sm);
  font-weight: 600;
  color: var(--color-text-secondary);
}

.history-bar-count {
  font-size: var(--font-size-xs);
  background: var(--color-bg);
  padding: 0 6px;
  border-radius: 10px;
  color: var(--color-text-placeholder);
}

.history-bar-toggle {
  margin-left: auto;
  color: var(--color-text-placeholder);
  font-size: 12px;
}

.history-bar-list {
  display: flex;
  padding: 0 var(--space-5) var(--space-2);
  overflow-x: auto;
}

.history-bar-list > * + * {
  margin-left: var(--space-2);
}

.history-bar-item {
  display: flex;
  align-items: center;
  padding: var(--space-1) var(--space-3);
  background: var(--color-bg);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  cursor: pointer;
  white-space: nowrap;
  flex-shrink: 0;
  transition: all var(--transition-fast);
}

.history-bar-item:hover {
  border-color: var(--color-primary);
}

.history-bar-item > * + * {
  margin-left: var(--space-2);
}

.history-bar-item.active {
  border-color: var(--color-primary);
  background: var(--color-primary-light);
}

.hbi-time {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

.hbi-summary {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.hbi-similarity {
  font-size: var(--font-size-xs);
  font-weight: 700;
  color: var(--color-primary);
}

.hbi-delete {
  color: var(--color-text-placeholder);
  opacity: 0;
  transition: opacity var(--transition-fast);
  padding: 0 2px;
}

.history-bar-item:hover .hbi-delete {
  opacity: 1;
}

.history-bar-empty {
  padding: var(--space-2) var(--space-5) var(--space-3);
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

/* ========== Two Panel Body ========== */
.compare-body {
  flex: 1;
  display: flex;
  min-height: 0;
  overflow: hidden;
}

.compare-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  background: var(--color-surface);
}

.compare-panel:first-child {
  border-right: 1px solid var(--color-border-light);
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--color-border-light);
  background: var(--color-surface-subtle);
  flex-shrink: 0;
}

.panel-header > * + * {
  margin-left: var(--space-3);
}

.panel-header-left {
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
}

.panel-header-left > * + * {
  margin-left: var(--space-2);
}

.panel-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.panel-hint {
  font-weight: 400;
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

.panel-meta {
  font-size: 13px;
  color: var(--color-text-secondary);
}

.panel-content {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  background: var(--color-bg);
}

.panel-content :deep(.gov-editor-wrapper) {
  height: 100%;
}

.panel-content :deep(.gov-editor-scroll) {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.panel-content :deep(.gov-editor-page) {
  margin: 0;
  min-height: 100%;
  flex: 1;
  border-radius: 0;
  width: 100%;
}

/* ---- Empty State (matches ProofreadPage) ---- */
.doc-empty {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  padding: var(--space-6);
}

/* ---- Document Paper (matches ProofreadPage) ---- */
.doc-paper-wrapper {
  display: flex;
  justify-content: center;
  padding: var(--space-4) 0;
}

.doc-paper-content {
  overflow-wrap: break-word;
  word-break: break-word;
}

.doc-paper-content :deep(table) {
  max-width: 100%;
  table-layout: fixed;
  overflow-wrap: break-word;
  word-break: break-all;
}

.doc-paper-content :deep(img) {
  max-width: 100%;
  height: auto;
}

.doc-paper-content :deep(p),
.doc-paper-content :deep(h1),
.doc-paper-content :deep(h2),
.doc-paper-content :deep(h3),
.doc-paper-content :deep(h4),
.doc-paper-content :deep(h5),
.doc-paper-content :deep(h6) {
  margin: 0 0 0.5em;
}

/* ---- Stats Cards (matches ProofreadPage style) ---- */
.stats-strip {
  display: flex;
  padding: var(--space-3) var(--space-4);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.stats-strip > * + * {
  margin-left: var(--space-2);
}

/* ---- Action Bar ---- */
.action-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-2) var(--space-4);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.action-bar-left {
  display: flex;
  align-items: center;
}

.action-bar-left > * + * {
  margin-left: var(--space-2);
}

.action-bar-right {
  display: flex;
  align-items: center;
}

.action-bar-right > * + * {
  margin-left: var(--space-2);
}

.action-bar-hint {
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-left: var(--space-2);
}

/* ---- Loading ---- */
.panel-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: var(--color-text-placeholder);
}

.loading-animation {
  display: flex;
  margin-bottom: var(--space-4);
}

.loading-animation > * + * {
  margin-left: 8px;
}

.pulse-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--color-primary);
  animation: pulse 1.4s ease-in-out infinite;
}

.pulse-dot:nth-child(2) {
  animation-delay: 0.2s;
}
.pulse-dot:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 0.3;
    transform: scale(0.8);
  }
  50% {
    opacity: 1;
    transform: scale(1.1);
  }
}

.panel-loading p {
  margin: 0 0 var(--space-2);
  font-size: 17px;
  color: var(--color-text-secondary);
}

.loading-timer {
  font-size: 14px;
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  padding: 2px 10px;
  border-radius: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--color-text-secondary);
}

/* ---- Streaming Bar ---- */
.streaming-bar {
  display: flex;
  align-items: center;
  padding: var(--space-2) var(--space-5);
  background: var(--color-primary-light);
  font-size: 14px;
  color: var(--color-primary);
  flex-shrink: 0;
}

.streaming-bar > * + * {
  margin-left: 6px;
}

.pulse-dot-sm {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-primary);
  animation: pulse 1.4s ease-in-out infinite;
}

.streaming-timer {
  margin-left: auto;
  font-variant-numeric: tabular-nums;
  font-size: 13px;
}

/* ---- Footer ---- */
.compare-footer {
  display: flex;
  justify-content: center;
  padding: var(--space-4) var(--space-5);
  background: var(--color-surface);
  border-top: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

/* ========== Inline Diff Styles ========== */
:deep(.cmp-inline) {
  position: relative;
  cursor: pointer;
  border-radius: 2px;
  transition: all var(--transition-fast);
}

:deep(.cmp-inline:hover) {
  outline: 2px solid var(--color-primary);
  outline-offset: 2px;
  z-index: 1;
}

:deep(.cmp-del) {
  background: var(--color-diff-delete-bg);
  text-decoration: line-through;
  text-decoration-color: rgba(180, 40, 40, 0.6);
  color: var(--color-diff-delete);
  border-left: 3px solid var(--color-error);
  padding: 3px 6px;
  border-radius: 0 3px 3px 0;
  display: inline-block;
  margin: 2px 0;
}

:deep(.cmp-ins) {
  background: var(--color-diff-insert-bg);
  color: var(--color-diff-insert);
  border-left: 3px solid var(--color-success);
  padding: 3px 6px;
  border-radius: 0 3px 3px 0;
  display: inline-block;
  margin: 2px 0;
}

:deep(.cmp-replace) {
  background: var(--color-diff-replace-bg);
  border-left: 3px solid var(--color-warning);
  padding: 3px 6px;
  border-radius: 0 3px 3px 0;
  display: inline-block;
  margin: 2px 0;
}

:deep(.cmp-format) {
  background: var(--color-diff-format-bg);
  border-left: 3px solid var(--color-diff-format);
  padding: 3px 6px;
  border-radius: 0 3px 3px 0;
  display: inline-block;
  margin: 2px 0;
}

:deep(.cmp-char-del) {
  color: var(--color-diff-delete);
  text-decoration: line-through;
  background: #f4c4c7;
  padding: 1px 3px;
  border-radius: 2px;
}

:deep(.cmp-char-ins) {
  color: var(--color-diff-insert);
  text-decoration: none;
  background: #c5ecd2;
  padding: 1px 3px;
  border-radius: 2px;
}

:deep(.cmp-fmt-badge) {
  display: inline-block;
  font-size: 12px;
  font-weight: 600;
  background: var(--color-diff-format-bg);
  color: var(--color-diff-format);
  padding: 1px 8px;
  border-radius: 3px;
  margin-right: 6px;
  vertical-align: middle;
  font-family: system-ui, sans-serif;
}

/* ========== AI Analysis Bar ========== */
.ai-analysis-bar {
  flex-shrink: 0;
  padding: var(--space-3) var(--space-5);
  background: var(--color-surface);
  border-top: 1px solid var(--color-border-light);
}

.ai-analysis-inner {
  background: var(--color-surface-subtle);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  padding: var(--space-4) var(--space-5);
}

.ai-analysis-header {
  display: flex;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.ai-analysis-header > * + * {
  margin-left: 6px;
}

.ai-analysis-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.8;
  color: var(--color-text-secondary);
}

/* ========== Diff Tooltip ========== */
.diff-tooltip {
  position: fixed;
  z-index: 9999;
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  padding: var(--space-4);
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.15);
  min-width: 260px;
  max-width: 420px;
}

.diff-tooltip-header {
  display: flex;
  align-items: center;
  margin-bottom: var(--space-3);
}

.diff-tooltip-header > * + * {
  margin-left: var(--space-2);
}

.diff-tooltip-close {
  margin-left: auto;
  color: var(--color-text-secondary);
}

.diff-tooltip-reason {
  font-size: 13px;
  color: var(--color-text-secondary);
  line-height: 1.5;
  margin-bottom: var(--space-2);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--color-border-light);
}

.diff-tooltip-diff {
  display: flex;
  align-items: center;
  font-size: 14px;
  margin-bottom: var(--space-3);
  flex-wrap: wrap;
}

.diff-tooltip-diff > * + * {
  margin-left: var(--space-2);
}

.diff-tooltip-del {
  color: var(--color-diff-delete);
  text-decoration: line-through;
  font-weight: 500;
}

.diff-tooltip-arrow {
  color: var(--color-text-secondary);
  font-weight: 600;
}

.diff-tooltip-ins {
  color: var(--color-diff-insert);
  font-weight: 600;
}
</style>
