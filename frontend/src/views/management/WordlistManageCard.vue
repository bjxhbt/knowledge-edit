<template>
  <div class="wordlist-panel">
    <BaseSection title="检索词典">
      <template #heading>
        <p class="dict-description">停用词：检索时直接忽略的无价值虚词。同义词：查询时自动扩展互搜（如搜「环保」也命中「环境保护」）。自定义词：控制分词粒度的专有名词/人名。保存后最迟 60 秒生效，无需重启后端。</p>
      </template>
      <template #actions>
        <div class="dict-actions">
          <el-button @click="importVisible = true">
            <el-icon><Upload /></el-icon>
            <span>批量导入</span>
          </el-button>
          <el-button type="primary" @click="openAddDialog">
            <el-icon><Plus /></el-icon>
            <span>新增</span>
          </el-button>
        </div>
      </template>

      <div class="dict-toolbar">
        <el-radio-group v-model="activeType" @change="handleTypeChange">
          <el-radio-button value="stopword">停用词</el-radio-button>
          <el-radio-button value="synonym">同义词</el-radio-button>
          <el-radio-button value="userdict">自定义词</el-radio-button>
        </el-radio-group>
        <el-input v-model="keyword" placeholder="搜索词条" clearable :prefix-icon="Search" style="width: 220px" @keyup.enter="handleSearch" @clear="handleSearch" />
        <el-button @click="handleSearch"><span>查询</span></el-button>
      </div>

      <el-table :data="words" v-loading="loading" stripe size="small" class="words-table">
        <el-table-column label="词条" min-width="160">
          <template #default="{ row }">
            <span class="dict-term">{{ row.term }}</span>
          </template>
        </el-table-column>
        <el-table-column v-if="activeType === 'synonym'" label="同义词组" min-width="220">
          <template #default="{ row }">
            <el-tag v-for="s in row.synonyms" :key="s" size="small" class="syn-tag" type="info" effect="plain">{{ s }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column v-if="activeType === 'userdict'" label="词频" width="80" align="center">
          <template #default="{ row }">
            <span>{{ row.freq ?? '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column v-if="activeType === 'userdict'" label="词性" width="90" align="center">
          <template #default="{ row }">
            <span>{{ row.pos ?? '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="备注" min-width="120">
          <template #default="{ row }">
            <span class="dict-note">{{ row.note || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" @click="openEditDialog(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-wrap">
        <el-pagination v-if="total > pageSize" small background layout="total, prev, pager, next" :total="total" :page-size="pageSize" :current-page="page" @current-change="handlePageChange" />
      </div>

      <BaseEmptyState v-if="words.length === 0 && !loading" title="暂无词条" description="点击右上角「新增」或「批量导入」维护词表" :icon="BookOpen" size="sm" compact />
    </BaseSection>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑词条' : '新增词条'" width="520px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item :label="activeType === 'synonym' ? '词条（与下方同义词互为同义）' : '词条'" required>
          <el-input v-model="form.term" :placeholder="activeType === 'userdict' ? '如：经济技术开发区' : '输入词条'" maxlength="128" />
        </el-form-item>
        <el-form-item v-if="activeType === 'synonym'" label="同义词（逗号分隔）" required>
          <el-input v-model="form.synonymsText" placeholder="如：经济技术开发区,经开区,开发区" />
        </el-form-item>
        <template v-if="activeType === 'userdict'">
          <el-form-item label="词频">
            <div class="form-item-row">
              <el-input-number v-model="form.freq" :min="1" :max="100000" controls-position="right" />
              <span class="form-hint">越大越不容易被切碎，留空用默认</span>
            </div>
          </el-form-item>
          <el-form-item label="词性">
            <el-input v-model="form.pos" placeholder="如 n（名词）、ns（地名），可留空" maxlength="16" />
          </el-form-item>
        </template>
        <el-form-item label="备注">
          <el-input v-model="form.note" placeholder="选填" maxlength="200" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSave" :loading="saving">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importVisible" :title="`批量导入${typeLabel}`" width="560px" destroy-on-close>
      <p class="import-hint">{{ importHint }}</p>
      <el-input v-model="importContent" type="textarea" :rows="10" :placeholder="importPlaceholder" />
      <template #footer>
        <el-button @click="importVisible = false">取消</el-button>
        <el-button type="primary" @click="handleImport" :loading="importing">导入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Search, Plus, Upload, BookOpen } from 'lucide-vue-next'
import BaseEmptyState from '@zhishu/editor/ui/BaseEmptyState.vue'
import BaseSection from '../../components/base/BaseSection.vue'
import { listWords, createWord, updateWord, deleteWord, importWords, type WordItem, type WordlistType } from '../../api/modules/search'

const activeType = ref<WordlistType>('stopword')
const keyword = ref('')
const words = ref<WordItem[]>([])
const loading = ref(false)
const page = ref(1)
const total = ref(0)
const pageSize = 20

const dialogVisible = ref(false)
const editingId = ref<string | null>(null)
const form = ref<{ term: string; synonymsText: string; freq: number | null; pos: string; note: string }>({ term: '', synonymsText: '', freq: null, pos: '', note: '' })
const saving = ref(false)

const importVisible = ref(false)
const importContent = ref('')
const importing = ref(false)

const typeLabel = computed(() => (activeType.value === 'stopword' ? '停用词' : activeType.value === 'synonym' ? '同义词' : '自定义词'))

const importHint = computed(() => {
  if (activeType.value === 'synonym') return '一行一组同义词，逗号分隔：组内任一词出现在查询中，其余词自动扩展参与检索。组内任一词已存在时整组跳过。'
  if (activeType.value === 'userdict') return '一行一词，可带「词频 词性」尾缀（jieba 词典格式）：专有名词、机构名、人名等，防止被切碎。'
  return '一行一个停用词：检索时直接忽略这些词，过滤公文高频虚词。'
})

const importPlaceholder = computed(() => {
  if (activeType.value === 'synonym') return '环保,环境保护,生态环保\n三农,乡村振兴\n经济技术开发区,经开区'
  if (activeType.value === 'userdict') return '经济技术开发区 50 ns\n张三\n某市数据局'
  return '贯彻落实\n深入开展\n扎实推进'
})

onMounted(() => {
  loadWords()
})

function handleTypeChange() {
  keyword.value = ''
  page.value = 1
  loadWords()
}

function handleSearch() {
  page.value = 1
  loadWords()
}

function handlePageChange(p: number) {
  page.value = p
  loadWords()
}

async function loadWords() {
  loading.value = true
  try {
    const res = await listWords(activeType.value, page.value, pageSize, keyword.value || undefined)
    words.value = res.data.items || []
    total.value = res.data.total
  } catch {
    words.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function openAddDialog() {
  editingId.value = null
  form.value = { term: '', synonymsText: '', freq: null, pos: '', note: '' }
  dialogVisible.value = true
}

function openEditDialog(row: WordItem) {
  editingId.value = row.id
  form.value = {
    term: row.term,
    synonymsText: row.synonyms.join(','),
    freq: row.freq,
    pos: row.pos || '',
    note: row.note || '',
  }
  dialogVisible.value = true
}

/** 同义词组文本「A,B,C」→ 去空去重的词数组 */
function parseSynonyms(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[,，]/)
        .map(s => s.trim())
        .filter(Boolean),
    ),
  ]
}

async function handleSave() {
  const term = form.value.term.trim()
  if (!term) {
    ElMessage.warning('请输入词条')
    return
  }
  const synonyms = parseSynonyms(form.value.synonymsText)
  if (activeType.value === 'synonym' && synonyms.length < 1) {
    ElMessage.warning('同义词组至少需要两个词（词条 + 至少一个同义词）')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      // 同义词编辑：整组全量替换；其他类型普通更新
      await updateWord(editingId.value, {
        term,
        ...(activeType.value === 'synonym' ? { synonyms } : {}),
        ...(activeType.value === 'userdict' ? { freq: form.value.freq, pos: form.value.pos || null } : {}),
        note: form.value.note || null,
      })
      ElMessage.success('已更新')
    } else {
      await createWord(activeType.value, {
        term,
        ...(activeType.value === 'synonym' ? { synonyms } : {}),
        ...(activeType.value === 'userdict' ? { freq: form.value.freq, pos: form.value.pos || null } : {}),
        note: form.value.note || null,
      })
      ElMessage.success('已新增')
    }
    dialogVisible.value = false
    await loadWords()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

async function handleDelete(row: WordItem) {
  const tip = activeType.value === 'synonym' ? `确定删除同义词组「${row.term}」？（整组一并删除）` : `确定删除「${row.term}」？`
  try {
    await ElMessageBox.confirm(tip, '确认删除', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await deleteWord(row.id)
    ElMessage.success('已删除')
    // 当前页删空后回退一页，避免停留在空页
    if (words.value.length === 1 && page.value > 1) page.value -= 1
    await loadWords()
  } catch {
    /* 取消操作 */
  }
}

async function handleImport() {
  if (!importContent.value.trim()) {
    ElMessage.warning('请输入导入内容')
    return
  }
  importing.value = true
  try {
    const res = await importWords({ type: activeType.value, content: importContent.value })
    ElMessage.success(res.data.message)
    importVisible.value = false
    importContent.value = ''
    page.value = 1
    await loadWords()
  } catch {
    ElMessage.error('导入失败')
  } finally {
    importing.value = false
  }
}
</script>

<style scoped>
.dict-description {
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-top: 4px;
  margin-bottom: 0;
  line-height: 1.5;
}

.dict-actions {
  display: flex;
}

.dict-actions > * + * {
  margin-left: var(--space-2);
}

.dict-toolbar {
  display: flex;
  align-items: center;
  margin-bottom: var(--space-3);
}

.dict-toolbar > * + * {
  margin-left: var(--space-2);
}

.dict-toolbar .el-button {
  margin-left: var(--space-2);
}

.words-table {
  width: 100%;
}

.dict-term {
  font-weight: 500;
}

.dict-note {
  color: var(--color-text-secondary);
  font-size: 13px;
}

.syn-tag {
  margin-right: 6px;
  margin-bottom: 2px;
}

.pagination-wrap {
  display: flex;
  justify-content: center;
  padding: var(--space-4) 0 0;
}

.form-item-row {
  display: flex;
  align-items: center;
}

.form-item-row > * + * {
  margin-left: var(--space-2);
}

.form-hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.import-hint {
  font-size: 13px;
  color: var(--color-text-secondary);
  line-height: 1.5;
  margin: 0 0 var(--space-3);
}
</style>
