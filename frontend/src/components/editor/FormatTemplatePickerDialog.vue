<template>
  <el-dialog :model-value="visible" title="选择排版模板" width="880px" append-to-body destroy-on-close class="tpl-picker-dialog" @update:model-value="$emit('update:visible', $event)">
    <!-- 内置字体（小标宋/仿宋等）注入，保证预览与编辑器同字体 -->
    <div v-html="fontFaceTag"></div>

    <!-- 系统模板 / 我的模板 分两个页签 -->
    <el-tabs v-model="activeTab" class="tpl-tabs">
      <el-tab-pane label="系统模板" name="system">
        <div class="tpl-grid">
          <TemplatePreviewCard v-for="tpl in systemTemplates" :key="tpl.id" :tpl="tpl" :current="tpl.id === currentId" @use="$emit('select', tpl)" />
        </div>
        <BaseEmptyState v-if="!systemTemplates.length" compact title="暂无系统模板" description="系统模板未加载，请刷新后重试" />
      </el-tab-pane>
      <el-tab-pane :label="`我的模板${userTemplates.length ? `(${userTemplates.length})` : ''}`" name="user">
        <div class="tpl-grid">
          <TemplatePreviewCard v-for="tpl in userTemplates" :key="tpl.id" :tpl="tpl" :current="tpl.id === currentId" @use="$emit('select', tpl)" />
        </div>
        <BaseEmptyState v-if="!userTemplates.length" compact title="还没有自定义模板" description="在左侧调整各元素格式后点「保存为模板」，即可收藏到这里" />
      </el-tab-pane>
    </el-tabs>

    <div class="tpl-picker-hint">选择模板后立即应用排版；原文内容不变，可随时「清除排版」还原。</div>
  </el-dialog>
</template>

<script setup lang="ts">
/**
 * 排版模板选择弹窗（仿 WPS 模板库）：系统模板 / 我的模板两个页签，
 * 卡片式纸片预览。预览样式与一键排版同源——buildInlineStyleMap(rules)
 * 生成内联 style，所见即所得；标题编号前缀用 numberingConfigFromRules +
 * formatNumber 真实计算，与编辑器 CSS 类矩阵同一口径。
 */
import { computed, ref, watch } from 'vue'
import type { FormatTemplate, FormatStyleRules } from '../../api/modules/formatTemplate'
import { buildInlineStyleMap, DEFAULT_FONT_FACES } from '../WangEditor/templateCssBuilder'
import { formatNumber, numberingConfigFromRules } from '../WangEditor/headingNumbering'
import BaseEmptyState from '../base/BaseEmptyState.vue'
import TemplatePreviewCard from './TemplatePreviewCard.vue'

const props = defineProps<{
  visible: boolean
  templates: FormatTemplate[]
  /** 当前使用中的模板 id（高亮「当前使用」） */
  currentId?: string
}>()

defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'select', tpl: FormatTemplate): void
}>()

const fontFaceTag = `<style>${DEFAULT_FONT_FACES}</style>`

const activeTab = ref<'system' | 'user'>('system')
const systemTemplates = computed(() => props.templates.filter(t => t.category === 'system'))
const userTemplates = computed(() => props.templates.filter(t => t.category !== 'system'))

// 打开弹窗时停留在系统页签；当前使用的是自定义模板则直达「我的模板」
watch(
  () => props.visible,
  v => {
    if (v) {
      activeTab.value = props.currentId && userTemplates.value.some(t => t.id === props.currentId) ? 'user' : 'system'
    }
  },
)
</script>

<style scoped>
.tpl-tabs :deep(.el-tabs__header) {
  margin-bottom: var(--space-3, 12px);
}

.tpl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  grid-gap: var(--space-3, 12px);
  gap: var(--space-3, 12px);
  min-height: 120px;
}

.tpl-picker-hint {
  margin-top: var(--space-3, 12px);
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  text-align: center;
}
</style>
