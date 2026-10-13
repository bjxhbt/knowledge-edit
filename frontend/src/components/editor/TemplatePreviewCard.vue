<template>
  <div class="tpv" :class="{ current }" role="button" tabindex="0" @click="$emit('use', tpl)" @keydown.enter.prevent="$emit('use', tpl)">
    <div class="tpv-paper">
      <div class="tpv-scale">
        <h1 :style="map.h1">文档标题</h1>
        <h2 :style="map.h2">{{ numPrefix(2) }}一级标题</h2>
        <h3 :style="map.h3">{{ numPrefix(3) }}二级标题</h3>
        <p :style="map.p">正文段落内容示例，展示当前模板的字体、字号与行距排版效果。</p>
        <p :style="map.p">第二段正文示例，首行缩进与对齐方式均与实际排版一致。</p>
        <ul v-if="map.ul" :style="map.ul" class="tpv-list">
          <li :style="map.li">列表项示例</li>
        </ul>
      </div>
    </div>
    <div class="tpv-footer">
      <div class="tpv-name">
        {{ tpl.name }}
        <span v-if="current" class="tpv-current-tag">当前使用</span>
      </div>
      <div class="tpv-desc">{{ tpl.description || '无描述' }}</div>
      <el-button type="primary" size="small" plain class="tpv-use-btn" @click.stop="$emit('use', tpl)"> 使用该模板 </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * 排版模板预览卡：A4 纸片 + 名称/描述/使用按钮。
 * 预览样式与一键排版同源（buildInlineStyleMap 内联 style），所见即所得；
 * 编号前缀按模板编号格式真实计算。
 */
import { computed } from 'vue'
import type { FormatTemplate, FormatStyleRules } from '../../api/modules/formatTemplate'
import { buildInlineStyleMap } from '../WangEditor/templateCssBuilder'
import { formatNumber, numberingConfigFromRules } from '../WangEditor/headingNumbering'

const props = defineProps<{
  tpl: FormatTemplate
  current?: boolean
}>()

defineEmits<{
  (e: 'use', tpl: FormatTemplate): void
}>()

const map = computed(() => buildInlineStyleMap((props.tpl.style_rules || {}) as FormatStyleRules))

function numPrefix(level: 2 | 3): string {
  const config = numberingConfigFromRules(props.tpl.style_rules as FormatStyleRules | undefined)
  const prefix = formatNumber(config[level] ?? 'none', 1)
  return prefix ? prefix + ' ' : ''
}
</script>

<style scoped>
.tpv {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-2, 8px);
  cursor: pointer;
  transition: all var(--transition-fast, 0.15s);
  background: var(--color-surface);
}

.tpv:hover {
  border-color: var(--color-primary);
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
  transform: translateY(-2px);
}

.tpv:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 2px;
}

.tpv.current {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 1px var(--color-primary) inset;
}

/* 纸片预览：A4 比例白纸。内容按原始宽度布局后整体 transform 缩放——
   transform 不参与布局，标题居中等对齐关系在缩放后保持不变
   （此前 zoom+width 百分比补偿在标准 zoom 语义下会撑破容器导致标题偏移） */
.tpv-paper {
  aspect-ratio: 210 / 240;
  background: #fff;
  border: 1px solid var(--color-border-light, #ebeef5);
  border-radius: 4px;
  overflow: hidden;
  padding: 6px;
}

.tpv-scale {
  --pv-scale: 0.62;
  width: calc(100% / var(--pv-scale));
  transform: scale(var(--pv-scale));
  transform-origin: top left;
  color: #303133;
}

.tpv-scale h1,
.tpv-scale h2,
.tpv-scale h3,
.tpv-scale p {
  margin: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.tpv-list {
  margin: 0;
  padding-left: 2em;
}

.tpv-footer {
  padding: var(--space-2, 8px) var(--space-1, 4px) 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

@supports not (gap: 1px) {
  .tpv-footer > * + * {
    margin-top: 2px;
  }
}

.tpv-name {
  font-size: var(--font-size-base);
  font-weight: 600;
  color: var(--color-text-primary);
  display: flex;
  align-items: center;
  gap: 6px;
}

@supports not (gap: 1px) {
  .tpv-name > * + * {
    margin-left: 6px;
  }
}

.tpv-current-tag {
  font-size: var(--font-size-xs);
  font-weight: 400;
  color: var(--color-primary);
  background: var(--color-primary-light, #ecf5ff);
  border-radius: 4px;
  padding: 0 6px;
}

.tpv-desc {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  min-height: 28px;
}

.tpv-use-btn {
  align-self: flex-end;
}
</style>
