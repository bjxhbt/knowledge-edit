<template>
  <el-drawer :model-value="visible" title="分块预览" direction="rtl" size="860px" @close="$emit('close')">
    <div class="chunk-preview" v-loading="loading">
      <!-- 顶部：策略选择 + 探测依据 + 参数说明 -->
      <div class="cp-toolbar">
        <div class="cp-toolbar-row">
          <span class="cp-label">分块方式</span>
          <el-select v-model="strategy" size="default" style="width: 200px" @change="loadPreview">
            <el-option v-for="opt in CHUNK_STRATEGY_OPTIONS" :key="opt.value" :label="opt.label" :value="opt.value" />
          </el-select>
          <span v-if="savedStrategy !== strategy" class="cp-saved-tag">当前文章已保存：{{ chunkStrategyLabel(savedStrategy) }}</span>
        </div>
        <!-- 探测依据：自动探测的判断过程（技术方案 5.4 可观测性） -->
        <div v-if="preview?.strategy_explain" class="cp-explain">
          <el-icon><InfoFilled /></el-icon>
          <span>{{ preview.strategy_explain }}</span>
        </div>
        <!-- 分块参数展示（只读，来自后端配置） -->
        <div class="cp-params" v-if="preview">
          <span>目标 {{ preview.params.target_chars }} 字</span>
          <span>上限 {{ preview.params.max_chars }} 字</span>
          <span>重叠 {{ preview.params.overlap_chars }} 字</span>
        </div>
      </div>

      <!-- 视图切换：当前效果 / 新旧对比 -->
      <el-tabs v-model="activeTab" class="cp-tabs">
        <el-tab-pane label="当前效果" name="current">
          <!-- 统计条 -->
          <div class="cp-stats" v-if="preview">
            <div class="cp-stat">
              <span class="cp-stat-value">{{ preview.stats.new_count }}</span>
              <span class="cp-stat-label">总块数</span>
            </div>
            <div class="cp-stat">
              <span class="cp-stat-value">{{ preview.stats.new_avg_chars }}</span>
              <span class="cp-stat-label">平均字数</span>
            </div>
            <div class="cp-stat">
              <span class="cp-stat-value">{{ preview.stats.new_max_chars }}</span>
              <span class="cp-stat-label">最大字数</span>
            </div>
          </div>
          <!-- 块卡片列表 -->
          <div class="cp-chunk-list" v-if="preview?.chunks.length">
            <div v-for="(chunk, i) in preview.chunks" :key="i" class="cp-chunk-card">
              <div class="cp-chunk-head">
                <span class="cp-chunk-index">#{{ i + 1 }}</span>
                <span class="cp-chunk-meta">{{ chunk.length }} 字 · {{ chunkStrategyLabel(preview.strategy) }}</span>
              </div>
              <pre class="cp-chunk-body">{{ chunk }}</pre>
            </div>
          </div>
          <el-empty v-else-if="!loading" description="暂无分块内容" />
        </el-tab-pane>

        <el-tab-pane label="新旧对比" name="compare">
          <div class="cp-compare-stats" v-if="preview">
            <div class="cp-compare-side old">
              <div class="cp-side-title">旧分块（固定字数）</div>
              <div class="cp-side-stats">
                <span>{{ preview.stats.old_count }} 块</span>
                <span>平均 {{ preview.stats.old_avg_chars }} 字</span>
                <span>最大 {{ preview.stats.old_max_chars }} 字</span>
              </div>
            </div>
            <div class="cp-compare-side new">
              <div class="cp-side-title">新分块（结构感知）</div>
              <div class="cp-side-stats">
                <span>{{ preview.stats.new_count }} 块</span>
                <span>平均 {{ preview.stats.new_avg_chars }} 字</span>
                <span>最大 {{ preview.stats.new_max_chars }} 字</span>
              </div>
            </div>
          </div>
          <!-- 左右双栏：旧块（灰） vs 新块（蓝），各栏独立滚动 -->
          <div class="cp-compare-panes" v-if="preview">
            <div class="cp-pane">
              <div v-for="(chunk, i) in preview.legacy_chunks" :key="i" class="cp-chunk-card old">
                <div class="cp-chunk-head">
                  <span class="cp-chunk-index">#{{ i + 1 }}</span>
                  <span class="cp-chunk-meta">{{ chunk.length }} 字</span>
                </div>
                <pre class="cp-chunk-body">{{ chunk }}</pre>
              </div>
              <el-empty v-if="!preview.legacy_chunks.length" description="无旧分块结果" :image-size="60" />
            </div>
            <div class="cp-pane">
              <div v-for="(chunk, i) in preview.chunks" :key="i" class="cp-chunk-card new">
                <div class="cp-chunk-head">
                  <span class="cp-chunk-index">#{{ i + 1 }}</span>
                  <span class="cp-chunk-meta">{{ chunk.length }} 字</span>
                </div>
                <pre class="cp-chunk-body">{{ chunk }}</pre>
              </div>
              <el-empty v-if="!preview.chunks.length" description="无新分块结果" :image-size="60" />
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>
  </el-drawer>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { InfoFilled } from '@element-plus/icons-vue'
import { previewArticleChunks, CHUNK_STRATEGY_OPTIONS, chunkStrategyLabel, type ArticleChunksPreview } from '../api/modules/article'

const props = defineProps<{
  visible: boolean
  articleId: string
  articleStrategy: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const loading = ref(false)
const preview = ref<ArticleChunksPreview | null>(null)
// 策略选择：初始为文章已保存的策略，切换即重新请求预览
const strategy = ref('auto')
// 文章已保存的策略（用于提示"预览策略 ≠ 已保存策略"）
const savedStrategy = ref('auto')
const activeTab = ref<'current' | 'compare'>('current')

watch(
  () => props.visible,
  val => {
    if (val && props.articleId) {
      strategy.value = props.articleStrategy || 'auto'
      savedStrategy.value = props.articleStrategy || 'auto'
      activeTab.value = 'current'
      loadPreview()
    }
  },
)

/** 按当前选择的策略请求分块预览（实时复算，不落库） */
async function loadPreview() {
  loading.value = true
  try {
    const res = await previewArticleChunks(props.articleId, strategy.value)
    preview.value = res.data
  } catch {
    ElMessage.error('分块预览加载失败')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.chunk-preview {
  height: 100%;
  display: flex;
  flex-direction: column;
}

/* ── 顶部工具区 ── */
.cp-toolbar {
  flex-shrink: 0;
  margin-bottom: var(--space-3);
}

.cp-toolbar-row {
  display: flex;
  align-items: center;
}

.cp-toolbar-row > * + * {
  margin-left: var(--space-2);
}

.cp-label {
  font-size: 14px;
  color: var(--color-text-primary);
  font-weight: 600;
}

.cp-saved-tag {
  font-size: 12px;
  color: var(--color-text-placeholder);
}

/* 探测依据提示条 */
.cp-explain {
  display: flex;
  align-items: center;
  margin-top: var(--space-2);
  padding: var(--space-2) var(--space-3);
  background: var(--color-primary-lighter, #f0f7ff);
  border-radius: var(--radius-md);
  font-size: 13px;
  color: var(--color-primary);
}

.cp-explain > * + * {
  margin-left: 6px;
}

/* 分块参数（只读） */
.cp-params {
  display: flex;
  margin-top: var(--space-2);
  font-size: 12px;
  color: var(--color-text-placeholder);
}

.cp-params > * + * {
  margin-left: var(--space-3);
}

/* ── 统计条 ── */
.cp-stats {
  display: flex;
  margin-bottom: var(--space-3);
}

.cp-stats > * + * {
  margin-left: var(--space-3);
}

.cp-stat {
  flex: 1;
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  padding: var(--space-2) var(--space-3);
  display: flex;
  flex-direction: column;
  align-items: center;
}

.cp-stat-value {
  font-size: 20px;
  font-weight: 700;
  color: var(--color-primary);
  line-height: 1.4;
}

.cp-stat-label {
  font-size: 12px;
  color: var(--color-text-placeholder);
}

/* ── 标签区：占满剩余高度，内容区独立滚动（工具区固定） ── */
.cp-tabs {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.cp-tabs :deep(.el-tabs__content) {
  flex: 1;
  overflow-y: auto;
  padding-right: 4px;
}

/* ── 块卡片 ── */
.cp-chunk-card {
  background: var(--color-surface);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-3);
  overflow: hidden;
}

.cp-chunk-card.new {
  border-color: var(--color-primary-light, #b3d8ff);
}

.cp-chunk-card.old {
  background: var(--color-bg-muted, #fafafa);
}

.cp-chunk-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-2) var(--space-3);
  border-bottom: 1px solid var(--color-border-light);
  background: var(--color-bg-muted, #fafbfc);
}

.cp-chunk-card.new .cp-chunk-head {
  background: var(--color-primary-lighter, #f0f7ff);
}

.cp-chunk-index {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.cp-chunk-meta {
  font-size: 12px;
  color: var(--color-text-placeholder);
}

.cp-chunk-body {
  margin: 0;
  padding: var(--space-3);
  font-family: Consolas, Monaco, 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--color-text-primary);
  max-height: 240px;
  overflow-y: auto;
}

/* ── 新旧对比 ── */
.cp-compare-stats {
  display: flex;
  margin-bottom: var(--space-3);
}

.cp-compare-stats > * + * {
  margin-left: var(--space-3);
}

.cp-compare-side {
  flex: 1;
  border-radius: var(--radius-md);
  padding: var(--space-2) var(--space-3);
}

.cp-compare-side.old {
  background: var(--color-bg-muted, #f5f6f8);
  border: 1px solid var(--color-border-light);
}

.cp-compare-side.new {
  background: var(--color-primary-lighter, #f0f7ff);
  border: 1px solid var(--color-primary-light, #b3d8ff);
}

.cp-side-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: 4px;
}

.cp-side-stats {
  display: flex;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.cp-side-stats > * + * {
  margin-left: var(--space-3);
}

.cp-compare-panes {
  display: flex;
  align-items: flex-start;
}

.cp-compare-panes > * + * {
  margin-left: var(--space-3);
}

.cp-pane {
  flex: 1;
  min-width: 0;
  max-height: calc(100vh - 320px);
  overflow-y: auto;
  padding-right: 4px;
}
</style>
