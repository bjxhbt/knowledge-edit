<template>
  <div class="toc-editor">
    <div class="toc-toolbar">
      <el-button size="small" @click="addEntry">+ 添加条目</el-button>
      <el-button size="small" @click="extractFromContent" :disabled="!props.fullContent"
        ><el-icon class="el-icon--left"><RefreshCw /></el-icon>从正文重新提取</el-button
      >
    </div>

    <div v-if="visibleList.length" class="toc-list">
      <div v-for="(entry, index) in visibleList" :key="index" class="toc-item">
        <el-select v-model="entry.level" style="width: 90px; flex-shrink: 0" size="small" @change="emitUpdate">
          <el-option v-for="l in 6" :key="l" :label="`H${l}`" :value="l" />
        </el-select>
        <el-input v-model="entry.text" size="small" placeholder="标题文本" @input="emitUpdate" />
        <el-button size="small" type="danger" @click="removeEntry(index)">删除</el-button>
      </div>
    </div>

    <div v-else class="toc-empty">留空保存时将自动从正文提取</div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { ElMessage } from 'element-plus'
import { smartExtractToc, type TocEntry } from '../utils/toc'

const props = defineProps<{
  modelValue?: TocEntry[]
  fullContent?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: TocEntry[]]
}>()

const visibleList = computed<TocEntry[]>({
  get: () => props.modelValue ?? [],
  set: val => emit('update:modelValue', val),
})

function emitUpdate() {
  emit('update:modelValue', [...visibleList.value])
}

function addEntry() {
  const list = [...visibleList.value, { level: 1, text: '' }]
  emit('update:modelValue', list)
}

function removeEntry(index: number) {
  const list = visibleList.value.filter((_, i) => i !== index)
  emit('update:modelValue', list)
}

function extractFromContent() {
  if (!props.fullContent) {
    ElMessage.warning('正文内容为空，无法提取目录')
    return
  }

  /* 三级递进提取：h1~h6 → strong/b 编号 → innerText 纯文本 */
  const entries = smartExtractToc(props.fullContent)
  emit('update:modelValue', entries)

  if (entries.length) {
    ElMessage.success(`已提取 ${entries.length} 条目录结构`)
  } else {
    ElMessage.info('未从正文中检测到标题层级，保存时将再次尝试自动提取')
  }
}
</script>

<style scoped>
.toc-editor {
  width: 100%;
}

.toc-toolbar {
  display: flex;
  margin-bottom: var(--space-2);
}

.toc-toolbar > * + * {
  margin-left: var(--space-2);
}

.toc-list {
  display: flex;
  flex-direction: column;
}

.toc-list > * + * {
  margin-top: var(--space-2);
}

.toc-item {
  display: flex;
  align-items: center;
}

.toc-item > * + * {
  margin-left: var(--space-2);
}

.toc-empty {
  font-size: 13px;
  color: var(--color-text-placeholder);
}
</style>
