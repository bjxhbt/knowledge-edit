<template>
  <div class="diff-renderer">
    <!-- Toolbar -->
    <div class="gov-diff-toolbar">
      <span class="stat">共 {{ changeCount }} 处变更</span>
      <span class="stat stat-insert">+{{ result.stats.inserted }} 新增</span>
      <span class="stat stat-delete">-{{ result.stats.deleted }} 删除</span>
      <span class="stat stat-replace">~{{ result.stats.replaced }} 修改</span>
      <span v-if="pendingCount > 0" class="stat stat-pending">({{ pendingCount }} 处待确认)</span>
      <span class="spacer" />
      <el-button v-if="undoCount > 0" size="small" @click="$emit('undo')">撤销 (Ctrl+Z)</el-button>
      <el-button size="small" type="primary" @click="$emit('acceptAll')">应用全部</el-button>
      <el-button size="small" @click="$emit('rejectAll')">退回全部</el-button>
    </div>

    <!-- Inline diff view -->
    <div class="diff-body gov-doc-content">
      <template v-for="block in result.blocks" :key="block.changeId || block.oldBlock?.index || block.newBlock?.index">
        <!-- Equal blocks -->
        <div v-if="block.type === 'equal'" v-html="block.newBlock?.html" />

        <!-- Insert blocks -->
        <div v-else-if="block.type === 'insert'" :class="['gov-diff-insert', block.accepted === true ? 'gov-diff-accepted' : '', block.accepted === false ? 'gov-diff-rejected' : '']">
          <span v-html="block.newBlock?.html" />
          <span v-if="block.accepted === null" class="gov-diff-actions">
            <button class="gov-diff-btn gov-diff-btn-accept" title="确认" @click="$emit('accept', block.changeId)">&#10003;</button>
            <button class="gov-diff-btn gov-diff-btn-reject" title="退回" @click="$emit('reject', block.changeId)">&#10007;</button>
          </span>
        </div>

        <!-- Delete blocks -->
        <div v-else-if="block.type === 'delete'" :class="['gov-diff-delete', block.accepted === true ? 'gov-diff-accepted' : '', block.accepted === false ? 'gov-diff-rejected' : '']">
          <span v-html="block.oldBlock?.html" />
          <span v-if="block.accepted === null" class="gov-diff-actions">
            <button class="gov-diff-btn gov-diff-btn-accept" title="确认删除" @click="$emit('accept', block.changeId)">&#10003;</button>
            <button class="gov-diff-btn gov-diff-btn-reject" title="保留" @click="$emit('reject', block.changeId)">&#10007;</button>
          </span>
        </div>

        <!-- Replace blocks -->
        <div v-else-if="block.type === 'replace'" :class="['gov-diff-replace', block.accepted === true ? 'gov-diff-accepted' : '', block.accepted === false ? 'gov-diff-rejected' : '']">
          <span class="gov-diff-content">
            <template v-for="(id, j) in block.inlineDiffs" :key="j">
              <span v-if="id.type === 'equal'">{{ id.text }}</span>
              <span v-else-if="id.type === 'delete'" class="gov-diff-old">{{ id.text }}</span>
              <span v-else-if="id.type === 'insert'" class="gov-diff-new">{{ id.text }}</span>
            </template>
          </span>
          <span v-if="block.accepted === null" class="gov-diff-actions">
            <button class="gov-diff-btn gov-diff-btn-accept" title="确认修改" @click="$emit('accept', block.changeId)">&#10003;</button>
            <button class="gov-diff-btn gov-diff-btn-reject" title="退回修改" @click="$emit('reject', block.changeId)">&#10007;</button>
          </span>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { DiffResult } from '../utils/htmlDiff'

const props = defineProps<{
  result: DiffResult
  undoCount: number
}>()

defineEmits<{
  (e: 'accept', changeId: string): void
  (e: 'reject', changeId: string): void
  (e: 'acceptAll'): void
  (e: 'rejectAll'): void
  (e: 'undo'): void
}>()

const changeCount = computed(() => props.result.stats.inserted + props.result.stats.deleted + props.result.stats.replaced)

const pendingCount = computed(() => props.result.blocks.filter(b => b.type !== 'equal' && b.accepted === null).length)
</script>

<style scoped>
.diff-renderer {
  font-family: '仿宋_GB2312', serif;
  font-size: 14pt;
  line-height: 28pt;
}

.diff-body {
  padding: 16px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  min-height: 200px;
}

.stat-pending {
  color: var(--color-warning-text);
  font-size: 12px;
}
</style>
