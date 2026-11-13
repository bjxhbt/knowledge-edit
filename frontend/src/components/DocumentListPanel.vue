<template>
  <div class="document-list-panel">
    <!-- Hero section -->
    <div class="hero-section">
      <div class="hero-content">
        <h1 class="hero-title">我的文档</h1>
        <p class="hero-desc">管理你的文档，快速创建、导入或继续编辑</p>
      </div>
      <div class="hero-actions">
        <el-button type="primary" :icon="Plus" size="large" @click="$emit('new')"><span>新建文档</span></el-button>
        <el-button :icon="Grid" size="large" @click="$emit('new-sheet')"><span>新建表格</span></el-button>
        <el-upload :show-file-list="false" accept=".docx" :before-upload="handleImportFile">
          <el-button :icon="Upload" size="large"><span>导入 DOCX</span></el-button>
        </el-upload>
        <el-upload :show-file-list="false" accept=".xlsx" :before-upload="handleImportSheetFile">
          <el-button :icon="Upload" size="large"><span>导入 XLSX</span></el-button>
        </el-upload>
        <el-button :icon="Tickets" size="large" @click="templateDialogVisible = true"><span>自定义模板</span></el-button>
      </div>
    </div>

    <!-- Stats row -->
    <div class="stats-row">
      <BaseStatCard :value="documents.length" label="全部文档" tone="primary" />
      <BaseStatCard :value="draftCount" label="草稿" />
      <BaseStatCard :value="doneCount" label="已完成" tone="success" />
      <BaseStatCard :value="recentCount" label="近7日更新" />
    </div>

    <!-- Filter bar -->
    <div class="filter-bar">
      <el-input v-model="searchKeyword" placeholder="搜索文档标题..." :prefix-icon="Search" clearable class="search-input" />
      <div class="filter-group">
        <el-select v-model="filterStatus" placeholder="状态" clearable size="default">
          <el-option label="草稿" value="draft" />
          <el-option label="已完成" value="done" />
          <el-option :label="pendingReviews.length ? `待我批阅 (${pendingReviews.length})` : '待我批阅'" value="review-pending-me" />
        </el-select>
        <el-select v-model="filterType" placeholder="类型" clearable size="default">
          <el-option v-for="t in DOC_TYPE_OPTIONS" :key="t.code" :label="t.name" :value="t.code" />
        </el-select>
        <el-select v-model="filterFormat" placeholder="格式" clearable size="default">
          <el-option label="文档" value="doc" />
          <el-option label="表格" value="excel" />
        </el-select>
        <el-select v-model="sortBy" size="default">
          <el-option label="最近修改" value="updated" />
          <el-option label="最近创建" value="created" />
          <el-option label="标题排序" value="title" />
        </el-select>
      </div>
    </div>

    <!-- Document list (row-based) -->
    <div v-loading="loading" class="doc-list-container">
      <div v-if="filteredDocuments.length === 0 && !loading" class="empty-state">
        <el-icon :size="48" color="var(--color-text-placeholder)"><FolderOpened /></el-icon>
        <p>暂无文档</p>
        <el-button type="primary" @click="$emit('new')">创建第一篇文档</el-button>
      </div>

      <div v-for="doc in filteredDocuments" :key="doc.id" class="doc-row" @click="handleRowClick(doc)">
        <!-- Left: icon + info -->
        <div class="row-main">
          <div class="row-icon" :class="'icon-' + (doc.status || 'draft')">
            <el-icon :size="20"><Document /></el-icon>
          </div>
          <div class="row-info">
            <span class="row-title">{{ doc.title || '未命名文档' }}</span>
            <span v-if="doc.metadata?.doc_title && doc.metadata.doc_title !== doc.title" class="row-doc-title">{{ doc.metadata.doc_title }}</span>
            <div class="row-meta">
              <!-- 最近编辑标记：上一次从编辑器返回列表时正在编辑的文档 -->
              <el-tag v-if="doc.id === lastEditedDocId" size="small" effect="plain" type="primary" round class="meta-tag">最近编辑</el-tag>
              <el-tag size="small" effect="plain" round class="meta-tag" :title="doc.source === 'docassist' ? doc.external_path || '' : ''">{{ docSourceLabel(doc) }}</el-tag>
              <el-tag v-if="doc.doc_type" size="small" effect="plain" round class="meta-tag">{{ docTypeName(doc.doc_type) }}</el-tag>
              <!-- 共享文档标签 -->
              <el-tag v-if="!doc.is_owner" size="small" effect="plain" type="warning" round class="meta-tag">共享</el-tag>
              <el-tag v-if="isReadOnlyDoc(doc)" size="small" effect="plain" type="info" round class="meta-tag">只读</el-tag>
              <!-- 送审批阅角标 -->
              <el-tag v-if="reviewTag(doc)" size="small" :type="reviewTag(doc)!.type" round class="meta-tag">{{ reviewTag(doc)!.label }}</el-tag>
              <span class="meta-time">{{ formatRelativeTime(doc.updated_at) }}</span>
              <span class="meta-date">创建于 {{ formatDate(doc.created_at) }}</span>
            </div>
          </div>
        </div>

        <!-- Right: actions -->
        <div class="row-actions" @click.stop>
          <!-- Doc type selector -->
          <el-select :model-value="doc.doc_type" placeholder="类型" clearable size="default" class="type-select" :disabled="isReadOnlyDoc(doc)" @change="(val: string) => handleTypeChange(doc, val)">
            <el-option v-for="t in DOC_TYPE_OPTIONS" :key="t.code" :label="t.name" :value="t.code" />
          </el-select>

          <!-- Status switch -->
          <el-select :model-value="doc.status" size="default" class="status-select" :disabled="isReadOnlyDoc(doc)" @change="(val: string) => handleStatusChange(doc, val)">
            <el-option label="草稿" value="draft" />
            <el-option label="已完成" value="done" />
          </el-select>

          <!-- Export -->
          <el-button :icon="Download" size="default" @click="handleExport(doc)"><span>导出</span></el-button>

          <!-- Edit / View -->
          <el-button :icon="doc.status === 'done' ? View : EditPen" size="default" type="primary" @click="$emit('open', doc.id)"
            ><span>{{ doc.status === 'done' ? '查看' : '编辑' }}</span></el-button
          >

          <!-- Delete（仅所有者可见，共享用户只能编辑文档内容） -->
          <el-popover v-if="doc.is_owner" :width="240" trigger="click" :hide-after="0" @after-leave="deleteConfirmId = ''">
            <template #reference>
              <el-button :icon="Delete" size="default" type="danger" plain><span>删除</span></el-button>
            </template>
            <div class="delete-popover">
              <div class="delete-popover-header">
                <el-icon :size="18" color="var(--el-color-danger)"><WarningFilled /></el-icon>
                <span>确认删除</span>
              </div>
              <p class="delete-popover-text">删除后无法恢复，确定要删除这篇文档吗？</p>
              <div class="delete-popover-actions">
                <el-button size="small" @click="deleteConfirmId = ''">取消</el-button>
                <el-button size="small" type="danger" @click="$emit('delete', doc.id)">确定删除</el-button>
              </div>
            </div>
          </el-popover>
        </div>
      </div>
    </div>

    <!-- Custom template management dialog -->
    <CustomTemplateDialog v-model="templateDialogVisible" @templates-updated="$emit('templates-updated')" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { listDocuments, updateDocument, exportDocx, type DocumentItem, DOC_SOURCE_LABELS } from '../api/modules/document'
import { myPendingReviews, type PendingReviewOut } from '@zhishu/editor/api/modules/review'
import { Plus, Search, Upload, EditPen, Delete, Download, Document, FolderOpened, View, WarningFilled, Tickets, Grid } from '@element-plus/icons-vue'
import { DOC_TYPE_OPTIONS, docTypeName } from '@zhishu/editor/utils/docTypes'
import CustomTemplateDialog from '../views/templates/CustomTemplateDialog.vue'
import BaseStatCard from './base/BaseStatCard.vue'
import { useUserStore } from '../stores/user'
import { formatDate, formatRelativeTime } from '../utils/date'
import { LAST_EDITED_DOC_KEY } from '../utils/editorStorage'

const emit = defineEmits<{
  (e: 'open', id: string): void
  (e: 'open-sheet', id: string): void
  (e: 'new'): void
  (e: 'new-sheet'): void
  (e: 'delete', id: string): void
  (e: 'import', file: File): void
  (e: 'import-sheet', file: File): void
  (e: 'templates-updated'): void
}>()

const loading = ref(false)
const documents = ref<DocumentItem[]>([])
const searchKeyword = ref('')
const filterStatus = ref('')
const filterType = ref('')
const filterFormat = ref('')
const sortBy = ref('updated')
const deleteConfirmId = ref('')
const templateDialogVisible = ref(false)
// 待我批阅列表（跨文档，挂载时拉取）
const pendingReviews = ref<PendingReviewOut[]>([])
const userStore = useUserStore()
// 「最近编辑」文档：返回列表时由 EditorPage 写入；面板随列表显隐重新挂载，每次都能读到最新值
const lastEditedDocId = ref(localStorage.getItem(LAST_EDITED_DOC_KEY) || '')

function isReadOnlyDoc(doc: DocumentItem) {
  const uid = userStore.user?.id
  return !doc.is_owner && !!uid && doc.collaborators?.some(c => c.user_id === uid && c.permission === 'view')
}

// Stats
const draftCount = computed(() => documents.value.filter(d => d.status === 'draft').length)
const doneCount = computed(() => documents.value.filter(d => d.status === 'done').length)
const recentCount = computed(() => {
  const week = Date.now() - 7 * 24 * 60 * 60 * 1000
  return documents.value.filter(d => new Date(d.updated_at).getTime() > week).length
})

// 送审批阅角标：按活跃单状态与我的角色展示
function reviewTag(doc: DocumentItem): { label: string; type: 'danger' | 'warning' | 'primary' | 'info' } | null {
  const review = doc.active_review
  if (!review) return null
  if (review.status === 'pending') {
    if (review.role === 'reviewer') return { label: '待我批阅', type: 'danger' }
    return { label: '批阅中', type: 'warning' }
  }
  if (review.role === 'requester') return { label: '待处理批阅', type: 'primary' }
  return { label: '已提交批阅', type: 'info' }
}

const filteredDocuments = computed(() => {
  let list = [...documents.value]

  if (searchKeyword.value) {
    const kw = searchKeyword.value.toLowerCase()
    list = list.filter(d => (d.title || '').toLowerCase().includes(kw))
  }
  if (filterStatus.value === 'review-pending-me') {
    list = list.filter(d => d.active_review?.status === 'pending' && d.active_review.role === 'reviewer')
  } else if (filterStatus.value) {
    list = list.filter(d => d.status === filterStatus.value)
  }
  if (filterType.value) {
    list = list.filter(d => d.doc_type === filterType.value)
  }
  if (filterFormat.value === 'excel') {
    list = list.filter(d => d.doc_type === 'excel')
  } else if (filterFormat.value === 'doc') {
    list = list.filter(d => d.doc_type !== 'excel')
  }

  if (sortBy.value === 'updated') {
    list.sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime())
  } else if (sortBy.value === 'created') {
    list.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
  } else if (sortBy.value === 'title') {
    list.sort((a, b) => (a.title || '').localeCompare(b.title || '', 'zh-CN'))
  }

  return list
})

onMounted(() => {
  loadDocuments()
})

async function loadDocuments() {
  loading.value = true
  try {
    const res = await listDocuments()
    documents.value = res.data
  } catch {
    documents.value = []
  } finally {
    loading.value = false
  }
  try {
    pendingReviews.value = (await myPendingReviews()).data
  } catch {
    pendingReviews.value = []
  }
}

/** 导入文件上限：docx 本体 + 内嵌图片，超限多为超清截图堆叠，先挡在入口 */
const IMPORT_MAX_MB = 20

function handleImportFile(file: File) {
  if (!/\.docx$/i.test(file.name)) {
    ElMessage.error('仅支持 .docx 文档；.doc 老格式请先用 Word/WPS 另存为 .docx')
    return false
  }
  if (file.size > IMPORT_MAX_MB * 1024 * 1024) {
    ElMessage.error(`文件超过 ${IMPORT_MAX_MB}MB 上限，请压缩内嵌图片后重试`)
    return false
  }
  emit('import', file)
  return false
}

/** xlsx 导入建表格文档：原件 base64 随建档上传，表格页首开由前端解析建稿 */
function handleImportSheetFile(file: File) {
  if (!/\.xlsx$/i.test(file.name)) {
    ElMessage.error('仅支持 .xlsx 文件；.xls 老格式请先用 Excel/WPS 另存为 .xlsx')
    return false
  }
  if (file.size > 10 * 1024 * 1024) {
    ElMessage.error('文件超过 10MB 上限')
    return false
  }
  emit('import-sheet', file)
  return false
}

function handleRowClick(doc: DocumentItem) {
  if (doc.doc_type === 'excel') emit('open-sheet', doc.id)
  else emit('open', doc.id)
}

async function handleStatusChange(doc: DocumentItem, newStatus: string) {
  try {
    await updateDocument(doc.id, { status: newStatus })
    const idx = documents.value.findIndex(d => d.id === doc.id)
    if (idx !== -1) {
      documents.value[idx] = { ...documents.value[idx], status: newStatus }
    }
    ElMessage.success(newStatus === 'done' ? '已标记为完成' : '状态已更新')
  } catch {
    ElMessage.error('状态更新失败')
  }
}

async function handleTypeChange(doc: DocumentItem, newType: string) {
  try {
    await updateDocument(doc.id, { doc_type: newType || undefined })
    const idx = documents.value.findIndex(d => d.id === doc.id)
    if (idx !== -1) {
      documents.value[idx] = { ...documents.value[idx], doc_type: newType || null }
    }
    ElMessage.success('类型已更新')
  } catch {
    ElMessage.error('类型更新失败')
  }
}

async function handleExport(doc: DocumentItem) {
  try {
    const res = await exportDocx(doc.id)
    const blob = new Blob([res.data])
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${doc.title || '文稿'}.docx`
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('导出成功')
  } catch {
    ElMessage.error('导出失败')
  }
}

/** 来源标签：文档中台 / 本地导入 / 新建（source 缺失按新建处理） */
function docSourceLabel(doc: DocumentItem): string {
  return DOC_SOURCE_LABELS[doc.source] ?? DOC_SOURCE_LABELS.manual
}

defineExpose({ refresh: loadDocuments })
</script>

<style scoped>
.document-list-panel {
  flex: 1;
  overflow-y: auto;
  padding: 36px 48px;
  background: linear-gradient(165deg, var(--color-primary-lighter) 0%, var(--color-surface-subtle) 40%, var(--color-surface) 100%);
  min-height: 0;
}

/* Hero */
.hero-section {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 32px 36px;
  background: linear-gradient(135deg, var(--color-primary) 0%, var(--color-primary-dark) 60%, var(--color-primary-active) 100%);
  border-radius: 16px;
  margin-bottom: 28px;
  box-shadow: 0 8px 32px var(--brand-focus-ring);
}

.hero-title {
  margin: 0 0 6px;
  font-size: 24px;
  font-weight: 700;
  color: #fff;
}

.hero-desc {
  margin: 0;
  font-size: 15px;
  color: rgba(255, 255, 255, 0.8);
}

.hero-actions {
  display: flex;
  flex-shrink: 0;
}

.hero-actions > * + * {
  margin-left: 12px;
}

.hero-actions .el-button--primary {
  --el-button-bg-color: #fff;
  --el-button-text-color: var(--color-primary);
  --el-button-border-color: #fff;
  --el-button-hover-bg-color: var(--color-primary-lighter);
  --el-button-hover-text-color: var(--color-primary-dark);
  --el-button-hover-border-color: var(--color-primary-lighter);
  font-weight: 600;
  font-size: 15px;
}

.hero-actions .el-button:not(.el-button--primary) {
  --el-button-bg-color: rgba(255, 255, 255, 0.15);
  --el-button-text-color: #fff;
  --el-button-border-color: rgba(255, 255, 255, 0.4);
  --el-button-hover-bg-color: rgba(255, 255, 255, 0.25);
  --el-button-hover-text-color: #fff;
  --el-button-hover-border-color: rgba(255, 255, 255, 0.6);
  font-size: 15px;
}

/* Stats */
.stats-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  grid-column-gap: 16px;
  grid-row-gap: 16px;
  margin-bottom: 28px;
}

/* Filter */
.filter-bar {
  display: flex;
  align-items: center;
  margin-bottom: 24px;
  flex-wrap: wrap;
}

.filter-bar > * + * {
  margin-left: 12px;
}

.search-input {
  width: 300px;
  font-size: 15px;
}

.filter-group {
  display: flex;
  margin-left: auto;
}

.filter-group > * + * {
  margin-left: 8px;
}

.filter-group .el-select {
  width: 120px;
}

/* List container */
.doc-list-container {
  display: flex;
  flex-direction: column;
  min-height: 200px;
}

.doc-list-container > * + * {
  margin-top: 10px;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 20px;
  color: var(--color-text-placeholder);
}

.empty-state > * + * {
  margin-top: 14px;
}

.empty-state p {
  margin: 0;
  font-size: 16px;
}

/* Doc row */
.doc-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 24px;
  background: var(--color-surface);
  border-radius: 12px;
  border: 1px solid rgba(0, 0, 0, 0.05);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.03);
  cursor: pointer;
  transition:
    box-shadow 0.2s,
    border-color 0.2s;
}

.doc-row > * + * {
  margin-left: 20px;
}

.doc-row:hover {
  box-shadow: 0 4px 16px var(--brand-focus-ring);
  border-color: var(--brand-focus-ring);
}

.row-main {
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
}

.row-main > * + * {
  margin-left: 16px;
}

.row-icon {
  width: 42px;
  height: 42px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.row-icon.icon-draft {
  background: var(--color-primary-light);
  color: var(--color-primary);
}

.row-icon.icon-done {
  background: var(--color-success-light);
  color: var(--color-success);
}

.row-info {
  flex: 1;
  min-width: 0;
}

.row-title {
  display: block;
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 2px;
}

.row-doc-title {
  display: block;
  font-size: 13px;
  color: var(--color-text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 4px;
}

.row-meta {
  display: flex;
  align-items: center;
  font-size: 13px;
  color: var(--color-text-secondary);
}

.row-meta > * + * {
  margin-left: 10px;
}

.meta-tag {
  font-size: 12px;
}

.meta-time {
  color: var(--color-text-secondary);
}

.meta-date {
  color: var(--color-text-placeholder);
}

/* Row actions */
.row-actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.row-actions > * + * {
  margin-left: 10px;
}

.row-actions .el-button {
  font-size: 14px;
}

.status-select {
  width: 100px;
}

.type-select {
  width: 110px;
}

.status-select :deep(.el-input__wrapper),
.type-select :deep(.el-input__wrapper) {
  box-shadow: 0 0 0 1px var(--el-border-color) inset;
}

/* Delete popover */
.delete-popover {
  padding: 4px 0;
}

.delete-popover-header {
  display: flex;
  align-items: center;
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: 8px;
}

.delete-popover-header > * + * {
  margin-left: 8px;
}

.delete-popover-text {
  margin: 0 0 16px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--color-text-secondary);
}

.delete-popover-actions {
  display: flex;
  justify-content: flex-end;
}

.delete-popover-actions > * + * {
  margin-left: 8px;
}

/* Responsive */
@media (max-width: 900px) {
  .document-list-panel {
    padding: 20px;
  }

  .hero-section {
    flex-direction: column;
    align-items: flex-start;
  }

  .hero-section > * + * {
    margin-top: 16px;
  }

  .stats-row {
    grid-template-columns: repeat(2, 1fr);
  }

  .filter-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .search-input {
    width: 100%;
  }

  .filter-group {
    margin-left: 0;
    flex-wrap: wrap;
  }

  .doc-row {
    flex-direction: column;
    align-items: flex-start;
  }

  .doc-row > * + * {
    margin-top: 14px;
  }

  .row-actions {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>
