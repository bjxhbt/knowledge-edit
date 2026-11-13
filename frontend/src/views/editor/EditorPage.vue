<template>
  <div class="editor-page app-page">
    <!-- 保存状态指示：Teleport 到布局壳层「文档写作」标题旁
         （defer：等待目标元素在壳层渲染完成后再挂载，避免目标未就绪）
         文档名已移至编辑器页签行中间，此处仅保留脏点与生成进度 -->
    <Teleport defer to=".layout-title-extra">
      <div v-if="!showDocList" class="titlebar-doc titlebar-doc--status-only">
        <span v-if="dirty" class="dirty-dot" title="未保存更改" />
        <span v-if="isGenerating" class="gen-indicator">
          <el-icon class="gen-spin"><Loading /></el-icon>
          生成中 {{ genElapsed }}s
        </span>
      </div>
    </Teleport>

    <!-- Document List -->
    <DocumentListPanel v-if="showDocList" ref="documentListRef" class="doc-list" @open="handleOpenDocument" @open-sheet="handleOpenSheet" @new="handleNewFromList" @new-sheet="handleNewSheet" @delete="handleDeleteDocument" @import="handleImport" @import-sheet="handleImportSheet" @templates-updated="fetchFormatTemplates" />

    <!-- Three-column workspace -->
    <div v-else class="editor-workspace">
      <OutlinePanel :content-html="contentHtml" :visible="outlineVisible" :numbering-mode="numberingMode" :format-rules="currentFormatRules" :active-index="outlineActiveIndex" @toggle="outlineVisible = false" @jump="handleOutlineJump">
        <div class="outline-doc-props">
          <div class="outline-props-title">文档属性</div>
          <el-select v-model="selectedDocType" placeholder="选择文档类型" clearable size="default" style="width: 100%; margin-bottom: 8px" @change="handleDocTypeChangeFromOutline" :popper-options="popperZoomOptions">
            <el-option label="未指定" value="" />
            <el-option v-if="unknownDocTypeOption" :label="unknownDocTypeOption.label" :value="unknownDocTypeOption.code" />
            <el-option-group v-for="grp in DOC_TYPE_GROUPS" :key="grp.group" :label="grp.label">
              <el-option v-for="opt in grp.types" :key="opt.code" :label="opt.name" :value="opt.code" />
            </el-option-group>
          </el-select>
          <el-form label-position="top" size="default">
            <el-form-item v-for="field in visiblePropFields" :key="field.name" :label="field.label" style="margin-bottom: 8px">
              <el-input v-if="field.type === 'string'" v-model="propData[field.name]" @blur="savePropChanges" />
              <el-input v-else-if="field.type === 'textarea'" v-model="propData[field.name]" type="textarea" :rows="2" @blur="savePropChanges" />
              <el-date-picker v-else-if="field.type === 'date'" v-model="propData[field.name]" type="date" value-format="YYYY-MM-DD" @change="savePropChanges" style="width: 100%" :popper-options="popperZoomOptions" />
            </el-form-item>
          </el-form>
        </div>
      </OutlinePanel>

      <div class="editor-center">
        <!-- 送审状态条：活跃送审单存在时展示状态与主操作 -->
        <div v-if="activeReview" class="review-status-strip">
          <el-tag size="small" :type="reviewStatus === 'pending' ? 'warning' : 'primary'" effect="plain">
            {{ reviewStatus === 'pending' ? '批阅中' : '待处理批阅' }}
          </el-tag>
          <span class="strip-text">{{ reviewStripText }}</span>
          <div class="strip-actions">
            <el-button v-if="reviewStatus === 'pending' && reviewRole === 'requester'" size="small" @click="handleCancelReview">撤回送审</el-button>
            <el-button v-if="reviewStatus === 'pending' && reviewRole === 'reviewer'" size="small" type="primary" @click="handleSubmitReview">提交批阅</el-button>
            <template v-if="canResolveReview">
              <el-button size="small" type="success" @click="acceptAllTrackChanges">接受全部</el-button>
              <el-button size="small" type="danger" plain @click="rejectAllTrackChanges">拒绝全部</el-button>
            </template>
          </div>
        </div>
        <div class="editor-content">
          <GovTiptapEditor
            ref="editorRef"
            v-model="contentHtml"
            :diff-mode="diffMode"
            :readonly="isReadonly"
            :numbering-mode="numberingMode"
            :page-margins="pageMargins"
            :page-layout="pageLayout"
            :format-template-rules="currentFormatRules"
            :default-format-rules="groupDefaultRules"
            @layout-settled="handleLayoutSettled"
            :track-changes="trackChanges"
            :can-resolve-track="!activeReview ? true : canResolveReview"
            :track-author-id="trackAuthorId"
            :track-author-name="trackAuthorName"
            :view-mode="reviewViewMode"
            :doc-active="Boolean(currentDocId)"
            :generating="isGenerating"
            :outline-on="outlineVisible"
            :assistant-disabled="trackChanges || reviewRole === 'reviewer'"
            :title-locked="diffMode || isReadonly || !isOwner || !!activeReview"
            :immersive="immersive"
            :status-bar-on="statusBarOn"
            :doc-title="docTitle"
            :doc-title-disabled="diffMode || isReadonly || !isOwner || !!activeReview"
            :docassist-finalizable="isDocassistDoc"
            :docassist-finalizing="docassistFinalizing"
            :red-header-enabled="isGovDoc"
            @update:doc-title="handleTitleValue"
            @change="onContentChange"
            @title-detected="handleTitleDetected"
            @save-shortcut="handleSave"
            @finalize-doc="handleDocassistFinalize"
            @request-comment="openCommentPrompt"
            @track-resolved="handleTrackItemResolved"
            @layout-change="layoutStats = $event"
            @update:page-layout="handlePageLayoutChange"
            @request-page-layout="pageLayoutVisible = true"
            @selection-change="selectionStats = $event"
            @active-heading="outlineActiveIndex = $event"
            :format-template-selected="!!selectedFormatTemplateId"
            @back-list="backToList"
            @export-docx="handleExport"
            @export-pdf="handleExportPdf"
            @export-ofd="handleExportOfd"
            @print-doc="handlePrint"
            @print-preview-doc="handlePrintPreview"
            @save-doc="handleSave"
            @clear-doc="handleClear"
            @copy-all="handleCopy"
            @open-red-header="redHeaderVisible = true"
            @toggle-outline="outlineVisible = !outlineVisible"
            @open-right-panel="openRightPanel"
            @toggle-review="toggleRightPanel('review')"
            @set-section-geometry="handleSetSectionGeometry"
            @set-page-margins="handlePageMarginsChange"
            @set-numbering-mode="handleNumberingModeChange"
            @update:track-mode="manualTrack = $event"
            @update:view-mode="reviewViewMode = $event"
            @accept-all-changes="acceptAllTrackChanges"
            @reject-all-changes="rejectAllTrackChanges"
            @toggle-immersive="toggleImmersive"
            @toggle-status-bar="statusBarOn = !statusBarOn"
          >
            <template #diff-overlay>
              <DiffRenderer v-if="diffResult" :result="diffResult" :undo-count="diffUndoStack.length" @accept="handleDiffAccept" @reject="handleDiffReject" @accept-all="handleDiffAcceptAll" @reject-all="handleDiffRejectAll" @undo="handleDiffUndo" />
            </template>
            <!-- 右侧栏：细图标列 + 独立面板（互斥切换，无页签）。经 rail 插槽放入
                 滚动区右侧、工具栏下方，工具栏保持全宽 -->
            <template #rail>
              <SidePanelRail v-model="activeRightPanel" :panels="rightRailPanels">
                <template #default="{ active }">
                  <ReviewPanel
                    v-if="active === 'review'"
                    :comments="comments"
                    :orphan-ids="orphanCommentIds"
                    :view-mode="reviewViewMode"
                    :disabled="isGenerating"
                    :doc-id="currentDocId"
                    :review-status="reviewStatus"
                    :review-role="reviewRole"
                    :active-review="activeReview"
                    :is-owner="isOwner"
                    :can-start-review="canStartReview"
                    :can-resolve-review="canResolveReview"
                    :can-comment="canComment"
                    :track-mode="manualTrack"
                    @update:track-mode="manualTrack = $event"
                    @toggle="activeRightPanel = null"
                    @update:view-mode="reviewViewMode = $event"
                    @send-review="handleSendReview"
                    @cancel-review="handleCancelReview"
                    @submit-review="handleSubmitReview"
                    @accept-all="acceptAllTrackChanges"
                    @reject-all="rejectAllTrackChanges"
                    @request-comment="openCommentPrompt(editorRef?.getSelectedText?.() || '')"
                    @resolve-comment="toggleCommentStatus"
                    @delete-comment="removeComment"
                    @reply-comment="replyToComment"
                  />
                  <AssistantPanel
                    v-else-if="active === 'rewrite' || active === 'props' || active === 'versions'"
                    ref="assistantRef"
                    :pane="active"
                    :visible="true"
                    :content-html="contentHtml"
                    :doc-id="currentDocId"
                    :doc-title="docTitle"
                    :numbering-mode="numberingMode"
                    :page-margins="pageMargins"
                    :format-rules="pendingFormatRules"
                    :format-templates="formatTemplates"
                    :selected-template-id="selectedFormatTemplateId"
                    :selected-doc-type="selectedDocType"
                    :prop-fields="propFields"
                    :prop-data="propData"
                    :is-owner="isOwner"
                    :disabled="isGenerating"
                    :structure-preview="structurePreview"
                    :structure-loading="structureLoading"
                    @toggle="activeRightPanel = null"
                    @recycle-panel="handleRecyclePanel"
                    @rewrite-generated="handleRewriteGenerated"
                    @update:numbering-mode="handleNumberingModeChange"
                    @update:page-margins="handlePageMarginsChange"
                    @update:format-rules="handleFormatRulesChange"
                    @apply-format="handleOneClickFormat"
                    @restore-version="handleVersionRestoreInline"
                    @compare-versions="handleVersionCompare"
                    @templates-updated="fetchFormatTemplates"
                    @template-selected="handleTemplateSelected"
                    @refresh-structure="handleRecognizeStructure"
                    @sync-actual-styles="handleSyncActualStyles"
                    @reassign-component="handleReassignComponent"
                  />
                </template>
              </SidePanelRail>
            </template>
          </GovTiptapEditor>
        </div>
      </div>
    </div>

    <!-- Bottom status bar -->
    <EditorStatusBar v-if="!showDocList && statusBarOn" :title="docTitle" :content-html="contentHtml" :save-status="saveStatusObj" :layout-stats="layoutStats" :selected-count="selectionStats.selected" :total-count="selectionStats.total" @show-shortcut="shortcutVisible = true" />

    <!-- Shortcut hint overlay -->
    <ShortcutHint v-model:visible="shortcutVisible" />

    <PageLayoutPanel v-model="pageLayoutVisible" :layout="pageLayout" :readonly="isReadonly || !isOwner" @update:layout="handlePageLayoutChange" />

    <!-- 一键套红：公文版头/版记要素 -->
    <el-dialog v-model="redHeaderVisible" title="套红与版记" width="520px" :close-on-click-modal="false" append-to-body>
      <el-form label-width="92px">
        <div class="red-header-group">版头</div>
        <el-form-item label="密级"><el-input v-model="redHeaderForm.secret" placeholder="如：机密★1年（留空不插）" /></el-form-item>
        <el-form-item label="紧急程度"><el-input v-model="redHeaderForm.urgent" placeholder="如：特急（留空不插）" /></el-form-item>
        <el-form-item label="发文机关" required><el-input v-model="redHeaderForm.org" placeholder="如：××市人民政府办公室" /></el-form-item>
        <el-form-item label="发文字号"><el-input v-model="redHeaderForm.docNo" placeholder="如：×政办发〔2026〕1号" /></el-form-item>
        <el-form-item label="签发人"><el-input v-model="redHeaderForm.signer" placeholder="上行文填写，如：张三" /></el-form-item>
        <div class="red-header-group">版记</div>
        <el-form-item label="抄送"><el-input v-model="redHeaderForm.copyTo" placeholder="如：市委办、人大办（留空不插）" /></el-form-item>
        <el-form-item label="印发机关"><el-input v-model="redHeaderForm.printer" placeholder="如：××市人民政府办公室" /></el-form-item>
        <el-form-item label="印发日期"><el-input v-model="redHeaderForm.printDate" placeholder="如：2026年8月17日" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="redHeaderVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!redHeaderForm.org.trim() && !redHeaderForm.copyTo.trim() && !redHeaderForm.printer.trim()" @click="handleApplyRedHeader">应用</el-button>
      </template>
    </el-dialog>

    <!-- 一键排版进度遮罩：圆环进度 + 完成打勾动效 -->
    <FormatProgressOverlay :visible="formatProgress.visible" :done="formatProgress.done" :started-at="formatProgress.startedAt" :estimate-ms="formatProgress.estimateMs" @finished="handleFormatFinished" />
  </div>
</template>

<script setup lang="ts">
import { createPopperZoomOptions } from '@zhishu/editor/utils/popperZoom'

const popperZoomOptions = createPopperZoomOptions()
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import GovTiptapEditor from '@zhishu/editor/components/editor/GovTiptapEditor.vue'
import DiffRenderer from '../../components/DiffRenderer.vue'
import DocumentListPanel from '../../components/DocumentListPanel.vue'
import OutlinePanel from '@zhishu/editor/components/editor/OutlinePanel.vue'
import AssistantPanel from '@zhishu/editor/components/editor/AssistantPanel.vue'
import FormatProgressOverlay from '@zhishu/editor/components/editor/FormatProgressOverlay.vue'
import SidePanelRail, { type SideRailPanel } from '@zhishu/editor/components/editor/SidePanelRail.vue'
import { Bot, MessageSquarePlus, History, WandSparkles } from 'lucide-vue-next'
import EditorStatusBar from '@zhishu/editor/components/editor/EditorStatusBar.vue'
import PageLayoutPanel from '@zhishu/editor/components/editor/PageLayoutPanel.vue'
import ShortcutHint from '@zhishu/editor/components/editor/ShortcutHint.vue'
import ReviewPanel from '@zhishu/editor/components/editor/ReviewPanel.vue'
import { createDocument, createExcelDoc, saveContent, importDocx, exportDocx, getDocument, deleteDocument, updateDocument } from '../../api/modules/document'
import { finalizeDoc } from '../../api/modules/docassist'
import { generateStream, getTemplate } from '@zhishu/editor/api/modules/generation'
import { DOC_TYPE_GROUPS, DOC_TYPE_OPTIONS, docTypeGroup, docTypeName, isGovDocType } from '@zhishu/editor/utils/docTypes'
import { derivePropFieldsFromMetadata, sanitizePropFields } from '../../utils/docProps'
import { extractH1Title } from '@zhishu/editor/utils/titleExtract'
import { parseHtmlToBlocks, diffBlocks, applyAcceptReject, resolveDiff, preserveFirstBlockAsEqual, preserveAllHeadings, allDecided, type DiffResult, type Block } from '../../utils/htmlDiff'
import { printGovDocument } from '@zhishu/editor/utils/printUtils'
import { copyRichTextToClipboard } from '../../utils/clipboard'
import { ACTIVE_DOC_KEY, LAST_EDITED_DOC_KEY } from '../../utils/editorStorage'
import { DEFAULT_MARGINS, GENERAL_MARGINS } from '@zhishu/editor'
import { GENERAL_DEFAULT_RULES, defaultFormatRulesForGroup } from '@zhishu/editor/components/editor/shared/govStyles'
import type { PaginationStats } from '@zhishu/editor/extensions/paginationEngine'
import { createDefaultPageLayout, createDefaultSectionGeometry, clonePageLayout, ensurePageSection, normalizePageLayout, type PageLayout, type PageSectionGeometry } from '@zhishu/editor/extensions/pageLayout'
import { listActiveFormatTemplates, normalizeFontSize, type FormatTemplate, type FormatStyleRules } from '@zhishu/editor/api/modules/formatTemplate'
import { createComment, deleteComment, listComments, replyComment, updateCommentStatus, type DocumentComment } from '@zhishu/editor/api/modules/comment'
import { acceptLatestTrackVersion, rejectLatestTrackVersion, resolveTrackItem, listVersions, getVersion } from '@zhishu/editor/api/modules/version'
import { sendReview, getActiveReview, cancelReview, submitReview, type PickedReviewer, type ReviewRequestOut } from '@zhishu/editor/api/modules/review'
import { useUserStore } from '../../stores/user'
import { getApiErrorMessage } from '../../api/request'
import { useEditorPageSave } from '../../composables/useEditorPageSave'
import { usePageLayoutSync } from '../../composables/usePageLayoutSync'
import { useEditorPageImport, loadPageLayoutWithGeometry } from '../../composables/useEditorPageImport'

const LAYOUT_KEY = 'gov-editor-layout'
const PENDING_GENERATION_KEY = 'gov-pending-generation'

const route = useRoute()
const router = useRouter()
const editorRef = ref()
// 审阅面板视图：markup=查看修订（可编辑），final=最终稿只读预览
const reviewViewMode = ref<'markup' | 'final'>('markup')
// 修订留痕作者身份（当前登录用户）
const userStore = useUserStore()
const trackAuthorId = computed(() => userStore.user?.id ?? null)
const trackAuthorName = computed(() => userStore.user?.display_name || userStore.user?.username || null)

// ── 送审批阅：活跃送审单（pending/submitted）是修订与锁定的唯一事实源 ──
const activeReview = ref<ReviewRequestOut | null>(null)
const reviewStatus = computed(() => activeReview.value?.status ?? null)
const reviewRole = computed<'requester' | 'reviewer' | 'none'>(() => {
  const review = activeReview.value
  const uid = userStore.user?.id
  if (!review || !uid) return 'none'
  if (review.reviewer_id === uid) return 'reviewer'
  if (review.requester_id === uid) return 'requester'
  return 'none'
})
// 手动修订模式：不送审也可开启留痕（与 AI 改写/助手互斥）
const manualTrack = ref(false)
// ===== 视图页签显示开关 =====
// 沉浸模式：收起两侧面板与状态栏，只保留正文（退出后由用户自行重开面板）
const immersive = ref(false)
const statusBarOn = ref(true)
function toggleImmersive() {
  immersive.value = !immersive.value
  if (immersive.value) {
    outlineVisible.value = false
    activeRightPanel.value = null
    statusBarOn.value = false
  } else {
    // 退出沉浸 = 恢复常规视图：状态栏一并回来（面板由用户按需重开）
    statusBarOn.value = true
  }
}
// 关闭审阅栏即退出手动修订模式（送审流程留痕不受影响）
function closeReviewPanel() {
  reviewVisible.value = false
  if (!activeReview.value) manualTrack.value = false
}
function toggleReviewPanel() {
  if (reviewVisible.value) closeReviewPanel()
  else {
    // 右栏互斥：审阅与 AI 助手不并存
    assistantVisible.value = false
    reviewVisible.value = true
  }
}
// 批阅期间送审双方修改均强制留痕；submitted 阶段作者端展示留痕（只读）
const trackChanges = computed(() => (reviewStatus.value === 'pending' && reviewRole.value !== 'none') || (reviewStatus.value === 'submitted' && (reviewRole.value === 'requester' || isOwner.value)) || (!activeReview.value && manualTrack.value))
// 批注不依赖送审：平时可编辑即可批注，并随文档带入送审流程（pending 阶段送审双方均可）
const canComment = computed(() => collabPermission.value !== 'view' && (reviewStatus.value ? reviewRole.value !== 'none' || isOwner.value : !isReadonly.value))
const reviewStripText = computed(() => {
  const review = activeReview.value
  if (!review) return ''
  const reviewer = review.reviewer_name || '批阅人'
  const requester = review.requester_name || '作者'
  if (review.status === 'pending') {
    if (reviewRole.value === 'reviewer') return `${requester} 送审${review.message ? `：${review.message}` : ''}，所有修改将留痕，完成后请提交批阅`
    if (reviewRole.value === 'requester') return `已送 ${reviewer} 批阅，你仍可继续留痕修改和批注`
    return `文档批阅中（${reviewer}）`
  }
  if (reviewRole.value === 'requester') return review.track_version_id ? `${reviewer} 已提交批阅，请处理修订` : `${reviewer} 已阅无修订，接受即可完成本轮`
  if (reviewRole.value === 'reviewer') return `批阅已提交，等待 ${requester} 处理`
  return '批阅已提交，待作者处理'
})
const comments = ref<DocumentComment[]>([])
const orphanCommentIds = ref<string[]>([])
const documentListRef = ref()
const assistantRef = ref()

// 助手右栏当前页签（AI改写/格式排版/版本历史大按钮的激活态）

// 右侧栏（WPS 式图标列）：单一激活面板，天然互斥；null = 全部收起
const activeRightPanel = ref<'review' | 'rewrite' | 'props' | 'versions' | null>(null)
// 兼容旧引用：assistantVisible / reviewVisible 映射到 activeRightPanel
const assistantVisible = computed({
  get: () => ['rewrite', 'props', 'versions'].includes(activeRightPanel.value ?? ''),
  set: (v: boolean) => {
    activeRightPanel.value = v ? 'rewrite' : null
  },
})
const reviewVisible = computed({
  get: () => activeRightPanel.value === 'review',
  set: (v: boolean) => {
    activeRightPanel.value = v ? 'review' : null
  },
})
function toggleRightPanel(key: 'review' | 'rewrite' | 'props' | 'versions') {
  // 修订模式下 AI 面板禁用；批阅人无 AI 面板
  if (key !== 'review' && (trackChanges.value || reviewRole.value === 'reviewer')) return
  activeRightPanel.value = activeRightPanel.value === key ? null : key
  if (activeRightPanel.value === 'versions') nextTick(() => assistantRef.value?.refreshVersions?.())
}
/** 功能引导打开（格式校验未选模板 → 格式排版）：目标面板未开则切过去，
 *  已开则保持——不收起，保证「先选模板」的引导闭环 */
function openRightPanel(key: 'review' | 'rewrite' | 'props' | 'versions') {
  if (key !== 'review' && (trackChanges.value || reviewRole.value === 'reviewer')) return
  activeRightPanel.value = key
  if (key === 'versions') nextTick(() => assistantRef.value?.refreshVersions?.())
}
const rightRailPanels = computed<SideRailPanel[]>(() => {
  const aiDisabled = trackChanges.value || reviewRole.value === 'reviewer'
  const hint = '修订模式下 AI 面板不可用'
  return [
    { key: 'rewrite', label: 'AI 改写', title: 'AI 改写', icon: Bot, featured: true, disabled: aiDisabled, disabledHint: hint },
    { key: 'review', label: '批注修订', title: '批注与修订', icon: MessageSquarePlus, disabled: !currentDocId.value },
    { key: 'props', label: '格式排版', title: '格式排版', icon: WandSparkles, disabled: !currentDocId.value },
    { key: 'versions', label: '版本历史', title: '版本历史', icon: History, disabled: !currentDocId.value },
  ]
})
const contentHtml = ref('')
const layoutStats = ref<PaginationStats>({
  pageCount: 1,
  lineCount: 0,
  currentPage: 1,
  currentLine: 1,
})
const selectionStats = ref({ selected: 0, total: 0 })
const currentDocId = ref('')
const docTitle = ref('')
const isOwner = ref(true) // 当前用户是否为文档所有者
const collabPermission = ref<'view' | 'edit' | null>(null)
const docMetadata = ref<Record<string, any> | null>(null)
// 文档中台导入文档：工具栏显示「定稿」按钮（保存并回传中台，生成中台新版本）
const isDocassistDoc = ref(false)
const docassistFinalizing = ref(false)

// 各保存入口只提交自己拥有的元数据键：后端 metadata 是整体替换语义，携带全量
// 快照会把其它入口（或同一文档的另一个浏览器会话）刚保存的配置用旧值覆盖——
// 曾导致页眉页脚设置反复被旧快照冲回上一个值。
function ownedMetadata(keys: string[], extra: Record<string, unknown> = {}): Record<string, any> {
  // 后端 metadata 为整体替换（doc.metadata_ = body.metadata_）：必须带全量键，
  // 只传列出的键会把 format_rules/page_margins/page_layout 等未列出的键清掉
  // ——导入文档的排版规则曾因标题/页签/边距的 partial 写入被抹掉。
  const source = docMetadata.value || {}
  const meta: Record<string, any> = { ...source }
  for (const key of keys) {
    if (source[key] !== undefined) meta[key] = source[key]
  }
  return { ...meta, ...extra }
}
const numberingMode = ref<'restart' | 'continue'>('restart')
const pageMargins = ref({ ...DEFAULT_MARGINS })
const pageLayout = ref<PageLayout>(createDefaultPageLayout())
const pageLayoutVisible = ref(false)
const docType = ref<string | null>(null)
const docStatus = ref('draft')
const isReadonly = computed(() => {
  if (docStatus.value === 'done' || isGenerating.value) return true
  if (!isOwner.value && collabPermission.value === 'view') return true
  // 送审批阅：pending 送审双方均可留痕修改；submitted 全员只读（作者只做接受/拒绝）
  if (reviewStatus.value === 'pending') return reviewRole.value === 'none'
  if (reviewStatus.value === 'submitted') return true
  return false
})
const canStartReview = computed(() => !isReadonly.value && (isOwner.value || collabPermission.value === 'edit'))
const canResolveReview = computed(() => isOwner.value && reviewStatus.value === 'submitted')
const isGenerating = ref(false)
const genDone = ref(false)
const genElapsed = ref(0)
const genTokenUsage = ref<{ total_tokens: number; prompt_tokens?: number; completion_tokens?: number } | null>(null)
let genTimerHandle: ReturnType<typeof setInterval> | null = null

// ---- Format template state ----
const formatTemplates = ref<FormatTemplate[]>([])
// pendingRules: 面板暂存规则（选择模板/编辑属性时更新，不立即影响编辑器）
const pendingFormatRules = ref<FormatStyleRules | undefined>(undefined)
// activeRules: 编辑器已生效的规则（仅点击"一键排版"时同步）
const currentFormatRules = ref<FormatStyleRules | undefined>(undefined)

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
  // 不自动排版、不自动保存 — 仅更新面板暂存状态
}

// ── 一键排版进度遮罩（圆环进度 + 成功动效，替代原 ElMessage 提示） ──
const formatProgress = ref({ visible: false, done: false, startedAt: 0, estimateMs: 1200 })
let layoutSettledResolver: (() => void) | null = null

/** 编辑器布局静默信号（分页事务停 300ms）：排版视为完成 */
function handleLayoutSettled() {
  layoutSettledResolver?.()
  layoutSettledResolver = null
}

function handleFormatFinished() {
  formatProgress.value.visible = false
}

// ── 成分识别与改判（格式排版面板）：识别结果来自 Gov 识别引擎，改判后由 Gov 立即重排 ──
const structurePreview = ref<Array<{ index: number; text: string; role: string; confidence: number }>>([])
const structureLoading = ref(false)
/** 本文档已选定的排版模板 id（仅用户在模板选择器中显式选定后写入，
 *  并持久化到 metadata.format_template_id）：格式校验的基准与重开恢复依据 */
const selectedFormatTemplateId = ref('')
/** 用户显式选择排版模板：记录 id 并落库（metadata 整体替换，需全量合并）。
 *  未显式选择过的文档（含旧文档已存 format_rules）格式校验一律要求先选模板 */
function handleTemplateSelected(id: string) {
  selectedFormatTemplateId.value = id
  const meta = { ...(docMetadata.value || {}), format_template_id: id }
  docMetadata.value = meta
  if (currentDocId.value && isOwner.value) {
    updateDocument(currentDocId.value, { metadata: meta }).catch(() => {
      /* 落库失败不阻断排版：随下次保存兜底写入 */
    })
  }
}
function refreshStructurePreview() {
  if (structureLoading.value) return
  structureLoading.value = true
  try {
    structurePreview.value = editorRef.value?.getStructurePreview?.() || []
  } finally {
    structureLoading.value = false
  }
}
/** 采样各元素段实际样式（字体/字号/行高等）写入面板暂存规则——面板此前显示
 *  模板/默认值（将应用的样式），与文档真实样式脱节；同步后「所见即规则」，
 *  保存模板/一键排版不再改变文档字号 */
/** 识别后面板回收重开：activeRightPanel 的写入必然引发本组件重渲染，
 *  面板以最新识别数据整体重挂载（跨插槽增量渲染在该链路不可靠）。 */
function handleRecyclePanel() {
  const pane = activeRightPanel.value
  activeRightPanel.value = null
  nextTick(() => {
    if (activeRightPanel.value === null) activeRightPanel.value = pane || 'props'
  })
}
function handleSyncActualStyles() {
  const actual = editorRef.value?.getElementStylesFromContent?.()
  if (actual && Object.keys(actual).length) {
    handleFormatRulesChange({ ...(pendingFormatRules.value || {}), ...actual })
    assistantRef.value?.applyRecognitionResult?.({ styles: actual })
  }
}
/** 识别文本块：除成分归属外，同时同步实际样式（见 handleSyncActualStyles）。
 *  结果经 exposed 直传面板——跨插槽 props 链路在部分场景渲染不跟随，
 *  直传保证识别块与元素段就地可见。 */
function handleRecognizeStructure() {
  refreshStructurePreview()
  const actual = editorRef.value?.getElementStylesFromContent?.() || null
  if (actual && Object.keys(actual).length) {
    handleFormatRulesChange({ ...(pendingFormatRules.value || {}), ...actual })
  }
  assistantRef.value?.applyRecognitionResult?.({ preview: structurePreview.value, styles: actual })
  // 识别结果只被插槽链（SidePanelRail→AssistantPanel）读取，该链路的调度在
  // 部分环境下不触发；layoutStats 是 EditorPage 模板直接读取的 ref，写入
  // 必然引发本组件重渲染、重建插槽内容，把结果送达面板。值不变，无视觉扰动。
  layoutStats.value = { ...layoutStats.value }
}
function handleReassignComponent(payload: { index: number; role: string }) {
  editorRef.value?.reassignComponent?.(payload.index, payload.role as never)
  refreshStructurePreview()
}

async function handleOneClickFormat() {
  if (formatProgress.value.visible) return // 进行中防重入
  // 未选模板时按文体组默认：公文/事务 → GB/T；通用 → 商务风
  const rules = pendingFormatRules.value || groupDefaultRules.value
  if (!rules) return
  currentFormatRules.value = rules
  // 预估时长按正文量（实测约 0.22ms/字，万字 ~2.2s），下限 0.9s / 上限 8s
  const textLen = (contentHtml.value || '').replace(/<[^>]+>/g, '').length
  formatProgress.value = {
    visible: true,
    done: false,
    startedAt: Date.now(),
    estimateMs: Math.min(8000, Math.max(900, Math.round(textLen * 0.22))),
  }
  await nextTick()
  // 完成信号：分页布局静默事件；短文档排版后若无分页变化则超时兜底
  const settled = new Promise<void>(resolve => {
    layoutSettledResolver = resolve
  })
  const timeoutMs = Math.max(2500, formatProgress.value.estimateMs + 1500)
  const timeout = new Promise<void>(resolve => setTimeout(resolve, timeoutMs))
  editorRef.value?.applyFormatTemplate?.()
  await Promise.race([settled, timeout])
  await nextTick()
  formatProgress.value.done = true
}

/** 通用写作文档生成完成后自动套用商务风默认排版（黑体标题+宋体小四正文）。
 *  公文/事务文书维持 GB/T 基底不自动套；已有 format_rules 的文档不覆盖。
 *  页边距仅在用户从未自定义时同步为通用默认（Word 常规 2.54/3.18cm）。 */
async function autoApplyGeneralFormat() {
  if (docTypeGroup(docType.value) !== 'general') return
  const meta = (docMetadata.value || {}) as Record<string, any>
  if (meta.format_rules) return
  currentFormatRules.value = pendingFormatRules.value ? { ...pendingFormatRules.value } : { ...groupDefaultRules.value }
  pendingFormatRules.value = currentFormatRules.value
  const marginsPatch: Record<string, any> = {}
  if (!meta.page_margins) {
    pageMargins.value = { ...GENERAL_MARGINS }
    marginsPatch.page_margins = pageMargins.value
  }
  await nextTick()
  editorRef.value?.applyFormatTemplate?.()
  dirty.value = true
  if (currentDocId.value && isOwner.value) {
    try {
      // 后端 metadata 为整体替换：全量合并（含 _schema/_title 等属性键与刚写入
      // 的 doc_title），partial 更新会把未列出的键清掉
      const fullMeta = { ...docMetadata.value, format_rules: currentFormatRules.value, ...marginsPatch }
      await updateDocument(currentDocId.value, { metadata: fullMeta })
      docMetadata.value = fullMeta
    } catch {
      /* 持久化失败不阻断：format_rules 随自动保存兜底落库 */
    }
  }
}

// ---- Document properties (公文类型 + 动态属性) ----

interface PropField {
  name: string
  label: string
  type: 'string' | 'textarea' | 'date'
}

// 兜底属性字段按文体组：公文/事务给机关三件套；通用写作给内容要点
// （此前通用类型拿不到模板时也回落主送/发文机关，属公文残留）
const DEFAULT_PROP_FIELDS = computed<PropField[]>(() =>
  docTypeGroup(selectedDocType.value) === 'general'
    ? [{ name: 'key_points', label: '内容要点', type: 'textarea' }]
    : [
        { name: 'recipient', label: '主送机关', type: 'string' },
        { name: 'sender', label: '发文机关', type: 'string' },
        { name: 'date', label: '发文日期', type: 'date' },
      ],
)

const propFields = ref<PropField[]>([])
const propData = ref<Record<string, string>>({})
const selectedDocType = ref<string | null>(null)

/** 未登记的历史 doc_type 兜底展示：不在类型表中的非空值不裸显英文码 */
const unknownDocTypeOption = computed(() => {
  const code = selectedDocType.value
  if (!code || DOC_TYPE_OPTIONS.some(opt => opt.code === code)) return null
  return { code, label: `${docTypeName(code)}（未登记类型）` }
})
const typeOptions = computed(() => [{ code: '', name: '未指定' }, ...DOC_TYPE_OPTIONS])

// 文体包：公文专属字段（主送/发文机关）仅公文文体显示；未指定类型按通用处理
const GOV_ONLY_FIELDS = new Set(['recipient', 'sender'])
const isGovDoc = computed(() => isGovDocType(selectedDocType.value))
const visiblePropFields = computed(() => (isGovDoc.value ? propFields.value : propFields.value.filter(f => !GOV_ONLY_FIELDS.has(f.name))))

// 按文体组取默认排版：公文/事务 → GB/T 9704；通用写作 → 商务风。
// 供编辑器 applyFormatTemplate 兜底与「一键排版」未选模板时使用。
const groupDefaultRules = computed<FormatStyleRules>(() => defaultFormatRulesForGroup(docTypeGroup(selectedDocType.value)))

function applyFields(fields: PropField[], existingData?: Record<string, string>) {
  propFields.value = fields
  const data: Record<string, string> = {}
  for (const field of fields) {
    data[field.name] = existingData?.[field.name] || ''
  }
  propData.value = data
}

async function handleDocTypeChangeFromOutline(code: string | null) {
  selectedDocType.value = code || null
  docType.value = code || null

  // Persist doc_type to server（仅所有者）。清空须发空串：undefined 会被 JSON
  // 序列化丢弃，后端「非 None 才写入」导致类型永远清不掉
  if (currentDocId.value && isOwner.value) {
    try {
      await updateDocument(currentDocId.value, { doc_type: code || '' })
    } catch {
      /* ignore */
    }
  }

  if (!code) {
    applyFields(DEFAULT_PROP_FIELDS.value, propData.value)
    await savePropChanges()
    return
  }

  try {
    const res = await getTemplate(code)
    const schema = res.data.attribute_schema || []
    const fields = schema.filter((f: { name: string }) => f.name !== 'title').map((f: { name: string; label: string; type: string }) => ({ name: f.name, label: f.label, type: f.type as PropField['type'] }))
    applyFields(fields.length > 0 ? fields : DEFAULT_PROP_FIELDS.value, propData.value)
    await savePropChanges()
  } catch {
    applyFields(DEFAULT_PROP_FIELDS.value, propData.value)
  }
}

async function savePropChanges() {
  if (!currentDocId.value || !isOwner.value) return
  const metadata: Record<string, any> = { ...ownedMetadata(['_schema']), ...propData.value }
  if (propFields.value.length > 0) {
    metadata._schema = JSON.stringify(propFields.value)
  }
  try {
    await updateDocument(currentDocId.value, { metadata })
  } catch {
    ElMessage.error('属性保存失败')
  }
}

// Sync selectedDocType from docType（须先于属性推导 watcher：_schema 为空时
// 兜底字段按文体组回落，依赖此时 selectedDocType 已是文档真实类型）
watch(
  () => docType.value,
  t => {
    if (t !== selectedDocType.value) {
      selectedDocType.value = t || null
    }
  },
  { immediate: true },
)

// Sync propFields/propData from loaded metadata
watch(
  () => docMetadata.value,
  meta => {
    if (!meta) {
      if (!selectedDocType.value) {
        propFields.value = [...DEFAULT_PROP_FIELDS.value]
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
        propFields.value = [...DEFAULT_PROP_FIELDS.value]
      }
      if (propFields.value.length === 0) {
        propFields.value = [...DEFAULT_PROP_FIELDS.value]
      }
    } else {
      // 内部键（版式/协同/开放 API 标记等）与非原始值绝不渲染成属性字段
      propFields.value = derivePropFieldsFromMetadata(meta)
      if (propFields.value.length === 0) {
        propFields.value = [...DEFAULT_PROP_FIELDS.value]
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

// ---- Layout state (persisted) ----

/** 规范化 format_rules 中的 fontSize：去除旧数据的 "pt" 后缀 */
function normalizeRulesFontSize(rules: FormatStyleRules | undefined): FormatStyleRules | undefined {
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

interface LayoutState {
  outlineVisible: boolean
  assistantVisible: boolean
}

function loadLayout(): LayoutState {
  const defaults: LayoutState = {
    outlineVisible: window.innerWidth >= 1200,
    assistantVisible: window.innerWidth >= 1600,
  }
  try {
    const raw = localStorage.getItem(LAYOUT_KEY)
    if (raw) return { ...defaults, ...JSON.parse(raw) }
  } catch {
    /* ignore */
  }
  return defaults
}

const initialLayout = loadLayout()
const outlineVisible = ref<boolean>(initialLayout.outlineVisible)
// 大纲 scroll-spy：编辑器滚动时高亮的当前节下标（-1 = 无）
const outlineActiveIndex = ref(-1)
void initialLayout.assistantVisible // 兼容计算属性接管，保留布局读取
watch([outlineVisible, assistantVisible], () => {
  try {
    localStorage.setItem(
      LAYOUT_KEY,
      JSON.stringify({
        outlineVisible: outlineVisible.value,
        assistantVisible: assistantVisible.value,
      }),
    )
  } catch {
    /* ignore */
  }
})

// ---- View state ----
const showDocList = ref(true)

function openRewritePanel() {
  toggleRightPanel('rewrite')
}

// 大纲跳转：定位到编辑器内对应标题
function handleOutlineJump(index: number) {
  editorRef.value?.scrollToHeading?.(index)
}

// ---- 一键套红（版头/版记要素） ----
const redHeaderVisible = ref(false)
const redHeaderForm = ref({ org: '', docNo: '', secret: '', urgent: '', signer: '', copyTo: '', printer: '', printDate: '' })

function handleApplyRedHeader() {
  const form = redHeaderForm.value
  editorRef.value?.applyGovHeader?.({
    org: form.org.trim(),
    docNo: form.docNo.trim() || undefined,
    secret: form.secret.trim() || undefined,
    urgent: form.urgent.trim() || undefined,
    signer: form.signer.trim() || undefined,
  })
  editorRef.value?.applyGovFooter?.({
    copyTo: form.copyTo.trim() || undefined,
    printer: form.printer.trim() || undefined,
    printDate: form.printDate.trim() || undefined,
  })
  redHeaderVisible.value = false
  ElMessage.success('已套用版头与版记')
}

// ---- Shortcut hint visibility ----
// 不再自动弹出：仅点击状态栏「快捷键」按钮时显示（此前每次进编辑器都会
// 自动浮出右下角面板，5 秒只是变暗不收起，用户反馈异常出现）
const shortcutVisible = ref(false)

// 返回文档列表时自动关闭快捷键弹窗
watch(showDocList, v => {
  if (v) shortcutVisible.value = false
})

// ---- Title auto-detection ----
const titleManuallyEdited = ref(false)

// ---- Diff mode ----
const diffMode = ref(false)
const diffResult = ref<DiffResult | null>(null)
const originalContentBeforeRewrite = ref('')
const preDiffContentHtml = ref('') // content right before each diff application
const diffUndoStack = ref<{ html: string; diff: DiffResult }[]>([]) // stack for Ctrl+Z back to diff

let loading = false
let titleSyncTimer: ReturnType<typeof setTimeout> | null = null
const savingLock = ref(false)
const loadedBaseline = ref('')
const versionBaseline = ref('')
// backToList 收口 URL 时会再触发一次 onBeforeRouteLeave；保存兜底已做过，置位跳过以免二次弹框
let bypassLeaveGuard = false

// ---- 页面几何持久化（阶段3 composable 化）：节几何更新与 350ms 防抖落库 ----
const { handlePageMarginsChange, handleSetSectionGeometry, handlePageLayoutChange, persistPageLayout, flushPageLayoutSave, cancelPageLayoutSave } = usePageLayoutSync({
  currentDocId,
  isOwner,
  docMetadata,
  pageMargins,
  pageLayout,
  ownedMetadata,
})

// ---- 保存链路（阶段3 composable 化）：自动保存/保存/导出/打印/中台定稿 ----
const { saveStatusObj, dirty, titleDirty, fmtTime, onContentChange, autoSaveEligible, resetFormatRulesSync, cancelAutoSave, doSave, handleSave, handleExport, handleExportPdf, handleExportOfd, handlePrint, handlePrintPreview, handleDocassistFinalize, handleTitleDetected } = useEditorPageSave({
  editorRef,
  currentDocId,
  contentHtml,
  docTitle,
  isOwner,
  loading: () => loading,
  isGenerating,
  diffMode,
  isReadonly,
  trackChanges,
  activeReview,
  collabPermission,
  currentFormatRules,
  docMetadata,
  pageMargins,
  pageLayout,
  numberingMode,
  titleManuallyEdited: () => titleManuallyEdited.value,
  loadedBaseline,
  versionBaseline,
  saveTrackChanges,
  refreshOrphanComments,
  flushPageLayoutSave,
  assistantRef,
  docassistFinalizing,
  savingLock,
})

const { handleImport } = useEditorPageImport({
  currentDocId,
  contentHtml,
  loadedBaseline,
  versionBaseline,
  docTitle,
  docMetadata,
  numberingMode,
  pageMargins,
  pageLayout,
  currentFormatRules,
  pendingFormatRules,
  titleManuallyEdited,
  showDocList,
  saveStatusObj,
  dirty,
  titleDirty,
  fmtTime,
  flushPageLayoutSave,
  normalizeRulesFontSize,
  loadPageLayoutWithGeometry,
  activeDocKey: ACTIVE_DOC_KEY,
})

// ---- Mount ----
onMounted(async () => {
  const docId = route.params.id as string
  if (docId) {
    try {
      await loadDocument(docId)
      localStorage.setItem(ACTIVE_DOC_KEY, docId)
    } catch (e) {
      console.error('[EditorPage] loadDocument failed:', e)
      showDocList.value = true
    }
  } else {
    const savedId = localStorage.getItem(ACTIVE_DOC_KEY)
    if (savedId) {
      try {
        await loadDocument(savedId)
      } catch (e) {
        console.error('[EditorPage] loadDocument(savedId) failed:', e)
        localStorage.removeItem(ACTIVE_DOC_KEY)
        showDocList.value = true
      }
    } else {
      showDocList.value = true
    }
  }

  // Check for pending generation from GenerationPage
  await checkPendingGeneration()

  // Load format templates
  await fetchFormatTemplates()

  window.addEventListener('beforeunload', beforeUnloadHandler)
  window.addEventListener('keydown', pageKeyHandler)
})

// ---- Generation streaming ----
function startGenTimer() {
  genElapsed.value = 0
  genTimerHandle = setInterval(() => {
    genElapsed.value++
  }, 1000)
}
function stopGenTimer() {
  if (genTimerHandle) {
    clearInterval(genTimerHandle)
    genTimerHandle = null
  }
}

async function checkPendingGeneration() {
  const raw = sessionStorage.getItem(PENDING_GENERATION_KEY)
  if (!raw) return

  let pending: { docId: string; templateCode: string; attributes: Record<string, string>; options: { length?: string; formality?: string; detail_level?: string; lock_titles?: boolean; custom_requirements?: string } }
  try {
    pending = JSON.parse(raw)
  } catch {
    sessionStorage.removeItem(PENDING_GENERATION_KEY)
    return
  }

  // Clear immediately to prevent re-triggering
  sessionStorage.removeItem(PENDING_GENERATION_KEY)

  // Verify this is the right document
  if (pending.docId !== currentDocId.value) return

  isGenerating.value = true
  genDone.value = false
  genTokenUsage.value = null
  startGenTimer()
  saveStatusObj.value = { type: 'saving', text: 'AI 正在生成...' }
  let accumulated = ''

  try {
    const response = await generateStream(pending.templateCode, pending.attributes, pending.options)

    if (!response.ok) {
      const errText = await response.text().catch(() => '')
      ElMessage.error(response.status === 401 ? '登录已过期，请重新登录' : errText || `请求失败 (${response.status})`)
      return
    }

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()
    if (!reader) return

    // SSE 事件行可能被网络 chunk 截断。先缓冲到完整行再解析，否则
    // usage / replace_all 等 JSON 事件被截半时 JSON.parse 失败，会落入
    // fallback 被当作正文拼入文档（历史上已造成 usage JSON 残留在正文）。
    let buffer = ''
    const handleLine = (line: string) => {
      if (!line.startsWith('data: ') || line === 'data: [DONE]') return
      const payload = line.slice(6)
      if (!payload) return
      // Try JSON-encoded SSE chunks (current backend format)
      try {
        const parsed = JSON.parse(payload)
        // Backend post-processing: replace entire accumulated content
        if (parsed.type === 'replace_all' && parsed.content !== undefined) {
          accumulated = parsed.content
          return
        }
        // Usage event
        if (parsed.type === 'usage' && parsed.usage) {
          genTokenUsage.value = parsed.usage
          return
        }
        // OpenAI-compatible chunk format
        const content = parsed?.choices?.[0]?.delta?.content
        if (content) {
          accumulated += content
        }
        return
      } catch {
        /* not JSON */
      }
      // Fallback: raw text (legacy / edge case)。任何以 { 开头的残留 JSON
      // （如截断的 usage 事件）都不属于正文，一律丢弃。
      if (/^\s*\{/.test(payload)) return
      if (payload.startsWith('__REPLACE_ALL__')) {
        accumulated = payload.slice('__REPLACE_ALL__'.length)
        return
      }
      accumulated += payload
    }
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) handleLine(line)

      // Stream content into editor progressively
      if (accumulated) {
        contentHtml.value = accumulated
      }
    }
    // flush：流结束时若服务端最后一行未以 \n 结尾，补处理残留行。
    // 先 decoder.decode() 无参 flush，把 chunk 边界截断的多字节字符补全。
    buffer += decoder.decode()
    if (buffer.trim()) {
      handleLine(buffer)
      if (accumulated) {
        contentHtml.value = accumulated
      }
    }

    // Finalize with cleaned content
    if (accumulated) {
      contentHtml.value = accumulated
      await saveContent(currentDocId.value, accumulated, 'ai_generate')
      loadedBaseline.value = accumulated
      versionBaseline.value = accumulated
      dirty.value = false

      // Detect title from generated HTML（实体解码+空格归一，避免文件名出现 &nbsp;）
      const detectedTitle = extractH1Title(accumulated)
      if (detectedTitle) {
        // 文件名仅在"未命名文档"时更新
        if (docTitle.value === '未命名文档') {
          docTitle.value = detectedTitle
          await updateDocument(currentDocId.value, { title: detectedTitle })
        }
        // 公文标题始终写入 metadata。后端 metadata 为整体替换：须全量合并
        // （保住 _schema/表单属性键），否则 partial 更新会把未列出的键清掉
        const titleMeta = { ...(docMetadata.value || {}), doc_title: detectedTitle }
        await updateDocument(currentDocId.value, { metadata: titleMeta })
        docMetadata.value = titleMeta
      }

      // 通用写作文档自动套商务风排版（见 autoApplyGeneralFormat；公文/事务不动）
      await autoApplyGeneralFormat()

      saveStatusObj.value = { type: 'saved', text: `生成完成 ${fmtTime()}` }

      saveStatusObj.value = { type: 'saved', text: `生成完成 ${fmtTime()}` }
      genDone.value = true
      ElMessage.success('AI 写作完成')
    }
  } catch {
    ElMessage.error('生成失败，请检查网络或 AI 服务')
    saveStatusObj.value = { type: 'dirty', text: '生成失败' }
  } finally {
    stopGenTimer()
    isGenerating.value = false
  }
}

onBeforeUnmount(() => {
  stopGenTimer()
  if (titleSyncTimer) clearTimeout(titleSyncTimer)
  window.removeEventListener('beforeunload', beforeUnloadHandler)
  window.removeEventListener('keydown', pageKeyHandler)
  cancelAutoSave()
  cancelPageLayoutSave()
})

// ---- beforeunload ----
function beforeUnloadHandler(e: BeforeUnloadEvent) {
  if (((dirty.value || contentHtml.value !== versionBaseline.value) && currentDocId.value) || isGenerating.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}

// ---- Route leave guard ----
onBeforeRouteLeave(async (_to, _from, next) => {
  if (bypassLeaveGuard) {
    next()
    return
  }
  if (isGenerating.value) {
    try {
      await ElMessageBox.confirm('AI 正在生成文稿，确定离开吗？离开后生成内容将丢失。', '提示', {
        type: 'warning',
        confirmButtonText: '离开',
        cancelButtonText: '留下',
      })
      next()
    } catch {
      next(false)
    }
    return
  }
  if (await flushUnsavedChanges('当前文档有未保存的修改，确定离开吗？离开前可 Ctrl+S 立即保存。', '离开')) {
    next()
  } else {
    next(false)
  }
})

// ---- Page-level shortcuts ----
function pageKeyHandler(e: KeyboardEvent) {
  const meta = e.ctrlKey || e.metaKey
  if (!meta) return
  if (e.altKey) return
  // Ctrl+S at page level (when focus is outside editor)
  if (e.key === 's' || e.key === 'S') {
    e.preventDefault()
    if (currentDocId.value && !diffMode.value) handleSave()
    return
  }
  // Ctrl+P → print
  if (e.key === 'p' || e.key === 'P') {
    e.preventDefault()
    if (currentDocId.value) handlePrint()
    return
  }
  // Ctrl+H → find & replace
  if (e.key === 'h' || e.key === 'H') {
    e.preventDefault()
    if (currentDocId.value) editorRef.value?.toggleFindReplace()
    return
  }
  // Ctrl+Z: undo last diff decision (during or after diff mode)
  if (e.key === 'z' || e.key === 'Z') {
    if (!e.shiftKey && diffUndoStack.value.length > 0) {
      e.preventDefault()
      handleDiffUndo()
      return
    }
  }
  if (e.key === '\\') {
    e.preventDefault()
    outlineVisible.value = !outlineVisible.value
    return
  }
  if (e.key === '.') {
    e.preventDefault()
    // 批阅人不展示助手栏；修订模式下助手不可用
    if (reviewRole.value !== 'reviewer' && !trackChanges.value) assistantVisible.value = !assistantVisible.value
    return
  }
}

// ---- Document loading ----
async function loadDocument(id: string) {
  loading = true
  // 切换文档时取消旧文档的待触发自动保存，避免旧定时器把新内容存进旧基线判断
  cancelAutoSave()
  await flushPageLayoutSave()
  resetFormatRulesSync()
  try {
    const res = await getDocument(id)
    currentDocId.value = res.data.id
    contentHtml.value = res.data.content_html || ''
    loadedBaseline.value = res.data.content_html || ''
    versionBaseline.value = res.data.content_html || ''
    docTitle.value = res.data.title || ''
    isOwner.value = res.data.is_owner ?? true
    // 文档中台导入文档：工具栏显示「定稿」按钮（保存并回传中台）
    isDocassistDoc.value = res.data.source === 'docassist' && !!res.data.external_id
    const currentUserId = userStore.user?.id
    const currentCollaborator = (res.data.collaborators || []).find(item => item.user_id === currentUserId)
    // 非所有者若未在协作者列表中找到自身，UI 也按只读处理，避免权限信息缺失时误开放编辑。
    collabPermission.value = isOwner.value ? null : currentCollaborator?.permission === 'edit' ? 'edit' : 'view'
    docStatus.value = res.data.status || 'draft'
    docMetadata.value = res.data.metadata || null
    numberingMode.value = (res.data.metadata as Record<string, any>)?.numbering_mode === 'continue' ? 'continue' : 'restart'
    pageMargins.value = (res.data.metadata as Record<string, any>)?.page_margins ?? { ...DEFAULT_MARGINS }
    pageLayout.value = loadPageLayoutWithGeometry(res.data.metadata as Record<string, any> | null)
    const loadedRules = normalizeRulesFontSize((res.data.metadata as Record<string, any>)?.format_rules ?? undefined)
    currentFormatRules.value = loadedRules
    pendingFormatRules.value = loadedRules
    // 恢复显式选择过的排版模板（格式校验门控依据）；未选择过的文档保持空，
    // 校验时提示先选模板——已存的 format_rules 不代表用户选择过模板
    selectedFormatTemplateId.value = (res.data.metadata as Record<string, any>)?.format_template_id || ''
    // 通用写作文档无已存排版时，面板默认选中商务风（不自动改内容，
    // 点「一键排版」即套用）；公文/事务维持 GB/T 基底
    if (!loadedRules && docTypeGroup(res.data.doc_type) === 'general') {
      pendingFormatRules.value = { ...GENERAL_DEFAULT_RULES }
    }
    docType.value = res.data.doc_type || null
    manualTrack.value = false
    await refreshActiveReview()
    reviewViewMode.value = 'markup'
    // pending：送审双方共用本轮修订稿，载入最新留痕稿继续（跨会话恢复现场/互见对方修改）
    if (reviewStatus.value === 'pending' && reviewRole.value !== 'none') {
      await loadLatestPendingTrack()
    }
    // submitted 待处理：作者端加载修订稿展示留痕
    if (reviewStatus.value === 'submitted' && (reviewRole.value === 'requester' || canResolveReview.value) && activeReview.value?.track_version_id) {
      await loadTrackContentForReview()
    }
    // 活跃送审单存在时右边栏自动切到审阅栏
    if (activeReview.value) reviewVisible.value = true
    titleManuallyEdited.value = false
    showDocList.value = false
    await loadComments()
    saveStatusObj.value = isReadonly.value ? { type: 'idle', text: '只读模式' } : { type: 'idle', text: '' }
  } finally {
    setTimeout(() => {
      dirty.value = false
      titleDirty.value = false
      loading = false
    }, 100)
  }
}

async function loadComments() {
  if (!currentDocId.value) {
    comments.value = []
    orphanCommentIds.value = []
    return
  }
  try {
    comments.value = (await listComments(currentDocId.value)).data
    await nextTick()
    for (const comment of comments.value) {
      editorRef.value?.setCommentResolved?.(comment.id, comment.status === 'resolved')
    }
    refreshOrphanComments()
  } catch {
    comments.value = []
    orphanCommentIds.value = []
  }
}

// 正文中带批注的文字被删除后产生孤儿批注：对失锚批注标记“原文已删除”，不自动删除
function refreshOrphanComments() {
  const anchored = new Set<string>(editorRef.value?.getCommentIds?.() || [])
  orphanCommentIds.value = comments.value.filter(c => !anchored.has(c.id)).map(c => c.id)
}

async function openCommentPrompt(quote: string) {
  if (!currentDocId.value) return
  if (!canComment.value) {
    ElMessage.warning('当前状态不可新增批注')
    return
  }
  if (!quote) {
    ElMessage.warning('请先在正文中选中需要批注的文字')
    return
  }
  try {
    const { value } = await ElMessageBox.prompt(`批注位置：${quote}`, '新增批注', {
      inputPlaceholder: '请输入批注内容',
      inputValidator: value => (value?.trim() ? true : '请输入批注内容'),
      confirmButtonText: '添加',
      cancelButtonText: '取消',
    })
    const comment = (await createComment(currentDocId.value, { content: value.trim(), quote })).data
    editorRef.value?.addComment?.(comment.id)
    comments.value.push(comment)
  } catch {
    // Prompt cancellation is an expected outcome.
  }
}

async function replyToComment(commentId: string, content: string) {
  if (!currentDocId.value) return
  const updated = (await replyComment(currentDocId.value, commentId, content)).data
  comments.value = comments.value.map(comment => (comment.id === commentId ? updated : comment))
}

async function toggleCommentStatus(comment: DocumentComment) {
  if (!currentDocId.value) return
  const status = comment.status === 'resolved' ? 'open' : 'resolved'
  const updated = (await updateCommentStatus(currentDocId.value, comment.id, status)).data
  comments.value = comments.value.map(item => (item.id === comment.id ? updated : item))
  editorRef.value?.setCommentResolved?.(comment.id, status === 'resolved')
}

async function removeComment(comment: DocumentComment) {
  if (!currentDocId.value) return
  await deleteComment(currentDocId.value, comment.id)
  comments.value = comments.value.filter(item => item.id !== comment.id)
  editorRef.value?.removeComment?.(comment.id)
}

// ---- Document list handlers ----
function handleOpenDocument(id: string) {
  localStorage.setItem(ACTIVE_DOC_KEY, id)
  router.push(`/editor/${id}`)
  loadDocument(id)
}

/** 表格文档走独立编辑页（doc_type=excel，与 Univer 页同栈） */
function handleOpenSheet(id: string) {
  router.push(`/sheet/${id}`)
}

async function handleNewSheet() {
  try {
    const res = await createExcelDoc({ title: '未命名表格' })
    ElMessage.success('已创建表格')
    void router.push(`/sheet/${res.data.id}`)
  } catch {
    ElMessage.error('创建失败，请重试')
  }
}

async function handleImportSheet(file: File) {
  try {
    const base64 = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '')
      reader.onerror = () => reject(reader.error)
      reader.readAsDataURL(file)
    })
    const title = file.name.replace(/\.xlsx$/i, '') || '未命名表格'
    const res = await createExcelDoc({ title, xlsx_base64: base64 })
    ElMessage.success('已导入表格')
    void router.push(`/sheet/${res.data.id}`)
  } catch {
    ElMessage.error('导入失败，请重试')
  }
}

function handleNewFromList() {
  handleNew()
}

async function handleDeleteDocument(id: string) {
  await deleteDocument(id)
  if (localStorage.getItem(LAST_EDITED_DOC_KEY) === id) localStorage.removeItem(LAST_EDITED_DOC_KEY)
  if (id === currentDocId.value) {
    currentDocId.value = ''
    contentHtml.value = ''
    docTitle.value = ''
    docType.value = null
    docMetadata.value = null
    isDocassistDoc.value = false
    pageLayout.value = createDefaultPageLayout()
    localStorage.removeItem(ACTIVE_DOC_KEY)
    showDocList.value = true
  }
  documentListRef.value?.refresh()
  ElMessage.success('已删除')
}

/**
 * 离开前的未保存兜底：有脏内容且可自动保存时先静默落库再放行。
 * 自动保存有 3s 防抖，离开动作往往赶在定时器前——曾出现确认框还挂在
 * 屏幕上、状态栏已显示“已自动保存”的失脏弹窗。仅当保存失败或不可
 * 自动保存（如送审留痕需走修订稿保存）时才弹确认框。
 * 返回 true 表示可以离开。
 */
async function flushUnsavedChanges(message: string, confirmButtonText: string): Promise<boolean> {
  if (!((dirty.value || contentHtml.value !== versionBaseline.value) && currentDocId.value)) return true
  if (autoSaveEligible()) {
    try {
      await doSave('auto_save', { silent: true })
      return true
    } catch {
      // 落库失败 → 交给确认框兜底
    }
  }
  try {
    await ElMessageBox.confirm(message, '提示', {
      type: 'warning',
      confirmButtonText,
      cancelButtonText: '留下',
    })
    return true
  } catch {
    return false
  }
}

async function backToList() {
  if (!(await flushUnsavedChanges('当前文档有未保存的修改，返回列表前可 Ctrl+S 立即保存，确定返回吗？', '返回'))) return
  cancelAutoSave()
  // 确认返回即视为处置完未保存修改（已保存或放弃）：对齐基线，避免后续导航对同一份修改重复弹框
  if (currentDocId.value) {
    versionBaseline.value = contentHtml.value
    dirty.value = false
  }
  // 回过列表后清除续开指针——之后再进「文档写作」落在列表；同时给该文档打「最近编辑」标记
  if (currentDocId.value) localStorage.setItem(LAST_EDITED_DOC_KEY, currentDocId.value)
  localStorage.removeItem(ACTIVE_DOC_KEY)
  showDocList.value = true
  // URL 同步回列表，避免停留在 /editor/:id 时刷新页面又直接落回文档
  if (route.params.id) {
    bypassLeaveGuard = true
    try {
      await router.replace('/editor')
    } finally {
      bypassLeaveGuard = false
    }
  }
}

async function handleNumberingModeChange(mode: 'restart' | 'continue') {
  numberingMode.value = mode
  docMetadata.value = { ...(docMetadata.value || {}), numbering_mode: mode }
  if (!currentDocId.value || !isOwner.value) return
  try {
    await updateDocument(currentDocId.value, { metadata: ownedMetadata(['numbering_mode'], { numbering_mode: mode }) })
  } catch {
    /* ignore */
  }
}

function handleTitleInput() {
  // 协同者不能修改标题
  if (!isOwner.value) return
  titleManuallyEdited.value = true
  titleDirty.value = true
  scheduleTitleSync()
}
/** 页签行标题输入框的值更新（v-model 值 + 原 input 逻辑） */
function handleTitleValue(value: string) {
  docTitle.value = value
  handleTitleInput()
}

function scheduleTitleSync() {
  if (titleSyncTimer) clearTimeout(titleSyncTimer)
  titleSyncTimer = setTimeout(async () => {
    if (titleDirty.value && currentDocId.value && !loading) {
      try {
        await updateDocument(currentDocId.value, { title: docTitle.value })
        titleDirty.value = false
      } catch {
        /* keep titleDirty.value, retry on next change */
      }
    }
  }, 1000)
}

watch(docTitle, () => {
  if (loading) return
  titleDirty.value = true
})

// ---- CRUD ----
async function handleNew() {
  await flushPageLayoutSave()
  const res = await createDocument({ title: '未命名文档' })
  currentDocId.value = res.data.id
  docTitle.value = '未命名文档'
  contentHtml.value = ''
  loadedBaseline.value = ''
  versionBaseline.value = ''
  docType.value = null
  isDocassistDoc.value = false
  // 新文档不继承上一份文档的排版模板与规则：模板需重新显式选择
  // （格式校验门控、一键排版暂存规则一并复位；规则同步游标一并重置）
  resetFormatRulesSync()
  selectedFormatTemplateId.value = ''
  currentFormatRules.value = undefined
  pendingFormatRules.value = undefined
  // 新建文档默认 Word 常规页边距（上下 2.54 / 左右 3.18cm），随文档持久化；
  // 公文/事务文体在套用对应模板时按 GB/T 调整
  pageMargins.value = { ...GENERAL_MARGINS }
  docMetadata.value = { page_margins: { ...GENERAL_MARGINS } }
  try {
    await updateDocument(res.data.id, { metadata: { page_margins: { ...GENERAL_MARGINS } } })
  } catch {
    /* 持久化失败不阻塞新建，首次保存时会随 metadata 落库 */
  }
  pageLayout.value = createDefaultPageLayout()
  collabPermission.value = null
  activeReview.value = null
  titleManuallyEdited.value = false
  showDocList.value = false
  localStorage.setItem(ACTIVE_DOC_KEY, res.data.id)
  saveStatusObj.value = { type: 'idle', text: '' }
  setTimeout(() => {
    dirty.value = false
    titleDirty.value = false
  }, 100)
  ElMessage.success('已新建文档')
}

// ── 送审批阅流程动作 ──

async function refreshActiveReview() {
  if (!currentDocId.value) {
    activeReview.value = null
    return
  }
  try {
    activeReview.value = (await getActiveReview(currentDocId.value)).data || null
  } catch {
    activeReview.value = null
  }
}

// pending：取本轮（parent=送审基线）最新修订稿载入编辑器，无则保留工作稿
async function loadLatestPendingTrack() {
  const review = activeReview.value
  if (!currentDocId.value || !review?.baseline_version_id) return
  try {
    const versions = (await listVersions(currentDocId.value)).data
    const latest = versions.filter(v => v.version_type === 'track' && v.parent_version_id === review.baseline_version_id).sort((a, b) => b.version_number - a.version_number)[0]
    if (!latest) return
    const detail = (await getVersion(currentDocId.value, latest.version_number)).data
    contentHtml.value = detail.content_html || ''
    loadedBaseline.value = contentHtml.value
    versionBaseline.value = contentHtml.value
  } catch {
    /* 修订稿加载失败时保留工作稿内容 */
  }
}

// submitted 待处理：把送审单关联的修订稿载入编辑器展示留痕（只读）
async function loadTrackContentForReview() {
  const trackId = activeReview.value?.track_version_id
  if (!currentDocId.value || !trackId) return
  try {
    const versions = (await listVersions(currentDocId.value)).data
    const trackMeta = versions.find(v => v.id === trackId)
    if (!trackMeta) return
    const detail = (await getVersion(currentDocId.value, trackMeta.version_number)).data
    contentHtml.value = detail.content_html || ''
    loadedBaseline.value = contentHtml.value
    versionBaseline.value = contentHtml.value
  } catch {
    /* 修订稿加载失败时保留工作稿内容 */
  }
}

async function handleSendReview(payload: { reviewer: PickedReviewer; message: string }) {
  if (!currentDocId.value) return
  const reviewer = payload.reviewer
  try {
    const res = await sendReview(currentDocId.value, {
      reviewer_id: reviewer.kind === 'local' ? reviewer.id : undefined,
      // 主平台选人（SSO 部门树）：后端按 userNo 自动建档，与协同选协作人一致
      platform_reviewer: reviewer.kind === 'platform' ? { userNo: reviewer.userNo, username: reviewer.username, nickname: reviewer.nickname } : undefined,
      message: payload.message || undefined,
      // 送审前强制以当前内容定格基线，避免未保存内容丢失
      content_html: editorRef.value?.getHtml?.() || contentHtml.value,
    })
    activeReview.value = res.data
    dirty.value = false
    loadedBaseline.value = contentHtml.value
    versionBaseline.value = contentHtml.value
    saveStatusObj.value = { type: 'saved', text: `已送审 ${fmtTime()}` }
    ElMessage.success(`已送 ${res.data.reviewer_name || '批阅人'} 批阅，后续修改将自动留痕`)
    assistantRef.value?.refreshVersions?.()
    await loadComments()
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '送审失败'))
    await refreshActiveReview()
  }
}

async function handleCancelReview() {
  const review = activeReview.value
  if (!currentDocId.value || !review) return
  try {
    await ElMessageBox.confirm('撤回后本轮批阅作废（批阅人已保存的修订稿留在版本历史备查），确定撤回送审吗？', '撤回送审', {
      type: 'warning',
      confirmButtonText: '撤回',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await cancelReview(currentDocId.value, review.id)
    ElMessage.success('已撤回送审，文档恢复编辑')
    await loadDocument(currentDocId.value)
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '撤回失败'))
    await refreshActiveReview()
  }
}

async function handleSubmitReview() {
  const review = activeReview.value
  if (!currentDocId.value || !review) return
  try {
    await ElMessageBox.confirm('提交后将不能再修改批阅内容，等待作者处理。确定提交批阅吗？', '提交批阅', {
      type: 'warning',
      confirmButtonText: '提交',
      cancelButtonText: '再看看',
    })
  } catch {
    return
  }
  try {
    const trackedHtml = editorRef.value?.getHtml?.() || contentHtml.value
    const res = await submitReview(currentDocId.value, review.id, { content_html: trackedHtml })
    activeReview.value = res.data
    dirty.value = false
    // 同步基线，否则离开时会误报“有未保存的修改”
    loadedBaseline.value = trackedHtml
    versionBaseline.value = trackedHtml
    saveStatusObj.value = { type: 'saved', text: `批阅已提交 ${fmtTime()}` }
    ElMessage.success(res.data.track_version_id ? '批阅已提交，等待作者处理' : '已提交（已阅无修订）')
    assistantRef.value?.refreshVersions?.()
  } catch (e: any) {
    // 单已撤回或状态变更：重拉状态刷新界面
    ElMessage.error(getApiErrorMessage(e, '提交失败'))
    await refreshActiveReview()
    if (!activeReview.value) await loadDocument(currentDocId.value)
  }
}

async function saveTrackChanges() {
  if (!currentDocId.value || savingLock.value) return
  savingLock.value = true
  try {
    saveStatusObj.value = { type: 'saving', text: '保存修订稿...' }
    const trackedHtml = editorRef.value?.getHtml?.() || contentHtml.value
    await saveContent(currentDocId.value, trackedHtml, 'track_save', {
      versionType: 'track',
      // 轮次链基线由送审单定格的 baseline 承担
      parentVersionId: activeReview.value?.baseline_version_id ?? undefined,
    })
    dirty.value = false
    // 同步基线，否则离开时会误报“有未保存的修改”
    loadedBaseline.value = trackedHtml
    versionBaseline.value = trackedHtml
    saveStatusObj.value = { type: 'saved', text: `修订稿已保存 ${fmtTime()}` }
    ElMessage.success('修订稿已保存，本轮重复保存会覆盖同一版本')
    assistantRef.value?.refreshVersions?.()
    await loadComments()
  } catch (e: any) {
    if (e?.response?.status === 409) {
      // 送审已撤回或状态变更：重拉状态刷新界面
      ElMessage.warning(getApiErrorMessage(e, '送审已撤回或状态变更'))
      await refreshActiveReview()
      saveStatusObj.value = { type: 'idle', text: '' }
    } else {
      saveStatusObj.value = { type: 'dirty', text: '修订稿保存失败' }
      ElMessage.error('修订稿保存失败')
    }
  } finally {
    savingLock.value = false
  }
}

async function acceptAllTrackChanges() {
  if (!currentDocId.value) return
  // 手动修订模式（无送审单）：仅在编辑器本地落定修订，随后正常保存即可
  if (!activeReview.value) {
    try {
      await ElMessageBox.confirm('接受后全部留痕改动将并入正文。确定接受全部修订吗？', '接受全部修订', {
        type: 'warning',
        confirmButtonText: '接受',
        cancelButtonText: '取消',
      })
    } catch {
      return
    }
    editorRef.value?.acceptAllChanges?.()
    ElMessage.success('已接受全部修订，记得保存')
    return
  }
  try {
    await ElMessageBox.confirm('将接受全部修订并生成新的工作版本，本轮批阅完成。确定吗？', '接受全部修订', {
      type: 'warning',
      confirmButtonText: '接受',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    const result = (await acceptLatestTrackVersion(currentDocId.value)).data
    contentHtml.value = result.content_html
    editorRef.value?.acceptAllChanges?.()
    loadedBaseline.value = result.content_html
    versionBaseline.value = result.content_html
    dirty.value = false
    await refreshActiveReview()
    await loadComments()
    ElMessage.success(result.version_number !== null ? '已接受全部修订并生成新的工作版本' : '本轮批阅已完成（已阅无修订）')
    assistantRef.value?.refreshVersions?.()
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '接受修订失败'))
    await refreshActiveReview()
  }
}

async function handleTrackItemResolved(payload: { action: 'accept' | 'reject'; html: string; changeId: string }) {
  const review = activeReview.value
  if (!currentDocId.value || !review || review.status !== 'submitted' || !canResolveReview.value) return
  try {
    saveStatusObj.value = { type: 'saving', text: '保存逐条处理...' }
    const result = (await resolveTrackItem(currentDocId.value, payload.html, payload.action, payload.changeId)).data
    contentHtml.value = result.content_html
    loadedBaseline.value = result.content_html
    versionBaseline.value = result.content_html
    dirty.value = false
    if (result.completed) {
      await refreshActiveReview()
      await loadComments()
      saveStatusObj.value = { type: 'saved', text: `本轮批阅已完成 ${fmtTime()}` }
      ElMessage.success('逐条处理完成，已生成新的工作版本')
      assistantRef.value?.refreshVersions?.()
    } else {
      saveStatusObj.value = { type: 'saved', text: `逐条处理已保存 ${fmtTime()}` }
      ElMessage.success('已保存本次逐条处理')
    }
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '逐条处理保存失败'))
    await loadTrackContentForReview()
    saveStatusObj.value = { type: 'idle', text: '' }
  }
}

async function rejectAllTrackChanges() {
  if (!currentDocId.value) return
  // 手动修订模式（无送审单）：仅在编辑器本地回退修订
  if (!activeReview.value) {
    try {
      await ElMessageBox.confirm('拒绝后全部留痕改动将被还原。确定拒绝全部修订吗？', '拒绝全部修订', {
        type: 'warning',
        confirmButtonText: '拒绝',
        cancelButtonText: '取消',
      })
    } catch {
      return
    }
    editorRef.value?.rejectAllChanges?.()
    ElMessage.success('已拒绝全部修订，正文已还原')
    return
  }
  try {
    await ElMessageBox.confirm('将拒绝全部修订，工作版本保持不变（修订稿可在版本历史找回）。确定吗？', '拒绝全部修订', {
      type: 'warning',
      confirmButtonText: '拒绝',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    // 修订稿已在提交批阅时存入版本历史，误拒可从历史找回
    const result = (await rejectLatestTrackVersion(currentDocId.value)).data
    // 工作稿内容本就未因修订而改变，直接用后端返回的干净工作稿回填编辑器
    contentHtml.value = result.content_html
    loadedBaseline.value = result.content_html
    versionBaseline.value = result.content_html
    dirty.value = false
    await refreshActiveReview()
    await loadComments()
    ElMessage.success('已拒绝修订，工作版本保持不变（修订稿可在版本历史找回）')
    assistantRef.value?.refreshVersions?.()
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '拒绝修订失败'))
    await refreshActiveReview()
  }
}

function handleClear() {
  editorRef.value?.clear()
  // contentHtml 不在此手动置 ''：清空的 html 已由编辑器 v-model 同步回来。
  // 此前手动置 '' 与编辑器 emit 的 '<p></p>' 不一致，会触发编辑器的
  // modelValue watcher 误判「外部替换」→ 清空撤销栈 + 空文档入栈，
  // 导致清空正文后 Ctrl+Z 撤不回。
  dirty.value = true
  saveStatusObj.value = { type: 'dirty', text: '未保存更改' }
}

async function handleCopy() {
  const html = editorRef.value?.getNumberedHtml() || ''
  if (!html) {
    ElMessage.warning('没有可复制的内容')
    return
  }
  const ok = await copyRichTextToClipboard(html, editorRef.value?.getText() || '')
  if (ok) ElMessage.success('已复制全文（含格式）')
  else ElMessage.error('复制失败，请用 Ctrl+C')
}

// ---- Version History ----
async function handleVersionRestoreInline() {
  if (currentDocId.value) {
    const res = await getDocument(currentDocId.value)
    contentHtml.value = res.data.content_html || ''
    docTitle.value = res.data.title || ''
    docMetadata.value = res.data.metadata || null
    pageLayout.value = loadPageLayoutWithGeometry(res.data.metadata as Record<string, any> | null)
    saveStatusObj.value = { type: 'saved', text: `已恢复 ${fmtTime()}` }
    setTimeout(() => {
      dirty.value = false
    }, 100)
  }
}

function handleVersionCompare(versionA: number, versionB: number) {
  router.push({
    path: '/compare',
    query: {
      doc_id: currentDocId.value,
      version_a: versionA,
      version_b: versionB,
    },
  })
}

// ---- AI Rewrite + Diff Mode ----
function handleRewriteGenerated(generatedHtml: string, options?: { lockOutline?: boolean }) {
  originalContentBeforeRewrite.value = contentHtml.value
  const oldBlocks = parseHtmlToBlocks(contentHtml.value)

  const newBlocks = parseHtmlToBlocks(generatedHtml)

  // Retag new blocks to match original structure where possible.
  // When AI misses heading tags, we carry over the original tag by text similarity.
  const retaggedNewBlocks = retagBlocks(oldBlocks, newBlocks)

  let result = diffBlocks(oldBlocks, retaggedNewBlocks)
  // Preserve first block (title) — never modify it
  result = preserveFirstBlockAsEqual(result, oldBlocks, retaggedNewBlocks)
  // If "保持大纲不变" is enabled, preserve all heading blocks
  if (options?.lockOutline) {
    result = preserveAllHeadings(result, oldBlocks)
  }
  diffResult.value = result
  diffUndoStack.value = []
  diffMode.value = true
}

/**
 * Re-tag new blocks to match old block structure.
 * When AI outputs plain text, all blocks are <p>. This function tries to
 * carry over heading tags (h1, h2, ...) and other structure from the original.
 * Uses content similarity (not just positional index) to find the best match.
 */
function retagBlocks(oldBlocks: Block[], newBlocks: Block[]): Block[] {
  if (oldBlocks.length === 0 || newBlocks.length === 0) return newBlocks

  // Build a list of old heading blocks
  const oldHeadings = oldBlocks.filter(b => /^h[1-6]$/.test(b.tag))
  if (oldHeadings.length === 0) return newBlocks

  // For each new block, find the best matching old heading by text similarity
  const result = newBlocks.map(nb => {
    // Only consider retagging if the new block looks like it could be a heading
    if (nb.text.length > 100) return nb

    let bestMatch: { tag: string; html: string; score: number } | null = null
    for (const ob of oldHeadings) {
      // Quick length filter
      const lenRatio = Math.min(nb.text.length, ob.text.length) / Math.max(nb.text.length, ob.text.length)
      if (lenRatio < 0.3) continue

      const sim = bigramSim(nb.text, ob.text)
      if (sim >= 0.5 && (!bestMatch || sim > bestMatch.score)) {
        bestMatch = { tag: ob.tag, html: ob.html, score: sim }
      }
    }

    if (bestMatch) {
      const tempDiv = document.createElement('div')
      tempDiv.innerHTML = bestMatch.html
      const origEl = tempDiv.firstChild as HTMLElement
      if (origEl) {
        origEl.textContent = nb.text
        return { ...nb, tag: bestMatch.tag, text: nb.text, html: origEl.outerHTML }
      }
    }

    return nb
  })

  return result
}

/** Bigram similarity between two strings. */
function bigramSim(a: string, b: string): number {
  if (a === b) return 1
  if (!a.length || !b.length) return 0
  const bigramsA = new Set<string>()
  for (let i = 0; i < a.length - 1; i++) bigramsA.add(a.substring(i, i + 2))
  let overlap = 0
  for (let i = 0; i < b.length - 1; i++) {
    if (bigramsA.has(b.substring(i, i + 2))) overlap++
  }
  return (2 * overlap) / (a.length - 1 + b.length - 1)
}

function handleDiffAccept(changeId: string) {
  if (!diffResult.value) return
  // Save current state for undo
  diffUndoStack.value.push({
    html: contentHtml.value,
    diff: JSON.parse(JSON.stringify(diffResult.value)),
  })
  diffResult.value = applyAcceptReject(diffResult.value, changeId, 'accept')
  applyResolvedDiff()
}

function handleDiffReject(changeId: string) {
  if (!diffResult.value) return
  // Save current state for undo
  diffUndoStack.value.push({
    html: contentHtml.value,
    diff: JSON.parse(JSON.stringify(diffResult.value)),
  })
  diffResult.value = applyAcceptReject(diffResult.value, changeId, 'reject')
  applyResolvedDiff()
}

function handleDiffAcceptAll() {
  if (!diffResult.value) return
  diffUndoStack.value.push({
    html: contentHtml.value,
    diff: JSON.parse(JSON.stringify(diffResult.value)),
  })
  // Accept all pending changes
  for (const block of diffResult.value.blocks) {
    if (block.type !== 'equal' && block.accepted === null) {
      block.accepted = true
    }
  }
  applyResolvedDiff()
}

function handleDiffRejectAll() {
  if (!diffResult.value) return
  diffUndoStack.value.push({
    html: contentHtml.value,
    diff: JSON.parse(JSON.stringify(diffResult.value)),
  })
  // Reject all = restore original content, exit diff
  contentHtml.value = originalContentBeforeRewrite.value
  diffMode.value = false
  diffResult.value = null
  diffUndoStack.value = []
  dirty.value = true
  saveStatusObj.value = { type: 'dirty', text: '已退回全部修改' }
}

/**
 * After an individual accept/reject, resolve the diff so far and apply to editor.
 * If all changes are decided, auto-exit diff mode.
 */
async function applyResolvedDiff() {
  if (!diffResult.value) return
  const finalHtml = resolveDiff(diffResult.value)

  if (allDecided(diffResult.value)) {
    // All changes decided — exit diff mode first, then set content after editor re-enables
    diffMode.value = false
    diffResult.value = null
    diffUndoStack.value = []
    saveStatusObj.value = { type: 'dirty', text: '已应用全部修改' }

    // Wait for editor to re-enable before writing content
    await nextTick()
    contentHtml.value = finalHtml
    dirty.value = true
    doSave()
  } else {
    contentHtml.value = finalHtml
  }
}

/**
 * Ctrl+Z during/after diff: undo the last per-item decision and go back to diff state.
 */
function handleDiffUndo() {
  if (diffUndoStack.value.length === 0) return
  const prev = diffUndoStack.value.pop()!
  // If we already exited diff mode, re-enter it
  if (!diffMode.value) {
    diffMode.value = true
  }
  contentHtml.value = prev.html
  diffResult.value = prev.diff
  dirty.value = true
  saveStatusObj.value = { type: 'dirty', text: '已撤回操作' }
}
</script>

<style scoped>
.editor-page {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--color-bg);
  position: relative;
  overflow: hidden;
}

/* 布局壳层标题旁的文件名（Teleport 目标内） */
.titlebar-doc {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: 14px;
}

@supports not (gap: 1px) {
  /* 布局壳层标题旁的文件名（Teleport 目标内） */
  .titlebar-doc > * + * {
    margin-left: 8px;
  }
}
/* 仅状态指示（脏点/生成中）：文档名移至页签行后不再画竖线分隔 */
.titlebar-doc--status-only:not(:has(.dirty.value-dot)):not(:has(.gen-indicator)) {
  display: none;
}
.titlebar-doc--status-only:has(.gen-indicator) {
  padding-left: 14px;
  border-left: 1px solid var(--color-border-light);
}
.titlebar-doc__input {
  width: 220px;
}
.titlebar-doc__input :deep(.el-input__wrapper) {
  box-shadow: none;
  background: transparent;
  padding: 0 4px;
}
.titlebar-doc__input :deep(.el-input__wrapper.is-focus),
.titlebar-doc__input :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px var(--color-border) inset;
}
.titlebar-doc__input :deep(.el-input__inner) {
  font-size: 14px;
  height: 26px;
}
.titlebar-doc .gen-indicator {
  color: var(--color-primary);
  font-size: 12px;
  white-space: nowrap;
}

.doc-list {
  flex: 1;
  overflow-y: auto;
}

.editor-workspace {
  flex: 1;
  display: flex;
  min-height: 0;
  overflow: hidden;
}

.editor-center {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.editor-title-bar {
  padding: var(--space-2) var(--space-4);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
  display: flex;
  align-items: center;
}

.editor-title-bar > * + * {
  margin-left: var(--space-1);
}

.dirty.value-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-error);
  flex-shrink: 0;
}

/* 送审状态条 */
.review-status-strip {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-1) var(--space-4);
  background: var(--color-surface-subtle);
  border-bottom: 1px solid var(--color-border-light);
  flex-shrink: 0;
  min-height: 36px;
}

@supports not (gap: 1px) {
  /* 送审状态条 */
  .review-status-strip > * + * {
    margin-left: var(--space-2);
  }
}

.strip-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.strip-actions {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  flex-shrink: 0;
}

@supports not (gap: 1px) {
  .strip-actions > * + * {
    margin-left: var(--space-1);
  }
}

.title-input :deep(.el-input__wrapper) {
  box-shadow: none !important;
  font-size: var(--font-size-xl);
  font-weight: 600;
  padding-left: 0;
}

.title-input :deep(.el-input__inner) {
  font-size: var(--font-size-xl);
  font-weight: 600;
}

.editor-content {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  position: relative;
}

/* Responsive: auto-collapse panels on smaller widths */
@media (max-width: 1440px) {
  .width-switch :deep(.el-radio-button__inner) {
    padding-left: 10px;
    padding-right: 10px;
  }
}

/* Generation indicator */
.gen-indicator {
  display: inline-flex;
  align-items: center;
  font-size: 13px;
  color: var(--color-primary);
  font-weight: 500;
}
.red-header-group {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin: 4px 0 12px;
  padding-left: 8px;
  border-left: 3px solid var(--color-primary);
  line-height: 1.4;
}
.red-header-group + .el-form-item {
  margin-top: 0;
}

.gen-indicator > * + * {
  margin-left: 4px;
}

.gen-done {
  color: var(--color-success-text);
}

.gen-spin {
  animation: gen-spin-anim 1s linear infinite;
}

@keyframes gen-spin-anim {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

/* ── Doc props slot inside OutlinePanel ── */
.outline-doc-props {
  border-top: 1px solid var(--color-border-light);
  padding: 12px 12px 8px;
  overflow-y: auto;
  max-height: 50%;
}

.outline-props-title {
  font-size: var(--font-size-sm);
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: 8px;
}
</style>
