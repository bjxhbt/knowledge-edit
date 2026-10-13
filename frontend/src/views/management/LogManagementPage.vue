<template>
  <div class="management-page app-page app-page__stack">
    <!-- 统计概览（全量） -->
    <div class="stats-cards">
      <BaseStatCard :value="docCount" label="文档数" tone="primary">
        <template #icon>
          <el-icon :size="24"><Document /></el-icon>
        </template>
      </BaseStatCard>
      <BaseStatCard :value="formatTokens(statistics.summary.total_tokens)" label="总 Token 消耗" tone="success">
        <template #icon>
          <el-icon :size="24"><Coin /></el-icon>
        </template>
      </BaseStatCard>
      <BaseStatCard :value="`${avgDuration}s`" label="平均耗时" tone="warning">
        <template #icon>
          <el-icon :size="24"><Timer /></el-icon>
        </template>
      </BaseStatCard>
      <BaseStatCard :value="statistics.summary.total_operations" label="全部操作" tone="danger">
        <template #icon>
          <el-icon :size="24"><MagicStick /></el-icon>
        </template>
      </BaseStatCard>
    </div>

    <!-- Token 消耗趋势（按时间维度，不涉及具体用户） -->
    <BaseSection title="Token 消耗趋势">
      <template #actions>
        <el-radio-group v-model="statRange" size="small" @change="loadTrend">
          <el-radio-button value="7d">近 7 日</el-radio-button>
          <el-radio-button value="30d">近 30 日</el-radio-button>
          <el-radio-button value="12m">近 12 个月</el-radio-button>
        </el-radio-group>
      </template>
      <div v-loading="trendLoading" class="trend-chart">
        <div v-for="(item, i) in displayTrend" :key="i" class="trend-col">
          <div class="trend-bar-wrapper">
            <div class="trend-bar" :style="{ height: barHeight(item.tokens) }">
              <span v-if="item.tokens > 0" class="trend-bar-tip">{{ formatTokens(item.tokens) }}</span>
            </div>
          </div>
          <span class="trend-bar-label">{{ item.label }}</span>
        </div>
        <div v-if="!trendLoading && !displayTrend.length" class="trend-empty">暂无数据</div>
      </div>
    </BaseSection>

    <!-- 操作日志 -->
    <BaseSection title="全部用户操作日志">
      <template #actions>
        <div class="mgmt-filters">
          <el-select v-model="filterUser" placeholder="选择用户" clearable filterable style="width: 150px" @change="handlePageChange(1)">
            <el-option v-for="u in users" :key="u.id" :label="u.display_name || u.username" :value="u.id" />
          </el-select>
          <el-select v-model="filterType" placeholder="操作类型" clearable style="width: 130px" @change="handlePageChange(1)">
            <el-option v-for="t in opTypes" :key="t.value" :label="t.label" :value="t.value" />
          </el-select>
          <el-date-picker v-model="dateRange" type="daterange" start-placeholder="开始日期" end-placeholder="结束日期" style="width: 260px" value-format="YYYY-MM-DD" @change="handlePageChange(1)" />
          <el-button type="primary" @click="handlePageChange(1)"><span>查询</span></el-button>
          <el-button @click="handleReset"><span>重置</span></el-button>
        </div>
      </template>

      <el-table v-loading="loading" :data="logs" stripe style="width: 100%" empty-text="暂无操作记录">
        <el-table-column label="用户账号" width="160">
          <template #default="{ row }">
            <span class="op-user">{{ row.username }}</span>
            <span v-if="row.display_name" class="op-user-name">（{{ row.display_name }}）</span>
          </template>
        </el-table-column>
        <el-table-column prop="op_type" label="类型" width="90">
          <template #default="{ row }">
            <el-tag :type="opTagType(row.op_type)" size="small" effect="plain">{{ opLabel(row.op_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="input_summary" label="内容摘要" min-width="260">
          <template #default="{ row }">
            <span class="op-summary">{{ (row.input_summary || '').slice(0, 120) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="Tokens" width="100" align="center">
          <template #default="{ row }">
            <span v-if="row.metadata_?.token_usage" class="op-meta">{{ row.metadata_.token_usage.total_tokens }}</span>
            <span v-else class="op-meta-empty">-</span>
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="80" align="center">
          <template #default="{ row }">
            <span v-if="row.metadata_?.duration_seconds" class="op-meta">{{ row.metadata_.duration_seconds }}s</span>
            <span v-else class="op-meta-empty">-</span>
          </template>
        </el-table-column>
        <el-table-column label="模型" width="120">
          <template #default="{ row }">
            <span v-if="row.metadata_?.model_name" class="op-meta">{{ extractModel(row.metadata_.model_name) }}</span>
            <span v-else class="op-meta-empty">-</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="160">
          <template #default="{ row }">
            {{ formatTime(row.created_at) }}
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-wrap">
        <el-pagination v-model:current-page="currentPage" v-model:page-size="pageSize" :total="total" :page-sizes="[20, 50, 100]" layout="total, prev, pager, next, sizes" background @current-change="loadLogs" @size-change="handlePageChange(1)" />
      </div>
    </BaseSection>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { Document, MagicStick, Coin, Timer } from '@element-plus/icons-vue'
import { getAdminLogs, getAdminStatistics, getDashboard, type AdminLogRecord, type AdminOperationStatistics, type DailyTrendItem } from '../../api/modules/operations'
import { listUsers, type UserInfo } from '../../api/modules/auth'
import BaseSection from '../../components/base/BaseSection.vue'
import BaseStatCard from '../../components/base/BaseStatCard.vue'
import { formatDateTime } from '../../utils/date'

const loading = ref(false)
const logs = ref<AdminLogRecord[]>([])
const total = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)

const filterUser = ref('')
const filterType = ref('')
const dateRange = ref<[string, string] | null>(null)
const users = ref<UserInfo[]>([])

const opTypes = [
  { label: '全文生成', value: 'generation' },
  { label: '全文改写', value: 'full_rewrite' },
  { label: '局部改写', value: 'local_rewrite' },
  { label: '局部续写', value: 'local_continue' },
  { label: '通用校对', value: 'proofread' },
  { label: '专业校对', value: 'proofread_correct' },
  { label: '比对', value: 'compare' },
  { label: '查重', value: 'plagiarism' },
  { label: '聊天', value: 'chat' },
  { label: '搜索', value: 'search' },
]

const statistics = ref<AdminOperationStatistics>({
  summary: { total_operations: 0, total_tokens: 0, today_operations: 0 },
  by_type: {},
  daily_trend: [],
})

const docCount = ref(0)

const avgDuration = computed(() => {
  const byType = statistics.value.by_type
  const entries = Object.values(byType)
  if (!entries.length) return 0
  const total = entries.reduce((s, e) => s + e.avg_duration * e.count, 0)
  const count = entries.reduce((s, e) => s + e.count, 0)
  return count ? Math.round(total / count) : 0
})

// ---- Token 消耗趋势（近 7 日 / 近 30 日 / 近 12 个月） ----
const statRange = ref<'7d' | '30d' | '12m'>('30d')
const trendData = ref<DailyTrendItem[]>([])

function pad2(n: number) {
  return String(n).padStart(2, '0')
}

function getRange(range: '7d' | '30d' | '12m'): { start: string; end: string } {
  const today = new Date()
  const end = `${today.getFullYear()}-${pad2(today.getMonth() + 1)}-${pad2(today.getDate())}`
  if (range === '12m') {
    // 近 12 个月：从 11 个月前的月初到今天
    const s = new Date(today.getFullYear(), today.getMonth() - 11, 1)
    return { start: `${s.getFullYear()}-${pad2(s.getMonth() + 1)}-${pad2(s.getDate())}`, end }
  }
  const days = range === '7d' ? 6 : 29
  const s = new Date(today)
  s.setDate(s.getDate() - days)
  return { start: `${s.getFullYear()}-${pad2(s.getMonth() + 1)}-${pad2(s.getDate())}`, end }
}

// 近 12 个月按月聚合展示，其余按日展示
const displayTrend = computed<{ label: string; tokens: number }[]>(() => {
  if (statRange.value !== '12m') {
    return trendData.value.map(d => ({ label: d.date.slice(5), tokens: d.tokens }))
  }
  const monthMap: Record<string, number> = {}
  for (const d of trendData.value) {
    const m = d.date.slice(0, 7)
    monthMap[m] = (monthMap[m] || 0) + d.tokens
  }
  return Object.keys(monthMap)
    .sort((a, b) => (a < b ? -1 : 1))
    .map(m => ({ label: parseInt(m.slice(5), 10) + '月', tokens: monthMap[m] }))
})

const maxTrendTokens = computed(() => Math.max(...displayTrend.value.map(d => d.tokens), 1))

function barHeight(tokens: number): string {
  if (!tokens) return '0px'
  return `${Math.max(4, (tokens / maxTrendTokens.value) * 140)}px`
}

function opTagType(type: string): string {
  const map: Record<string, string> = {
    generation: '',
    full_rewrite: 'warning',
    local_rewrite: 'success',
    local_continue: 'success',
    proofread: 'warning',
    proofread_correct: 'danger',
    compare: 'success',
    plagiarism: 'danger',
    chat: 'info',
    search: 'info',
  }
  return map[type] || ''
}

function opLabel(type: string): string {
  const map: Record<string, string> = {
    generation: '全文生成',
    full_rewrite: '全文改写',
    local_rewrite: '局部改写',
    local_continue: '局部续写',
    proofread: '通用校对',
    proofread_correct: '专业校对',
    compare: '比对',
    plagiarism: '查重',
    chat: '聊天',
    search: '搜索',
  }
  return map[type] || type
}

/** 空值显示 -（日志表占位符），格式统一走 utils/date */
function formatTime(t: string | null) {
  return formatDateTime(t, '-')
}

function formatTokens(n: number): string {
  if (n >= 10000) return `${(n / 10000).toFixed(1)}万`
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`
  return String(n)
}

function extractModel(name: string): string {
  if (!name) return '-'
  return name.split('/').pop() || name
}

async function loadLogs() {
  loading.value = true
  try {
    const res = await getAdminLogs({
      page: currentPage.value,
      page_size: pageSize.value,
      user_id: filterUser.value || undefined,
      op_type: filterType.value || undefined,
      start_date: dateRange.value?.[0] || undefined,
      end_date: dateRange.value?.[1] || undefined,
    })
    logs.value = res.data?.data || []
    total.value = res.data?.total || 0
  } catch {
    /* ignore */
  } finally {
    loading.value = false
  }
}

function handlePageChange(page: number) {
  currentPage.value = page
  loadLogs()
}

function handleReset() {
  filterUser.value = ''
  filterType.value = ''
  dateRange.value = null
  handlePageChange(1)
}

async function loadStatistics() {
  try {
    const res = await getAdminStatistics()
    statistics.value = res.data || statistics.value
  } catch {
    /* ignore */
  }
}

async function loadDocCount() {
  try {
    const res = await getDashboard()
    docCount.value = res.data?.total_documents || 0
  } catch {
    /* ignore */
  }
}

const trendLoading = ref(false)
async function loadTrend() {
  const { start, end } = getRange(statRange.value)
  trendLoading.value = true
  trendData.value = [] // 切换维度时立即清空，避免旧数据按新维度错误聚合后闪现
  try {
    const res = await getAdminStatistics(start, end)
    trendData.value = res.data?.daily_trend || []
  } catch {
    /* ignore */
  } finally {
    trendLoading.value = false
  }
}

async function loadUsers() {
  try {
    const res = await listUsers()
    users.value = res.data?.items || []
  } catch {
    /* ignore */
  }
}

onMounted(() => {
  loadStatistics()
  loadDocCount()
  loadTrend()
  loadUsers()
  loadLogs()
})
</script>

<style scoped>
/* ---- Stat Cards ---- */
.stats-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  grid-gap: var(--space-4);
  gap: var(--space-4);
}

/* ---- Token 趋势图 ---- */
.trend-chart {
  display: flex;
  align-items: flex-end;
  height: 180px;
  padding: 0 var(--space-2);
  position: relative;
}

.trend-chart > * + * {
  margin-left: 4px;
}

.trend-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 0;
}

.trend-bar-wrapper {
  width: 100%;
  height: 140px;
  display: flex;
  align-items: flex-end;
  justify-content: center;
}

.trend-bar {
  width: 70%;
  min-height: 0;
  max-width: 40px;
  background: var(--color-primary);
  border-radius: 3px 3px 0 0;
  position: relative;
}

.trend-bar:hover {
  background: var(--color-primary-dark);
}

.trend-bar-tip {
  position: absolute;
  top: -22px;
  left: 50%;
  transform: translateX(-50%);
  font-size: 11px;
  color: var(--color-text-secondary);
  white-space: nowrap;
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  padding: 1px 6px;
  border-radius: 4px;
  pointer-events: none;
}

.trend-bar-label {
  font-size: 11px;
  color: var(--color-text-placeholder);
  margin-top: 6px;
  white-space: nowrap;
}

.trend-empty {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-placeholder);
  font-size: 14px;
}

.mgmt-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
}

.mgmt-filters > * + * {
  margin-left: var(--space-2);
}

.op-user {
  font-size: 14px;
  font-weight: 500;
  color: var(--color-text-primary);
}

.op-user-name {
  font-size: 12px;
  color: var(--color-text-placeholder);
  margin-left: 2px;
}

.op-summary {
  font-size: 14px;
  color: var(--color-text-secondary);
}

.op-meta {
  font-size: 13px;
  color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums;
}

.op-meta-empty {
  font-size: 13px;
  color: var(--color-text-placeholder);
}

.pagination-wrap {
  display: flex;
  justify-content: center;
  padding: var(--space-4) 0 0;
}
</style>
