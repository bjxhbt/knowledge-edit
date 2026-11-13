<template>
  <div class="format-template-page app-page app-page__stack">
    <BaseSection title="排版模板管理" description="管理公文排版模板，编辑器中选择模板后可一键格式化文档。">
      <template #actions>
        <el-button type="primary" :icon="Plus" @click="openCreateDialog"><span>新建模板</span></el-button>
      </template>

      <el-table :data="templates" v-loading="loading" stripe empty-text="暂无模板">
        <el-table-column prop="name" label="名称" width="220" />
        <el-table-column prop="code" label="编码" width="180" />
        <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
        <el-table-column label="分类" width="80" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.category === 'system'" type="warning" size="small">系统</el-tag>
            <el-tag v-else type="success" size="small">用户</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="80" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.is_active" type="success" size="small" effect="dark">启用</el-tag>
            <el-tag v-else type="info" size="small">停用</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="系统" width="60" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.is_system" size="small" type="warning">是</el-tag>
            <span v-else style="color: var(--color-text-placeholder)">-</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" @click="openEditDialog(row)">编辑</el-button>
            <el-button v-if="row.is_system" link type="warning" size="small" @click="handleReset(row)">重置</el-button>
            <el-button v-if="row.is_active" link type="danger" size="small" @click="handleToggleActive(row, false)">停用</el-button>
            <el-button v-else link type="success" size="small" @click="handleToggleActive(row, true)">启用</el-button>
            <el-button v-if="!row.is_system" link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </BaseSection>

    <!-- 新建/编辑弹窗 -->
    <el-dialog v-model="dialogVisible" :title="isCreate ? '新建排版模板' : `编辑排版模板 - ${editForm?.name || ''}`" width="800px" destroy-on-close>
      <el-form label-position="top" v-if="editForm">
        <el-form-item label="模板名称">
          <el-input v-model="editForm.name" placeholder="如：GB/T 9704-2012 标准公文" />
        </el-form-item>
        <el-form-item v-if="isCreate" label="模板编码">
          <el-input v-model="editForm.code" placeholder="如：gb-t-9704-2012（唯一标识，创建后不可修改）" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="editForm.description" type="textarea" :rows="2" placeholder="模板说明" />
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
                  <el-form-item v-if="/^h[2-5]$/.test(tab.key)" label="编号方式">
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
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave"><span>保存</span></el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import BaseSection from '../../components/base/BaseSection.vue'
import { listFormatTemplates, createFormatTemplate, updateFormatTemplate, deleteFormatTemplate, resetFormatTemplate, type FormatTemplate, type FormatStyleRules, type ElementStyle, FONT_OPTIONS, FONT_SIZE_OPTIONS, LINE_HEIGHT_OPTIONS, TEXT_INDENT_OPTIONS, FONT_WEIGHT_OPTIONS, NUMBERING_FORMAT_OPTIONS, normalizeFontSize } from '@zhishu/editor/api/modules/formatTemplate'
import { getApiErrorMessage } from '../../api/request'

const templates = ref<FormatTemplate[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const isCreate = ref(false)

const editForm = ref<{
  id: string
  code: string | null
  name: string
  description: string
  style_rules: FormatStyleRules
} | null>(null)

const activeStyleTab = ref('h1')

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

/** Ensure a style_rules entry exists for the active tab key */
function ensureStyleEntry(key: string): ElementStyle {
  if (!editForm.value) return {}
  const rules = editForm.value.style_rules as Record<string, ElementStyle>
  if (!rules[key]) {
    rules[key] = {}
  }
  return rules[key]
}

/** Reactive proxy: reads/writes directly on editForm.style_rules[activeTab] */
const currentStyleTab = computed<ElementStyle>(() => {
  if (!editForm.value) return {}
  const key = activeStyleTab.value
  return ensureStyleEntry(key)
})

/** 字号输入验证：只允许纯数字（含小数），非法值清空 */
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

async function fetchTemplates() {
  loading.value = true
  try {
    const { data } = await listFormatTemplates()
    templates.value = data
  } catch {
    ElMessage.error('加载模板列表失败')
  } finally {
    loading.value = false
  }
}

function openCreateDialog() {
  isCreate.value = true
  activeStyleTab.value = 'h1'
  editForm.value = {
    id: '',
    code: '',
    name: '',
    description: '',
    style_rules: {},
  }
  activeStyleTab.value = 'p'
  dialogVisible.value = true
}

function openEditDialog(row: FormatTemplate) {
  isCreate.value = false
  activeStyleTab.value = 'h1'
  // Deep-clone and normalize fontSize values (strip "pt" suffix from old data)
  const rules = JSON.parse(JSON.stringify(row.style_rules)) as Record<string, ElementStyle>
  for (const style of Object.values(rules)) {
    if (style?.fontSize) style.fontSize = normalizeFontSize(style.fontSize)
  }
  editForm.value = {
    id: row.id,
    code: row.code,
    name: row.name,
    description: row.description,
    style_rules: rules as FormatStyleRules,
  }
  activeStyleTab.value = 'p'
  dialogVisible.value = true
}

async function handleSave() {
  if (!editForm.value) return
  saving.value = true
  try {
    if (isCreate.value) {
      await createFormatTemplate({
        name: editForm.value.name,
        code: editForm.value.code || undefined,
        description: editForm.value.description,
        style_rules: editForm.value.style_rules,
      })
      ElMessage.success('创建成功')
    } else {
      await updateFormatTemplate(editForm.value.id, {
        name: editForm.value.name,
        description: editForm.value.description,
        style_rules: editForm.value.style_rules,
      })
      ElMessage.success('保存成功')
    }
    dialogVisible.value = false
    await fetchTemplates()
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '操作失败'))
  } finally {
    saving.value = false
  }
}

async function handleReset(row: FormatTemplate) {
  try {
    await ElMessageBox.confirm(`确定要将「${row.name}」重置为默认样式吗？当前的自定义内容将被覆盖。`, '确认重置', { type: 'warning', confirmButtonText: '确认重置', cancelButtonText: '取消' })
    await resetFormatTemplate(row.id)
    ElMessage.success('已重置为默认样式')
    await fetchTemplates()
  } catch {
    // cancelled
  }
}

async function handleToggleActive(row: FormatTemplate, active: boolean) {
  try {
    await updateFormatTemplate(row.id, { is_active: active })
    ElMessage.success(active ? '已启用' : '已停用')
    await fetchTemplates()
  } catch {
    ElMessage.error('操作失败')
  }
}

async function handleDelete(row: FormatTemplate) {
  try {
    await ElMessageBox.confirm(`确定要删除模板「${row.name}」吗？此操作不可撤销。`, '确认删除', { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' })
    await deleteFormatTemplate(row.id)
    ElMessage.success('删除成功')
    await fetchTemplates()
  } catch {
    // cancelled
  }
}

onMounted(() => {
  fetchTemplates()
})
</script>

<style scoped>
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
