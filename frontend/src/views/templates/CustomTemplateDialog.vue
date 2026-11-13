<template>
  <el-dialog v-model="dialogVisible" title="自定义模板管理" width="920px" destroy-on-close @open="fetchTemplates">
    <div class="dialog-toolbar">
      <el-button type="primary" :icon="Plus" @click="openCreateDialog"><span>新建模板</span></el-button>
    </div>

    <!-- Empty state -->
    <div v-if="!loading && templates.length === 0" class="empty-state-wrap">
      <div class="empty-card">
        <el-icon class="empty-icon"><Tickets /></el-icon>
        <div class="empty-title">暂无自定义模板</div>
        <div class="empty-desc">在编辑器中修改格式后点击「保存为模板」，或在此处手动创建</div>
      </div>
    </div>

    <!-- Table -->
    <el-table v-else :data="templates" v-loading="loading" stripe empty-text="暂无模板">
      <el-table-column prop="name" label="名称" width="180" />
      <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
      <el-table-column label="状态" width="80" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.is_active" type="success" size="small" effect="dark">启用</el-tag>
          <el-tag v-else type="info" size="small">停用</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="140">
        <template #default="{ row }">
          <span class="time-text">{{ formatTime(row.created_at) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="180" fixed="right">
        <template #default="{ row }">
          <el-button link size="small" @click="openEditDialog(row)">编辑</el-button>
          <el-button v-if="row.is_active" link type="warning" size="small" @click="handleToggleActive(row, false)">停用</el-button>
          <el-button v-else link type="success" size="small" @click="handleToggleActive(row, true)">启用</el-button>
          <el-button link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- Edit / Create dialog (nested) -->
    <el-dialog v-model="editVisible" :title="isCreate ? '新建排版模板' : `编辑排版模板 - ${editForm?.name || ''}`" width="800px" destroy-on-close :append-to-body="true">
      <el-form label-position="top" v-if="editForm">
        <el-form-item label="模板名称">
          <el-input v-model="editForm.name" placeholder="输入模板名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="editForm.description" type="textarea" :rows="2" placeholder="可选，简要说明模板用途" />
        </el-form-item>
        <el-form-item label="样式规则">
          <div class="style-editor">
            <el-tabs v-model="activeStyleTab">
              <el-tab-pane v-for="tab in styleTabs" :key="tab.key" :label="tab.label" :name="tab.key">
                <div class="style-form-grid">
                  <el-form-item label="字体">
                    <el-select v-model="currentStyleTab.fontFamily" clearable placeholder="默认">
                      <el-option v-for="f in FONT_OPTIONS" :key="f.value" :label="f.label" :value="f.value" />
                    </el-select>
                  </el-form-item>
                  <el-form-item label="字号">
                    <el-select v-model="currentStyleTab.fontSize" clearable filterable allow-create default-first-option placeholder="默认" @change="handleFontSizeInput">
                      <el-option v-for="s in FONT_SIZE_OPTIONS" :key="s.value" :label="s.label" :value="s.value">
                        <span>{{ s.label }}</span>
                        <span v-if="s.alias" class="font-size-alias">{{ s.alias }}</span>
                      </el-option>
                    </el-select>
                  </el-form-item>
                  <el-form-item label="行高">
                    <el-select v-model="currentStyleTab.lineHeight" clearable placeholder="默认">
                      <el-option v-for="h in LINE_HEIGHT_OPTIONS" :key="h.value" :label="h.label" :value="h.value" />
                    </el-select>
                  </el-form-item>
                  <el-form-item label="首行缩进">
                    <el-select v-model="currentStyleTab.textIndent" clearable placeholder="默认">
                      <el-option v-for="i in TEXT_INDENT_OPTIONS" :key="i.value" :label="i.label" :value="i.value" />
                    </el-select>
                  </el-form-item>
                  <el-form-item label="对齐方式">
                    <el-select v-model="currentStyleTab.textAlign" clearable placeholder="默认">
                      <el-option value="left" label="左对齐" />
                      <el-option value="center" label="居中" />
                      <el-option value="right" label="右对齐" />
                      <el-option value="justify" label="两端对齐" />
                    </el-select>
                  </el-form-item>
                  <el-form-item label="加粗">
                    <el-select v-model="currentStyleTab.fontWeight" clearable placeholder="默认">
                      <el-option v-for="w in FONT_WEIGHT_OPTIONS" :key="w.value" :label="w.label" :value="w.value" />
                    </el-select>
                  </el-form-item>
                  <el-form-item v-if="/^h[2-5]$/.test(activeStyleTab)" label="编号方式">
                    <el-select v-model="currentStyleTab.numbering" clearable placeholder="默认">
                      <el-option v-for="n in NUMBERING_FORMAT_OPTIONS" :key="n.value" :label="n.label" :value="n.value" />
                    </el-select>
                  </el-form-item>
                  <el-form-item label="段前段后间距">
                    <el-input v-model="currentStyleTab.margin" placeholder="如 0 0 0 0（上 右 下 左）" />
                  </el-form-item>
                  <el-form-item label="左右内边距">
                    <el-input v-model="currentStyleTab.padding" placeholder="如 0" />
                  </el-form-item>
                </div>
              </el-tab-pane>
            </el-tabs>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave"><span>保存</span></el-button>
      </template>
    </el-dialog>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Tickets } from '@element-plus/icons-vue'
import { listMyFormatTemplates, createUserFormatTemplate, updateUserFormatTemplate, deleteUserFormatTemplate, type FormatTemplate, type FormatStyleRules, type ElementStyle, FONT_OPTIONS, FONT_SIZE_OPTIONS, LINE_HEIGHT_OPTIONS, TEXT_INDENT_OPTIONS, FONT_WEIGHT_OPTIONS, NUMBERING_FORMAT_OPTIONS, normalizeFontSize } from '@zhishu/editor/api/modules/formatTemplate'
import { formatShortDateTime } from '../../utils/date'
import { getApiErrorMessage } from '../../api/request'

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{
  (e: 'update:modelValue', val: boolean): void
  (e: 'templates-updated'): void
}>()

const dialogVisible = computed({
  get: () => props.modelValue,
  set: val => emit('update:modelValue', val),
})

const templates = ref<FormatTemplate[]>([])
const loading = ref(false)

async function fetchTemplates() {
  loading.value = true
  try {
    const { data } = await listMyFormatTemplates()
    templates.value = data
  } catch {
    ElMessage.error('加载模板列表失败')
  } finally {
    loading.value = false
  }
}

/** 空值显示 -（模板列表占位符），格式统一走 utils/date */
function formatTime(t: string | null) {
  return formatShortDateTime(t, '-')
}

// ---- Edit / Create dialog state ----
const editVisible = ref(false)
const saving = ref(false)
const isCreate = ref(false)
const activeStyleTab = ref('h1')

const editForm = ref<{
  id: string
  name: string
  description: string
  style_rules: FormatStyleRules
} | null>(null)

const styleTabs = [
  { key: 'h1', label: '公文标题' },
  { key: 'p', label: '正文' },
  { key: 'h2', label: '一级标题' },
  { key: 'h3', label: '二级标题' },
  { key: 'h4', label: '三级标题' },
  { key: 'h5', label: '四级标题' },
  { key: 'li', label: '列表项' },
  { key: 'list', label: '列表' },
  { key: 'table', label: '表格' },
]

function ensureStyleEntry(key: string): ElementStyle {
  if (!editForm.value) return {}
  const rules = editForm.value.style_rules as Record<string, ElementStyle>
  if (!rules[key]) {
    rules[key] = {}
  }
  return rules[key]
}

const currentStyleTab = computed<ElementStyle>(() => {
  if (!editForm.value) return {}
  return ensureStyleEntry(activeStyleTab.value)
})

function handleFontSizeInput(val: string | number | undefined) {
  const entry = ensureStyleEntry(activeStyleTab.value)
  if (val === undefined || val === '') {
    entry.fontSize = undefined
    return
  }
  const str = String(val)
  if (!/^\d+(\.\d+)?$/.test(str)) {
    entry.fontSize = undefined
    return
  }
  entry.fontSize = str
}

function openCreateDialog() {
  isCreate.value = true
  activeStyleTab.value = 'p'
  editForm.value = {
    id: '',
    name: '',
    description: '',
    style_rules: {},
  }
  editVisible.value = true
}

function openEditDialog(row: FormatTemplate) {
  isCreate.value = false
  activeStyleTab.value = 'p'
  const rules = JSON.parse(JSON.stringify(row.style_rules)) as Record<string, ElementStyle>
  for (const style of Object.values(rules)) {
    if (style?.fontSize) style.fontSize = normalizeFontSize(style.fontSize)
  }
  editForm.value = {
    id: row.id,
    name: row.name,
    description: row.description,
    style_rules: rules as FormatStyleRules,
  }
  editVisible.value = true
}

async function handleSave() {
  if (!editForm.value) return
  saving.value = true
  try {
    if (isCreate.value) {
      await createUserFormatTemplate({
        name: editForm.value.name,
        description: editForm.value.description,
        style_rules: editForm.value.style_rules,
      })
      ElMessage.success('创建成功')
    } else {
      await updateUserFormatTemplate(editForm.value.id, {
        name: editForm.value.name,
        description: editForm.value.description,
        style_rules: editForm.value.style_rules,
      })
      ElMessage.success('保存成功')
    }
    editVisible.value = false
    await fetchTemplates()
    emit('templates-updated')
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '操作失败'))
  } finally {
    saving.value = false
  }
}

async function handleToggleActive(row: FormatTemplate, active: boolean) {
  try {
    await updateUserFormatTemplate(row.id, { is_active: active })
    ElMessage.success(active ? '已启用' : '已停用')
    await fetchTemplates()
    emit('templates-updated')
  } catch {
    ElMessage.error('操作失败')
  }
}

async function handleDelete(row: FormatTemplate) {
  try {
    await ElMessageBox.confirm(`确定要删除模板「${row.name}」吗？此操作不可撤销。`, '确认删除', { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' })
    await deleteUserFormatTemplate(row.id)
    ElMessage.success('删除成功')
    await fetchTemplates()
    emit('templates-updated')
  } catch {
    // cancelled
  }
}
</script>

<style scoped>
.dialog-toolbar {
  margin-bottom: 16px;
}

.empty-state-wrap {
  height: 300px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-card {
  text-align: center;
  max-width: 320px;
  padding: 48px 32px;
  border: 2px dashed var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}

.empty-icon {
  font-size: 56px;
  color: var(--color-text-placeholder);
}

.empty-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin-top: 16px;
}

.empty-desc {
  font-size: 14px;
  color: var(--color-text-secondary);
  margin-top: 8px;
  line-height: 1.6;
}

.time-text {
  font-size: 13px;
  color: var(--color-text-secondary);
}

.style-editor {
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md, 8px);
  padding: 12px;
  width: 100%;
}

.style-form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-column-gap: 16px;
  column-gap: 16px;
}

.style-form-grid .el-form-item {
  margin-bottom: 12px;
}

.font-size-alias {
  float: right;
  color: var(--color-text-secondary);
  font-size: 12px;
}
</style>
