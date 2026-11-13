<template>
  <div class="proofread-page app-page">
    <!-- Left Panel: Document Preview -->
    <div class="proofread-left">
      <div class="panel-header">
        <div class="panel-header-left">
          <span class="panel-title">{{ isProofreadDone ? '已校对文档' : selectedDocTitle || '待校对文档' }}</span>
          <span class="char-count">{{ charCount }} 字</span>
        </div>
        <div class="panel-actions">
          <el-radio-group v-if="hasAnnotations && !isReadonly" v-model="previewMode">
            <el-radio-button value="annotated">校对标注</el-radio-button>
            <el-radio-button value="original">原文</el-radio-button>
          </el-radio-group>
          <el-button v-if="!isProofreadDone" @click="showDocPicker = true">
            <el-icon><FolderOpened /></el-icon>
            <span>选择文档</span>
          </el-button>
        </div>
      </div>

      <!-- Document preview -->
      <div class="doc-preview-area" ref="previewAreaRef">
        <div v-if="!contentHtml" class="doc-empty">
          <BaseEmptyState :title="isProofreadDone ? '已校对文档' : '选择文档开始校对'" description="从已创建的文档中选择一篇，AI 将自动进行全文校对并标注问题" :icon="Document">
            <el-button v-if="!isProofreadDone" type="primary" size="large" @click="showDocPicker = true">
              <el-icon><FolderOpened /></el-icon>
              <span>选择文档</span>
            </el-button>
          </BaseEmptyState>
        </div>
        <div v-else class="doc-preview-scroll">
          <DocPaper>
            <div class="doc-paper-content gov-doc-content" v-html="displayHtml" @click="handleDocClick" />
          </DocPaper>
        </div>
      </div>

      <!-- Tooltip: rendered at preview-area level so it doesn't scroll with paper -->
      <Teleport to="body">
        <div v-if="tooltip.visible" class="pf-tooltip" :style="tooltipStyle" @click.stop>
          <div class="pf-tooltip-header">
            <el-tag size="small" effect="plain">{{ tooltip.type }}</el-tag>
            <el-tag :type="tooltip.severityType" size="small" effect="plain">{{ tooltip.severityLabel }}</el-tag>
            <el-button text size="small" class="pf-tooltip-close" @click="tooltip.visible = false">
              <el-icon><Close /></el-icon>
            </el-button>
          </div>
          <div class="pf-tooltip-body" v-if="tooltip.reason">{{ tooltip.reason }}</div>
          <div class="pf-tooltip-diff">
            <span class="pf-tooltip-del">{{ tooltip.original }}</span>
            <span class="pf-tooltip-arrow">→</span>
            <span class="pf-tooltip-ins">{{ tooltip.suggestion }}</span>
          </div>
          <div v-if="!isReadonly" class="pf-tooltip-actions">
            <el-button type="primary" size="small" @click="handleAcceptMark(tooltip.idx)">采纳修改</el-button>
            <el-button size="small" @click="handleIgnoreMark(tooltip.idx)">忽略</el-button>
          </div>
        </div>
      </Teleport>

      <div class="input-footer">
        <!-- Initial: scope + start button -->
        <template v-if="!hasAnnotations && !isProofreadDone">
          <div v-if="correctionAvailable" class="scope-group">
            <span class="scope-label">校对模型</span>
            <el-radio-group v-model="proofreadModel">
              <el-radio-button value="basic">通用模型</el-radio-button>
              <el-radio-button value="professional">专业模型</el-radio-button>
            </el-radio-group>
          </div>
          <div v-if="proofreadModel === 'basic'" class="scope-group">
            <span class="scope-label">校对范围</span>
            <el-radio-group v-model="proofreadScope">
              <el-radio-button value="all">全部</el-radio-button>
              <el-radio-button value="grammar">语法用词</el-radio-button>
              <el-radio-button v-if="isGovDoc" value="format">公文格式</el-radio-button>
              <el-radio-button value="logic">逻辑连贯</el-radio-button>
            </el-radio-group>
          </div>
          <el-button type="primary" size="large" :loading="checking" :disabled="!contentHtml.replace(/<[^>]+>/g, '').trim()" @click="handleCheck">
            <el-icon v-if="!checking"><EditPen /></el-icon>
            <span>{{ checking ? '校对中...' : '开始校对' }}</span>
          </el-button>
        </template>

        <!-- Proofread done: save button (green) + back -->
        <template v-else-if="hasAnnotations && !isProofreadDone">
          <div class="scope-group">
            <span class="save-hint" v-if="pendingCount > 0">还有 {{ pendingCount }} 项待处理</span>
            <span class="save-hint done" v-else>全部处理完毕</span>
          </div>
          <el-button size="large" @click="handleAbandon">
            <el-icon v-if="!saving"><ArrowLeft /></el-icon>
            <span>返回</span>
          </el-button>
          <el-button type="success" size="large" :loading="saving" :disabled="pendingCount > 0" @click="handleSaveDoc">
            <el-icon v-if="!saving"><Check /></el-icon>
            <span>{{ saving ? '保存中...' : '保存文档' }}</span>
          </el-button>
        </template>

        <!-- Saved / from history: back button -->
        <template v-else>
          <div class="scope-group">
            <span class="save-hint done">校对结果已保存</span>
          </div>
          <el-button size="large" @click="resetPage">
            <el-icon><ArrowLeft /></el-icon><span>返回</span>
          </el-button>
        </template>
      </div>

      <!-- History -->
      <div class="history-section" :class="{ 'has-items': historyList.length > 0 }">
        <div class="history-header" @click="historyExpanded = !historyExpanded">
          <div class="history-header-left">
            <el-icon :size="14"><Clock /></el-icon>
            <span class="history-title">历史记录</span>
          </div>
          <span v-if="historyList.length" class="history-count">{{ historyList.length }}</span>
          <el-icon class="history-toggle"><ArrowUp v-if="historyExpanded" /><ArrowDown v-else /></el-icon>
        </div>
        <div v-if="historyExpanded" class="history-list">
          <div v-for="item in historyList" :key="item.id" class="history-item" @click="restoreHistory(item)">
            <div class="history-item-top">
              <span class="history-time">{{ formatHistoryTime(item.created_at) }}</span>
              <el-tag size="small" effect="plain" :type="item.op_type === 'proofread_correct' ? 'warning' : 'info'">{{ item.op_type === 'proofread_correct' ? '专业模型' : '通用模型' }}</el-tag>
              <el-button text size="small" class="history-delete" @click.stop="handleDeleteHistory(item.id)">
                <el-icon><Delete /></el-icon>
              </el-button>
            </div>
            <div class="history-summary">{{ stripHtml(item.input_summary || '').slice(0, 60) }}</div>
            <div class="history-meta">
              <span v-if="item.metadata_?.result?.issues">{{ item.metadata_.result.issues.length }} 个问题</span>
            </div>
          </div>
          <div v-if="!historyList.length" class="history-empty">暂无记录</div>
        </div>
      </div>
    </div>

    <!-- Right Panel: Results -->
    <div class="proofread-right">
      <!-- State 1: Empty -->
      <div v-if="!rawResult && !checking && !parsedResult" class="result-empty">
        <div class="result-empty-inner">
          <div class="result-empty-icon">
            <el-icon :size="48"><EditPen /></el-icon>
          </div>
          <h3 class="result-empty-title">文档校对</h3>
          <p class="result-empty-desc">{{ proofreadModel === 'professional' ? '专业模型专注错别字检测，速度快、精度高' : 'AI 将自动检查错别字、语法、格式和逻辑问题' }}</p>
          <div v-if="historyList.length" class="result-empty-history-hint">
            <el-icon :size="14"><Clock /></el-icon>
            <span>有 {{ historyList.length }} 条历史记录，可在左下角查看</span>
          </div>
        </div>
      </div>

      <!-- State 2: Loading (no result yet) -->
      <div v-else-if="checking && !parsedResult" class="result-loading">
        <div class="loading-animation">
          <span class="pulse-dot"></span>
          <span class="pulse-dot"></span>
          <span class="pulse-dot"></span>
        </div>
        <p>{{ proofreadModel === 'professional' ? '专业模型正在纠错' : 'AI 正在校对' }}</p>
        <span class="loading-timer">{{ elapsedSeconds }}s</span>
      </div>

      <!-- State 3: Streaming / Results available -->
      <template v-else-if="parsedResult">
        <!-- Streaming indicator bar -->
        <div v-if="checking" class="result-streaming-bar">
          <span class="pulse-dot-sm"></span>
          <span>正在接收结果...</span>
          <span class="loading-timer-sm">{{ elapsedSeconds }}s</span>
        </div>

        <div class="result-toolbar">
          <span class="result-label">
            {{ checking ? '实时解析中...' : '校对完成' }}
            <span v-if="!checking" class="timer-inline">{{ elapsedSeconds }}s</span>
            <span v-if="tokenUsage && !checking" class="token-inline"> · {{ tokenUsage.total_tokens }} tokens </span>
            <span v-if="!tokenUsage && !checking && modelName" class="token-inline"> · {{ modelName }} </span>
          </span>
          <div v-if="!checking" class="result-actions">
            <el-button size="small" @click="handleCopyReport">复制报告</el-button>
            <el-button size="small" @click="handleExportReport">导出报告</el-button>
            <el-button size="small" @click="handlePrint">打印</el-button>
          </div>
        </div>

        <div class="stats-row">
          <BaseStatCard :value="scoreLabel" label="总体评价" :tone="scoreTone" />
          <BaseStatCard :value="parsedResult.issues.length" label="问题数量" />
          <BaseStatCard :value="`${adoptedCount}/${parsedResult.issues.length}`" label="已采纳" tone="success" />
        </div>

        <div class="summary-card">
          <div class="summary-header">
            <el-icon><InfoFilled /></el-icon>
            <span>总体评价</span>
          </div>
          <p>{{ parsedResult.summary }}</p>
        </div>

        <div v-if="!parsedResult.issues.length" class="no-issues">
          <el-icon :size="40" color="var(--color-success)"><CircleCheck /></el-icon>
          <p>未发现问题，文档质量良好</p>
        </div>

        <template v-else>
          <div v-if="!isReadonly" class="batch-actions">
            <el-button type="primary" size="small" @click="handleAdoptAll" :disabled="pendingCount === 0">全部采纳</el-button>
            <el-button size="small" @click="handleIgnoreAll" :disabled="pendingCount === 0">全部忽略</el-button>
            <el-button size="small" @click="handleCopyAllSuggestions">复制全部建议</el-button>
          </div>

          <div class="filter-tabs">
            <span class="filter-tab" :class="{ active: issueFilter === 'all' }" @click="issueFilter = 'all'">全部 ({{ parsedResult.issues.length }})</span>
            <span class="filter-tab" :class="{ active: issueFilter === 'pending' }" @click="issueFilter = 'pending'">待处理 ({{ pendingCount }})</span>
            <span class="filter-tab" :class="{ active: issueFilter === 'adopted' }" @click="issueFilter = 'adopted'">已采纳 ({{ adoptedCount }})</span>
          </div>

          <div class="issues-section">
            <div
              v-for="(issue, i) in filteredIssues"
              :key="i"
              class="issue-card"
              :class="{
                'severity-high': normalizeSeverityKey(issue.severity) === 'high',
                'severity-medium': normalizeSeverityKey(issue.severity) === 'medium',
                'severity-low': normalizeSeverityKey(issue.severity) === 'low',
                'is-adopted': issue._status === 'adopted',
                'is-ignored': issue._status === 'ignored',
                'is-unmatched': !issue._matched,
              }"
              @click="scrollToIssue(issue)"
            >
              <div class="issue-top">
                <span class="issue-seq">{{ getIssueIndex(issue) }}</span>
                <el-tag :type="severityTagType(issue.severity)" size="small" effect="plain">{{ normalizeSeverity(issue.severity) }}</el-tag>
                <el-tag type="info" size="small" effect="plain">{{ issue.type }}</el-tag>
                <span v-if="!issue._matched && issue._status === 'pending'" class="issue-unmatched-badge">未定位</span>
                <span class="issue-pos">{{ issue.position }}</span>
              </div>
              <div class="issue-detail">
                <div class="issue-original">
                  <span class="detail-label">原文</span>
                  <span class="original-text">{{ issue.original }}</span>
                </div>
                <div class="issue-suggestion">
                  <span class="detail-label">建议</span>
                  <span class="suggestion-text">{{ issue.suggestion }}</span>
                </div>
                <div v-if="issue.reason" class="issue-reason">
                  <span class="detail-label">原因</span>
                  <span class="reason-text">{{ issue.reason }}</span>
                </div>
              </div>
              <div class="issue-actions">
                <template v-if="issue._status === 'pending' && !isReadonly">
                  <el-button type="primary" size="small" @click.stop="handleAdopt(issue)">采纳</el-button>
                  <el-button size="small" @click.stop="handleIgnore(issue)">忽略</el-button>
                </template>
                <el-tag v-else-if="issue._status === 'adopted'" type="success" size="small" effect="plain">已采纳</el-tag>
                <el-tag v-else-if="issue._status === 'ignored'" type="info" size="small" effect="plain">已忽略</el-tag>
                <el-button v-if="issue._status !== 'pending'" size="small" @click.stop="handleCopySuggestion(issue)">复制</el-button>
              </div>
            </div>
          </div>
        </template>
      </template>

      <!-- Fallback: raw unparsed result -->
      <div v-else-if="rawResult && !parsedResult && !checking" class="raw-result">
        <div class="raw-header">原始返回（无法解析为结构化数据）</div>
        <pre>{{ rawResult }}</pre>
      </div>
    </div>

    <!-- Document Picker Dialog -->
    <DocPickerDialog v-model="showDocPicker" :documents="documents" @pick="selectDocument" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { FolderOpened, Delete, EditPen, CircleCheck, InfoFilled, Document, ArrowUp, ArrowDown, ArrowLeft, Close, Check, Clock } from '@element-plus/icons-vue'
import { proofreadStream, proofreadCorrect, getCorrectionStatus, type ProofreadIssue, type ProofreadResult, type TokenUsage } from '../../api/modules/proofread'
import { listDocuments, saveContent, type DocumentItem } from '../../api/modules/document'
import { isGovDocType } from '@zhishu/editor/utils/docTypes'
import DocPickerDialog from '../../components/DocPickerDialog.vue'
import { listOperations, deleteOperation, updateOperationMetadata, type OperationRecord } from '../../api/modules/operations'
import { exportHtmlAsDocx } from '../../utils/exportUtils'
import { printGovDocument } from '@zhishu/editor/utils/printUtils'
import { annotateHtml } from '../../utils/proofreadAnnotate'
import { copyTextToClipboard } from '../../utils/clipboard'
import BaseEmptyState from '@zhishu/editor/ui/BaseEmptyState.vue'
import BaseStatCard from '../../components/base/BaseStatCard.vue'
import DocPaper from '@zhishu/editor/ui/DocPaper.vue'

// ---- State ----
const router = useRouter()
const contentHtml = ref('')
const selectedDocId = ref('')
const selectedDocTitle = ref('')
const selectedDocType = ref<string | null>(null)
// 文体包：公文格式（GB/T 9704）校对仅公文文体提供
const isGovDoc = computed(() => isGovDocType(selectedDocType.value))
const checking = ref(false)
const rawResult = ref('')
const elapsedSeconds = ref(0)
const proofreadScope = ref('all')
const proofreadModel = ref<'basic' | 'professional'>('basic')
const correctionAvailable = ref(false)
const saving = ref(false)
const previewMode = ref<'annotated' | 'original'>('annotated')
const issueFilter = ref<'all' | 'pending' | 'adopted'>('all')
const previewAreaRef = ref<HTMLElement | null>(null)
const proofreadSaved = ref(false)
const currentRecordId = ref('')
const tokenUsage = ref<TokenUsage | null>(null)
const modelName = ref('')

let timerHandle: ReturnType<typeof setInterval> | null = null

const showDocPicker = ref(false)
const documents = ref<DocumentItem[]>([])
const historyList = ref<OperationRecord[]>([])
const historyExpanded = ref(true)

const tooltip = ref({
  visible: false,
  idx: -1,
  type: '',
  severity: '',
  severityLabel: '',
  severityType: 'info' as 'danger' | 'warning' | 'info',
  reason: '',
  original: '',
  suggestion: '',
  top: 0,
  left: 0,
})

// ---- Computed ----
const charCount = computed(() => contentHtml.value.replace(/<[^>]+>/g, '').replace(/\s+/g, '').length)

const parsedResult = ref<ProofreadResult | null>(null)

function tryParseResult() {
  if (!rawResult.value) {
    parsedResult.value = null
    return
  }
  try {
    const codeBlockMatch = rawResult.value.match(/```(?:json)?\s*([\s\S]*?)```/)
    if (codeBlockMatch) {
      parsedResult.value = JSON.parse(codeBlockMatch[1].trim())
      return
    }
    const jsonMatch = rawResult.value.match(/\{[\s\S]*\}/)
    if (jsonMatch) {
      parsedResult.value = JSON.parse(jsonMatch[0])
      return
    }
  } catch {
    /* not complete yet */
  }
}

watch(rawResult, () => tryParseResult())

const hasAnnotations = computed(() => {
  return !!parsedResult.value?.issues?.length
})

const isProofreadDone = computed(() => proofreadSaved.value)

const isReadonly = computed(() => proofreadSaved.value)

const annotatedResult = computed(() => {
  if (!parsedResult.value || !contentHtml.value) {
    return { annotatedHtml: contentHtml.value, matched: [] as ProofreadIssue[], unmatched: [] as ProofreadIssue[] }
  }
  return annotateHtml(contentHtml.value, parsedResult.value.issues)
})

const displayHtml = computed(() => {
  if (!hasAnnotations.value || previewMode.value === 'original') return contentHtml.value
  return annotatedResult.value.annotatedHtml
})

const adoptedCount = computed(() => {
  if (!parsedResult.value) return 0
  return parsedResult.value.issues.filter(i => i._status === 'adopted').length
})

const pendingCount = computed(() => {
  if (!parsedResult.value) return 0
  return parsedResult.value.issues.filter(i => i._status === 'pending').length
})

const filteredIssues = computed(() => {
  if (!parsedResult.value) return []
  if (issueFilter.value === 'pending') return parsedResult.value.issues.filter(i => i._status === 'pending')
  if (issueFilter.value === 'adopted') return parsedResult.value.issues.filter(i => i._status === 'adopted')
  return parsedResult.value.issues
})

const scoreLabel = computed(() => {
  if (!parsedResult.value) return '-'
  const issues = parsedResult.value.issues
  if (!issues.length) return '堪比范文'
  const highCount = issues.filter(i => normalizeSeverityKey(i.severity) === 'high').length
  const mediumCount = issues.filter(i => normalizeSeverityKey(i.severity) === 'medium').length
  const lowCount = issues.filter(i => normalizeSeverityKey(i.severity) === 'low').length
  const penalty = highCount * 3 + mediumCount * 2 + lowCount
  if (penalty >= 10) return '较多错误'
  if (penalty >= 5) return '有待改进'
  return '整体良好'
})

const scoreClass = computed(() => {
  if (!parsedResult.value) return ''
  const issues = parsedResult.value.issues
  if (!issues.length) return 'score-excellent'
  const highCount = issues.filter(i => normalizeSeverityKey(i.severity) === 'high').length
  const mediumCount = issues.filter(i => normalizeSeverityKey(i.severity) === 'medium').length
  const lowCount = issues.filter(i => normalizeSeverityKey(i.severity) === 'low').length
  const penalty = highCount * 3 + mediumCount * 2 + lowCount
  if (penalty >= 10) return 'score-poor'
  if (penalty >= 5) return 'score-fair'
  return 'score-good'
})

const scoreTone = computed<'primary' | 'success' | 'warning' | 'danger'>(() => {
  if (scoreClass.value === 'score-excellent') return 'success'
  if (scoreClass.value === 'score-poor') return 'danger'
  if (scoreClass.value === 'score-fair') return 'warning'
  return 'primary'
})

const tooltipStyle = computed(() => ({
  top: `${tooltip.value.top}px`,
  left: `${tooltip.value.left}px`,
}))

// ---- Helpers ----
function stripHtml(html: string): string {
  return html
    .replace(/<[^>]+>/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function normalizeSeverityKey(s: string): 'high' | 'medium' | 'low' {
  if (s === '高' || s === 'high') return 'high'
  if (s === '中' || s === 'medium') return 'medium'
  return 'low'
}

function normalizeSeverity(s: string): string {
  const key = normalizeSeverityKey(s)
  if (key === 'high') return '严重'
  if (key === 'medium') return '一般'
  return '轻微'
}

function severityTagType(s: string): 'danger' | 'warning' | 'info' {
  const key = normalizeSeverityKey(s)
  if (key === 'high') return 'danger'
  if (key === 'medium') return 'warning'
  return 'info'
}

function getIssueIndex(issue: ProofreadIssue): number {
  if (!parsedResult.value) return 0
  return parsedResult.value.issues.indexOf(issue) + 1
}

function parseSSEChunk(chunk: string): string {
  let result = ''
  const lines = chunk.split('\n')
  for (const line of lines) {
    if (!line) continue
    if (line.startsWith('data: ')) {
      if (line === 'data: [DONE]') continue
      const payload = line.slice(6)
      try {
        const parsed = JSON.parse(payload)
        // Capture usage event
        if (parsed.type === 'usage' && parsed.usage) {
          tokenUsage.value = parsed.usage
          if (parsed.model) modelName.value = parsed.model
          continue
        }
        if (parsed.type === 'record_id' && parsed.record_id) {
          currentRecordId.value = parsed.record_id
          continue
        }
        const c = parsed.choices?.[0]?.delta?.content ?? ''
        if (c) result += c
      } catch {
        // 残留 JSON（如被截断的 usage 事件）不属于正文，一律丢弃。
        if (/^\s*\{/.test(payload)) continue
        result += payload
      }
    } else {
      try {
        const c = JSON.parse(line)?.choices?.[0]?.delta?.content ?? ''
        if (c) result += c
      } catch {
        if (/^\s*\{/.test(line)) continue
        result += line
      }
    }
  }
  return result
}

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

// ---- Document Selection ----
function selectDocument(doc: DocumentItem) {
  if (doc.content_html) {
    contentHtml.value = doc.content_html
    selectedDocId.value = doc.id
    selectedDocTitle.value = doc.title
    selectedDocType.value = doc.doc_type || null
    if (proofreadScope.value === 'format' && !isGovDocType(doc.doc_type)) proofreadScope.value = 'all'
  } else {
    ElMessage.info('该公文暂无内容')
    return
  }
  showDocPicker.value = false
  rawResult.value = ''
  parsedResult.value = null
  proofreadSaved.value = false
  currentRecordId.value = ''
  tokenUsage.value = null
  modelName.value = ''
  issueFilter.value = 'all'
  tooltip.value.visible = false
  previewMode.value = 'annotated'
}

// ---- Proofread ----
async function handleCheck() {
  const plainText = stripHtml(contentHtml.value)
  if (!plainText || checking.value) return
  if (!selectedDocId.value) {
    ElMessage.warning('请先选择一篇公文')
    return
  }

  if (proofreadModel.value === 'professional') {
    await handleCheckProfessional(plainText)
  } else {
    await handleCheckBasic(plainText)
  }
}

async function handleCheckBasic(plainText: string) {
  checking.value = true
  rawResult.value = ''
  tokenUsage.value = null
  modelName.value = ''
  currentRecordId.value = ''
  proofreadSaved.value = false
  previewMode.value = 'original'
  tooltip.value.visible = false
  startTimer()

  try {
    const response = await proofreadStream(plainText, proofreadScope.value, undefined, selectedDocId.value)
    if (!response.ok) {
      const errText = await response.text().catch(() => '')
      ElMessage.error(response.status === 401 ? '登录已过期，请重新登录' : errText || `请求失败 (${response.status})`)
      return
    }
    const reader = response.body?.getReader()
    const decoder = new TextDecoder()
    if (!reader) return
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      // SSE 事件行可能被网络 chunk 截断，缓冲到完整行再解析，
      // 避免截半的 usage 等 JSON 事件被当作校对结果拼入正文。
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      const parsed = parseSSEChunk(lines.join('\n'))
      if (parsed) rawResult.value += parsed
    }
    // flush：流结束时若服务端最后一行未以 \n 结尾，补处理残留行。
    // 先 decoder.decode() 无参 flush，把 chunk 边界截断的多字节字符补全。
    buffer += decoder.decode()
    if (buffer.trim()) {
      const parsed = parseSSEChunk(buffer)
      if (parsed) rawResult.value += parsed
    }

    if (rawResult.value && parsedResult.value) {
      loadHistory()
      previewMode.value = 'annotated'
    }
  } catch {
    rawResult.value = ''
    ElMessage.error('校对失败，请检查网络或 AI 服务')
  } finally {
    stopTimer()
    checking.value = false
  }
}

async function handleCheckProfessional(plainText: string) {
  checking.value = true
  rawResult.value = ''
  tokenUsage.value = null
  modelName.value = 'macbert4mdcspell_v3'
  currentRecordId.value = ''
  proofreadSaved.value = false
  previewMode.value = 'original'
  tooltip.value.visible = false
  startTimer()

  try {
    const result = await proofreadCorrect(plainText, selectedDocId.value)
    const { record_id, ...proofResult } = result
    parsedResult.value = proofResult
    if (record_id) {
      currentRecordId.value = record_id
    }

    if (parsedResult.value) {
      loadHistory()
      previewMode.value = 'annotated'
    }
  } catch (e: any) {
    ElMessage.error(e.message || '校对失败，请检查纠错服务是否可用')
  } finally {
    stopTimer()
    checking.value = false
  }
}

// ---- Tooltip ----
function handleDocClick(e: MouseEvent) {
  const target = (e.target as HTMLElement).closest('.pf-mark') as HTMLElement | null
  if (!target) {
    tooltip.value.visible = false
    return
  }
  const idx = Number(target.dataset.idx)
  if (isNaN(idx) || !parsedResult.value) return

  const issue = parsedResult.value.issues[idx]
  if (!issue || issue._status !== 'pending') {
    tooltip.value.visible = false
    return
  }

  const rect = target.getBoundingClientRect()
  tooltip.value = {
    visible: true,
    idx,
    type: issue.type,
    severity: issue.severity,
    severityLabel: normalizeSeverity(issue.severity),
    severityType: severityTagType(issue.severity),
    reason: issue.reason || '',
    original: issue.original,
    suggestion: issue.suggestion,
    top: rect.bottom + 6,
    left: Math.min(rect.left, window.innerWidth - 340),
  }
}

function closeTooltipOnOutside(e: MouseEvent) {
  if (!tooltip.value.visible) return
  const target = e.target as HTMLElement
  if (target.closest('.pf-tooltip') || target.closest('.pf-mark')) return
  tooltip.value.visible = false
}

function handleAcceptMark(idx: number) {
  if (!parsedResult.value) return
  const issue = parsedResult.value.issues[idx]
  if (!issue) return

  const original = issue.original.trim()
  const suggestion = issue.suggestion.trim()
  if (original && suggestion) {
    const newHtml = contentHtml.value.replace(original, suggestion)
    if (newHtml !== contentHtml.value) contentHtml.value = newHtml
  }
  issue._status = 'adopted'
  issue._matched = false
  tooltip.value.visible = false
}

function handleIgnoreMark(idx: number) {
  if (!parsedResult.value) return
  const issue = parsedResult.value.issues[idx]
  if (!issue) return

  issue._status = 'ignored'
  issue._matched = false
  tooltip.value.visible = false
}

// ---- Adopt / Ignore from sidebar ----
function handleAdopt(issue: ProofreadIssue) {
  if (!issue.original || !issue.suggestion) return
  const original = issue.original.trim()
  const suggestion = issue.suggestion.trim()
  if (original && suggestion) {
    const newHtml = contentHtml.value.replace(original, suggestion)
    if (newHtml !== contentHtml.value) contentHtml.value = newHtml
  }
  issue._status = 'adopted'
  issue._matched = false
}

function handleIgnore(issue: ProofreadIssue) {
  issue._status = 'ignored'
  issue._matched = false
}

function handleAdoptAll() {
  if (!parsedResult.value) return
  let count = 0
  for (let i = 0; i < parsedResult.value.issues.length; i++) {
    const issue = parsedResult.value.issues[i]
    if (issue._status !== 'pending' || !issue.original || !issue.suggestion) continue
    const original = issue.original.trim()
    const suggestion = issue.suggestion.trim()
    if (original && suggestion) {
      const newHtml = contentHtml.value.replace(original, suggestion)
      if (newHtml !== contentHtml.value) contentHtml.value = newHtml
    }
    issue._status = 'adopted'
    issue._matched = false
    count++
  }
  if (count > 0) ElMessage.success(`已采纳 ${count} 条建议`)
  else ElMessage.info('没有可采纳的建议')
}

function handleIgnoreAll() {
  if (!parsedResult.value) return
  let count = 0
  for (let i = 0; i < parsedResult.value.issues.length; i++) {
    const issue = parsedResult.value.issues[i]
    if (issue._status !== 'pending') continue
    issue._status = 'ignored'
    issue._matched = false
    count++
  }
  if (count > 0) ElMessage.info(`已忽略 ${count} 条建议`)
}

async function handleSaveDoc() {
  if (!selectedDocId.value) {
    ElMessage.warning('未关联文档，请重新选择公文')
    showDocPicker.value = true
    return
  }
  saving.value = true
  try {
    await saveContent(selectedDocId.value, contentHtml.value, 'proofread')
    proofreadSaved.value = true
    if (currentRecordId.value) {
      updateOperationMetadata(currentRecordId.value, { saved: true }).catch(() => {})
    }
    ElMessage.success('已保存为新版本')
    loadHistory()
  } catch {
    ElMessage.error('保存到文档失败')
  } finally {
    saving.value = false
  }
}

function resetPage() {
  if (selectedDocId.value && proofreadSaved.value) {
    router.push(`/editor/${selectedDocId.value}`)
    return
  }
  contentHtml.value = ''
  selectedDocId.value = ''
  selectedDocTitle.value = ''
  rawResult.value = ''
  parsedResult.value = null
  proofreadSaved.value = false
  currentRecordId.value = ''
  previewMode.value = 'annotated'
  issueFilter.value = 'all'
  tooltip.value.visible = false
}

async function handleAbandon() {
  if (adoptedCount.value > 0) {
    try {
      await ElMessageBox.confirm('已采纳的修改将丢弃，是否返回？', '确认', { type: 'warning' })
    } catch {
      return
    }
  }
  resetPage()
}

// ---- Navigate to issue in document ----
function scrollToIssue(issue: ProofreadIssue) {
  previewMode.value = 'annotated'
  if (!issue._matched) return
  const idx = getIssueIndex(issue) - 1
  nextTick(() => {
    const mark = document.querySelector(`.pf-mark[data-idx="${idx}"]`) as HTMLElement | null
    if (mark) {
      mark.scrollIntoView({ behavior: 'smooth', block: 'center' })
      mark.classList.add('pf-highlight')
      setTimeout(() => mark.classList.remove('pf-highlight'), 2000)
    }
  })
}

// ---- Copy ----
async function handleCopySuggestion(issue: ProofreadIssue) {
  const ok = await copyTextToClipboard(issue.suggestion)
  if (ok) ElMessage.success('已复制建议')
  else ElMessage.error('复制失败')
}

async function handleCopyAllSuggestions() {
  if (!parsedResult.value) return
  const lines = parsedResult.value.issues.map((issue, i) => `${i + 1}. [${issue.type}] ${issue.original} → ${issue.suggestion}${issue.reason ? `（${issue.reason}）` : ''}`)
  const text = `校对报告\n\n${lines.join('\n')}\n\n总结：${parsedResult.value.summary}`
  const ok = await copyTextToClipboard(text)
  if (ok) ElMessage.success('已复制报告')
  else ElMessage.error('复制失败')
}

function handleCopyReport() {
  handleCopyAllSuggestions()
}

// ---- Export & Print ----
function buildReportHtml(): string {
  if (!parsedResult.value) return ''
  const issues = parsedResult.value.issues
  const parts: string[] = []
  parts.push('<h1>公文校对报告</h1>')
  parts.push(`<p><strong>校对范围：</strong>${scopeLabel(proofreadScope.value)} | <strong>问题数量：</strong>${issues.length} | <strong>耗时：</strong>${elapsedSeconds.value}s</p>`)
  parts.push(`<p><strong>总体评价：</strong>${parsedResult.value.summary}</p>`)
  if (!issues.length) {
    parts.push('<p>未发现问题，文档质量良好。</p>')
    return parts.join('')
  }
  for (let i = 0; i < issues.length; i++) {
    const issue = issues[i]
    parts.push(`<p><strong>${i + 1}. [${issue.type}]</strong></p>`)
    parts.push(`<p>位置：${issue.position}</p>`)
    parts.push(`<p>原文：<span style="text-decoration:line-through;color:var(--color-danger-text)">${issue.original}</span></p>`)
    parts.push(`<p>建议：<span style="color:var(--color-success-text)">${issue.suggestion}</span></p>`)
    if (issue.reason) parts.push(`<p>原因：${issue.reason}</p>`)
  }
  return parts.join('')
}

function scopeLabel(scope: string): string {
  const map: Record<string, string> = { all: '全部', grammar: '语法用词', format: '公文格式', logic: '逻辑连贯' }
  return map[scope] || scope
}

async function handleExportReport() {
  await exportHtmlAsDocx(buildReportHtml(), '校对报告', selectedDocId.value || undefined)
}

function handlePrint() {
  printGovDocument(buildReportHtml(), '校对报告')
}

// ---- History ----
async function loadHistory() {
  try {
    const res = await listOperations('proofread,proofread_correct', 0, 50)
    historyList.value = res.data?.data || []
  } catch {
    /* ignore */
  }
}

function formatHistoryTime(t: string | null) {
  if (!t) return ''
  return new Date(t).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function restoreHistory(item: OperationRecord) {
  if (!item.metadata_) {
    ElMessage.info('该记录无详细数据')
    return
  }
  const meta = item.metadata_
  if (meta.content) contentHtml.value = meta.content
  if (meta.doc_id) {
    selectedDocId.value = meta.doc_id
    const doc = documents.value.find(d => d.id === meta.doc_id)
    selectedDocTitle.value = doc?.title || ''
  } else if (meta.content) {
    const matched = documents.value.find(d => d.content_html === meta.content)
    if (matched) {
      selectedDocId.value = matched.id
      selectedDocTitle.value = matched.title
    }
  }
  if (item.metadata_.result) {
    rawResult.value = JSON.stringify(item.metadata_.result)
    currentRecordId.value = item.id
    proofreadSaved.value = !!meta.saved
    nextTick(() => {
      previewMode.value = 'annotated'
    })
  }
}

async function handleDeleteHistory(id: string) {
  try {
    await deleteOperation(id)
    historyList.value = historyList.value.filter(h => h.id !== id)
  } catch {
    /* ignore */
  }
}

// ---- Lifecycle ----
onMounted(async () => {
  document.addEventListener('click', closeTooltipOnOutside, true)
  try {
    const docsRes = await listDocuments().catch(() => ({ data: [] }))
    if (docsRes?.data) documents.value = docsRes.data
  } catch {
    /* ignore */
  }
  loadHistory()
  getCorrectionStatus()
    .then(res => {
      correctionAvailable.value = res.available
      if (!res.available) proofreadModel.value = 'basic'
    })
    .catch(() => {
      correctionAvailable.value = false
      proofreadModel.value = 'basic'
    })
})

onUnmounted(() => {
  stopTimer()
  document.removeEventListener('click', closeTooltipOnOutside, true)
})
</script>

<style scoped>
.proofread-page {
  display: flex;
  height: 100%;
  background: var(--color-bg);
}

/* ========== Left Panel ========== */
.proofread-left {
  width: 50%;
  display: flex;
  flex-direction: column;
  background: var(--color-surface);
  border-right: 1px solid var(--color-border-light);
  overflow: hidden;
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

.panel-actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.panel-actions > * + * {
  margin-left: var(--space-2);
}

.char-count {
  font-size: 13px;
  color: var(--color-text-placeholder);
}

/* ---- Document Preview ---- */
.doc-preview-area {
  flex: 1;
  min-height: 0;
  background: var(--color-bg);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--space-4) 0;
}

.doc-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  padding: var(--space-6);
}

.doc-preview-scroll {
  display: contents;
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

.doc-paper-content :deep(pre) {
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

/* ---- Proofread Annotations ---- */
:deep(.pf-mark) {
  position: relative;
  cursor: pointer;
  border-radius: 2px;
  transition: background var(--transition-fast);
}

:deep(.pf-mark:hover) {
  background: var(--color-primary-light);
}

:deep(.pf-del) {
  background: var(--color-error-light);
  text-decoration: line-through;
  text-decoration-color: rgba(212, 59, 59, 0.5);
  color: var(--color-danger-text);
  border-radius: 2px;
  padding: 0 1px;
}

:deep(.pf-ins) {
  background: var(--color-success-light);
  color: var(--color-success-text);
  border-radius: 2px;
  padding: 0 1px;
}

:deep(.pf-highlight) {
  outline: 2px solid var(--color-primary);
  outline-offset: 2px;
  animation: pf-flash 0.6s ease 2;
}

@keyframes pf-flash {
  0%,
  100% {
    outline-color: var(--color-primary);
  }
  50% {
    outline-color: transparent;
  }
}

/* ---- Tooltip (teleported to body) ---- */
.pf-tooltip {
  position: fixed;
  z-index: 9999;
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  padding: var(--space-3);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
  min-width: 220px;
  max-width: 360px;
}

.pf-tooltip-header {
  display: flex;
  align-items: center;
  margin-bottom: var(--space-2);
}

.pf-tooltip-header > * + * {
  margin-left: var(--space-1);
}

.pf-tooltip-close {
  margin-left: auto;
  color: var(--color-text-placeholder);
}

.pf-tooltip-body {
  font-size: 13px;
  color: var(--color-text-secondary);
  line-height: 1.5;
  margin-bottom: var(--space-2);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--color-border-light);
}

.pf-tooltip-diff {
  display: flex;
  align-items: center;
  font-size: 13px;
  margin-bottom: var(--space-3);
  flex-wrap: wrap;
}

.pf-tooltip-diff > * + * {
  margin-left: var(--space-2);
}

.pf-tooltip-del {
  color: var(--color-danger-text);
  text-decoration: line-through;
}

.pf-tooltip-arrow {
  color: var(--color-text-placeholder);
}

.pf-tooltip-ins {
  color: var(--color-success-text);
  font-weight: 500;
}

.pf-tooltip-actions {
  display: flex;
}

.pf-tooltip-actions > * + * {
  margin-left: var(--space-2);
}

/* ---- Footer ---- */
.input-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-3) var(--space-4);
  border-top: 1px solid var(--color-border-light);
  flex-shrink: 0;
}

.input-footer > * + * {
  margin-left: var(--space-3);
}

.scope-group {
  display: flex;
  align-items: center;
}

.scope-group > * + * {
  margin-left: var(--space-2);
}

.scope-label {
  font-size: 13px;
  color: var(--color-text-secondary);
  white-space: nowrap;
}

.save-hint {
  font-size: 14px;
  color: var(--color-warning-text);
  font-weight: 500;
}

.save-hint.done {
  color: var(--color-success-text);
}

/* ========== Right Panel ========== */
.proofread-right {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  background: var(--color-bg);
}

/* ---- Streaming Bar ---- */
.result-streaming-bar {
  display: flex;
  align-items: center;
  padding: var(--space-2) var(--space-3);
  background: var(--color-primary-light);
  border-radius: var(--radius-md);
  font-size: 14px;
  color: var(--color-primary);
  margin: var(--space-3) var(--space-5);
}

.result-streaming-bar > * + * {
  margin-left: 6px;
}

.pulse-dot-sm {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-primary);
  animation: pulse 1.4s ease-in-out infinite;
}

.loading-timer-sm {
  margin-left: auto;
  font-variant-numeric: tabular-nums;
  font-size: 13px;
}

/* ---- Empty & Loading ---- */
.result-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 1;
  padding: var(--space-8) var(--space-6);
}

.result-empty-inner {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  max-width: 340px;
}

.result-empty-icon {
  width: 80px;
  height: 80px;
  border-radius: 50%;
  background: var(--color-primary-light);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-primary);
  margin-bottom: var(--space-5);
}

.result-empty-title {
  margin: 0 0 var(--space-2);
  font-size: 20px;
  font-weight: 700;
  color: var(--color-text-primary);
}

.result-empty-desc {
  margin: 0 0 var(--space-5);
  font-size: 14px;
  line-height: 1.7;
  color: var(--color-text-secondary);
}

.result-empty-history-hint {
  display: flex;
  align-items: center;
  font-size: 13px;
  color: var(--color-primary);
  background: var(--color-primary-light);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
}

.result-empty-history-hint > * + * {
  margin-left: 6px;
}

.result-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  flex: 1;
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

.result-loading p {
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
  color: var(--color-text-placeholder);
}

/* ---- Toolbar ---- */
.result-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-3) var(--space-5);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
  position: sticky;
  top: 0;
  z-index: 2;
}

.result-label {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
  display: flex;
  align-items: center;
}

.result-label > * + * {
  margin-left: var(--space-2);
}

.timer-inline {
  font-size: 13px;
  font-weight: 400;
  color: var(--color-text-placeholder);
}

.token-inline {
  font-size: 13px;
  font-weight: 400;
  color: var(--color-text-placeholder);
}

.result-actions {
  display: flex;
}

.result-actions > * + * {
  margin-left: var(--space-2);
}

/* ---- Stats ---- */
.stats-row {
  display: flex;
  padding: var(--space-4) var(--space-5);
  background: var(--color-surface);
}

.stats-row > * + * {
  margin-left: var(--space-3);
}

/* ---- Summary Card ---- */
.summary-card {
  background: var(--color-surface-subtle);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg);
  padding: var(--space-4) var(--space-5);
  margin: var(--space-3) var(--space-5);
}

.summary-header {
  display: flex;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: var(--space-2);
}

.summary-header > * + * {
  margin-left: 6px;
}

.summary-header .el-icon {
  color: var(--color-primary);
}

.summary-card p {
  margin: 0;
  font-size: 14px;
  line-height: 1.8;
  color: var(--color-text-secondary);
}

.no-issues {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--space-8) 0;
}

.no-issues p {
  margin-top: var(--space-3);
  font-size: 15px;
  color: var(--color-text-secondary);
}

/* ---- Batch Actions ---- */
.batch-actions {
  display: flex;
  align-items: center;
  padding: var(--space-2) var(--space-5);
  background: var(--color-surface);
  border-top: 1px solid var(--color-border-light);
  border-bottom: 1px solid var(--color-border-light);
}

.batch-actions > * + * {
  margin-left: var(--space-2);
}

/* ---- Filter Tabs ---- */
.filter-tabs {
  display: flex;
  padding: var(--space-2) var(--space-5);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
}

.filter-tabs > * + * {
  margin-left: var(--space-1);
}

.filter-tab {
  font-size: 13px;
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-md);
  cursor: pointer;
  color: var(--color-text-secondary);
  transition: all var(--transition-fast);
}

.filter-tab:hover {
  background: var(--color-bg);
}

.filter-tab.active {
  background: var(--color-primary-light);
  color: var(--color-primary);
  font-weight: 600;
}

/* ---- Issues ---- */
.issues-section {
  display: flex;
  flex-direction: column;
  padding: var(--space-3) var(--space-5) var(--space-5);
}

.issues-section > * + * {
  margin-top: var(--space-2);
}

.issue-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  padding: var(--space-3) var(--space-4);
  transition: border-color var(--transition-fast);
  cursor: pointer;
}

.issue-card:hover {
  border-color: var(--color-text-placeholder);
}

.issue-card.severity-high {
  border-color: var(--color-error);
  background: var(--color-error-light);
}
.issue-card.severity-medium {
  border-color: var(--color-warning);
  background: var(--color-warning-light);
}
.issue-card.severity-low {
  border-color: var(--color-border);
  background: var(--color-surface-subtle);
}

.issue-card.is-adopted {
  opacity: 0.55;
  border-color: var(--color-success);
  cursor: default;
}

.issue-card.is-ignored {
  opacity: 0.4;
  cursor: default;
}

.issue-card.is-unmatched {
  border-style: dashed;
}

.issue-top {
  display: flex;
  align-items: center;
  margin-bottom: var(--space-2);
  flex-wrap: wrap;
}

.issue-top > * + * {
  margin-left: var(--space-2);
}

.issue-seq {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--color-bg);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-placeholder);
  flex-shrink: 0;
}

.issue-unmatched-badge {
  font-size: 11px;
  padding: 0 4px;
  border-radius: 3px;
  background: var(--color-bg);
  color: var(--color-text-placeholder);
}

.issue-pos {
  font-size: 12px;
  color: var(--color-text-placeholder);
  margin-left: auto;
}

.issue-detail {
  display: flex;
  flex-direction: column;
  padding-left: 28px;
}

.issue-detail > * + * {
  margin-top: 3px;
}

.issue-original,
.issue-suggestion,
.issue-reason {
  font-size: 13px;
  display: flex;
  align-items: baseline;
  line-height: 1.5;
}

.issue-original > * + *,
.issue-suggestion > * + *,
.issue-reason > * + * {
  margin-left: var(--space-2);
}

.original-text {
  color: var(--color-danger-text);
  text-decoration: line-through;
  text-decoration-color: rgba(212, 59, 59, 0.4);
}

.suggestion-text {
  color: var(--color-success-text);
}

.reason-text {
  color: var(--color-text-secondary);
}

.detail-label {
  font-size: 12px;
  color: var(--color-text-placeholder);
  flex-shrink: 0;
  width: 28px;
}

.issue-actions {
  display: flex;
  align-items: center;
  padding-left: 28px;
  margin-top: var(--space-2);
}

.issue-actions > * + * {
  margin-left: var(--space-2);
}

/* ---- Raw Result ---- */
.raw-result {
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  overflow: hidden;
  margin: var(--space-4);
}

.raw-header {
  padding: var(--space-2) var(--space-3);
  background: var(--color-bg);
  border-bottom: 1px solid var(--color-border-light);
  font-size: 13px;
  color: var(--color-text-placeholder);
}

.raw-result pre {
  margin: 0;
  padding: var(--space-4);
  white-space: pre-wrap;
  word-break: break-all;
  font-size: 14px;
  line-height: 1.6;
  color: var(--color-text-secondary);
}

/* ---- History ---- */
.history-section {
  border-top: 1px solid var(--color-border-light);
  flex-shrink: 0;
  max-height: 35%;
  display: flex;
  flex-direction: column;
}

.history-section.has-items {
  border-top-color: var(--color-primary);
}

.history-header {
  display: flex;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  cursor: pointer;
  user-select: none;
}

.history-header > * + * {
  margin-left: var(--space-2);
}

.history-header:hover {
  background: var(--color-bg);
}

.history-header-left {
  display: flex;
  align-items: center;
}

.history-header-left > * + * {
  margin-left: 6px;
}

.history-header-left .el-icon {
  color: var(--color-text-placeholder);
}

.history-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.history-count {
  font-size: 13px;
  background: var(--color-bg);
  padding: 0 6px;
  border-radius: 10px;
  color: var(--color-text-placeholder);
}

.history-toggle {
  margin-left: auto;
  color: var(--color-text-placeholder);
  font-size: 12px;
}

.history-list {
  overflow-y: auto;
  padding: 0 var(--space-4) var(--space-3);
  flex: 1;
  min-height: 0;
}

.history-item {
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: background var(--transition-fast);
  margin-bottom: 2px;
}

.history-item:hover {
  background: var(--color-bg);
}

.history-item-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.history-time {
  font-size: 13px;
  color: var(--color-text-placeholder);
}

.history-delete {
  color: var(--color-text-placeholder);
  opacity: 0;
  transition: opacity var(--transition-fast);
}

.history-item:hover .history-delete {
  opacity: 1;
}

.history-summary {
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-top: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history-meta {
  font-size: 13px;
  color: var(--color-text-placeholder);
  margin-top: 2px;
}

.history-empty {
  text-align: center;
  padding: var(--space-4) 0;
  font-size: 13px;
  color: var(--color-text-placeholder);
}

/* ---- Doc Picker ---- */
</style>
