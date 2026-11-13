<script setup lang="ts">
/** 文档选择对话框：校对/查重（单选）与知识库问答（多选）共用。
 *  单选模式使用内置条目外观，@pick 回传所点文档；
 *  多选模式传 multiple + selectedIds，点击走 @toggle，条目外观可用 #item 插槽定制
 *  （插槽内容样式由宿主页自己的 scoped 样式负责）。 */
import { computed, ref, watch } from 'vue'
import { Search, Document, FolderOpened } from '@element-plus/icons-vue'
import type { DocumentItem } from '../api/modules/document'
import { docTypeName } from '@zhishu/editor/utils/docTypes'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    documents: DocumentItem[]
    /** 多选模式：点击改为 toggle 事件并按 selectedIds 高亮 */
    multiple?: boolean
    selectedIds?: string[]
    width?: string
    searchSize?: 'small' | 'default' | 'large'
    emptyText?: string
  }>(),
  { multiple: false, selectedIds: () => [], width: '600px', searchSize: 'large', emptyText: '暂无文档，请先在我的文档创建' },
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'pick', doc: DocumentItem): void
  (e: 'toggle', doc: DocumentItem): void
}>()

const visible = computed({
  get: () => props.modelValue,
  set: value => emit('update:modelValue', value),
})

const search = ref('')
// 每次打开重置搜索词，避免上次的关键词残留在列表上
watch(visible, value => {
  if (value) search.value = ''
})

const filteredDocs = computed(() => {
  if (!search.value) return props.documents
  const q = search.value.toLowerCase()
  return props.documents.filter(d => d.title.toLowerCase().includes(q))
})

function onItemClick(doc: DocumentItem) {
  if (props.multiple) emit('toggle', doc)
  else emit('pick', doc)
}
</script>

<template>
  <el-dialog v-model="visible" title="选择文档" :width="width" :append-to-body="true">
    <div class="doc-picker-search">
      <el-input v-model="search" placeholder="搜索文档标题..." clearable :prefix-icon="Search" :size="searchSize" />
    </div>
    <div class="doc-picker-list">
      <template v-for="doc in filteredDocs" :key="doc.id">
        <slot name="item" :doc="doc" :selected="selectedIds.includes(doc.id)">
          <div class="doc-picker-item" @click="onItemClick(doc)">
            <div class="dpi-main">
              <div class="dpi-icon">
                <el-icon :size="20"><Document /></el-icon>
              </div>
              <div class="dpi-info">
                <span class="dpi-title">{{ doc.title || '未命名文档' }}</span>
                <div class="dpi-meta-row">
                  <el-tag v-if="doc.doc_type" size="small" effect="plain" round>{{ docTypeName(doc.doc_type) }}</el-tag>
                  <span class="dpi-meta">{{ doc.status === 'done' ? '已完成' : '草稿' }}</span>
                </div>
              </div>
            </div>
          </div>
        </slot>
      </template>
      <div v-if="!filteredDocs.length" class="doc-picker-empty">
        <slot name="empty" :search="search">
          <el-icon :size="36" color="var(--color-text-placeholder)"><FolderOpened /></el-icon>
          <p>{{ search ? '没有找到匹配的文档' : emptyText }}</p>
        </slot>
      </div>
    </div>
    <template #footer>
      <slot name="footer">
        <el-button @click="visible = false">取消</el-button>
      </slot>
    </template>
  </el-dialog>
</template>

<style scoped>
.doc-picker-search {
  margin-bottom: var(--space-4);
}

.doc-picker-list {
  max-height: 400px;
  overflow-y: auto;
}

.doc-picker-item {
  display: flex;
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-lg);
  cursor: pointer;
  transition: background var(--transition-fast);
  border: 1px solid transparent;
}

.doc-picker-item:hover {
  background: var(--color-bg);
  border-color: var(--color-border-light);
}

.dpi-main {
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
}

.dpi-main > * + * {
  margin-left: var(--space-3);
}

.dpi-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: var(--color-primary-light);
  color: var(--color-primary);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.dpi-info {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.dpi-title {
  font-size: 15px;
  font-weight: 500;
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dpi-meta-row {
  display: flex;
  align-items: center;
  margin-top: 3px;
}

.dpi-meta-row > * + * {
  margin-left: var(--space-2);
}

.dpi-meta {
  font-size: 13px;
  color: var(--color-text-placeholder);
}

.doc-picker-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 48px 0;
  color: var(--color-text-placeholder);
}

.doc-picker-empty > * + * {
  margin-top: var(--space-3);
}

.doc-picker-empty p {
  margin: 0;
  font-size: 14px;
}
</style>
