<template>
  <div class="prompt-template-page app-page app-page__stack">
    <BaseSection title="提示词模板管理" description="管理系统中所有 AI 提示词，修改后立即生效，无需重新部署。">
      <el-tabs v-model="activeCategory" @tab-change="handleCategoryChange">
        <el-tab-pane v-for="cat in categories" :key="cat.code" :label="cat.label" :name="cat.code" />
      </el-tabs>

      <el-table :data="filteredTemplates" v-loading="loading" stripe empty-text="暂无模板">
        <el-table-column prop="name" label="名称" width="200" />
        <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag v-if="row.is_active" type="success" size="small" effect="dark">启用</el-tag>
            <el-tag v-else type="info" size="small">停用</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="内置" width="60">
          <template #default="{ row }">
            <el-tag v-if="row.is_builtin" size="small" type="warning">是</el-tag>
            <span v-else style="color: var(--color-text-placeholder)">-</span>
          </template>
        </el-table-column>
        <el-table-column label="变量" width="70" align="center">
          <template #default="{ row }">
            <template v-if="row.variable_schema && row.variable_schema.length">
              <el-tooltip :content="row.variable_schema.map((v: { label: string }) => v.label).join('、')" placement="top">
                <el-tag size="small">{{ row.variable_schema.length }} 个</el-tag>
              </el-tooltip>
            </template>
            <span v-else style="color: var(--color-text-placeholder)">-</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" @click="openEditDialog(row)">编辑</el-button>
            <el-button v-if="row.is_builtin" link type="warning" size="small" @click="handleReset(row)">重置</el-button>
            <el-button v-if="row.is_active" link type="danger" size="small" @click="handleToggleActive(row, false)">停用</el-button>
            <el-button v-else link type="success" size="small" @click="handleToggleActive(row, true)">启用</el-button>
          </template>
        </el-table-column>
      </el-table>
    </BaseSection>

    <!-- 编辑弹窗 -->
    <el-dialog v-model="editDialogVisible" :title="`编辑提示词 - ${editForm?.name || ''}`" width="720px" destroy-on-close>
      <el-form label-position="top" v-if="editForm">
        <el-form-item label="名称">
          <el-input v-model="editForm.name" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="editForm.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item v-if="editForm._variables?.length" label="变量定义（只读）">
          <div class="variable-list">
            <el-tag v-for="v in editForm._variables" :key="v.name" size="small" style="margin: 2px 4px 2px 0"> {{ v.label }}（{{ v.name }}{{ v.required ? '，必填' : '' }}） </el-tag>
          </div>
        </el-form-item>
        <el-form-item label="提示词正文">
          <el-input v-model="editForm.content" type="textarea" :rows="16" placeholder="输入提示词内容，支持 {variable} 占位符" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import BaseSection from '../../components/base/BaseSection.vue'
import { listTemplates, listCategories, updateTemplate, resetTemplate, type PromptTemplate, type Category } from '../../api/modules/promptTemplate'

const templates = ref<PromptTemplate[]>([])
const categories = ref<Category[]>([])
const activeCategory = ref('')
const loading = ref(false)
const editDialogVisible = ref(false)
const saving = ref(false)

const editForm = ref<{
  code: string
  name: string
  description: string
  content: string
  _variables: Array<{ name: string; label: string; type: string; required: boolean }> | null
} | null>(null)

const filteredTemplates = computed(() => {
  if (!activeCategory.value) return templates.value
  return templates.value.filter(t => t.category === activeCategory.value)
})

async function fetchCategories() {
  try {
    const { data } = await listCategories()
    categories.value = data
    if (data.length && !activeCategory.value) {
      activeCategory.value = data[0].code
    }
  } catch {
    categories.value = []
  }
}

async function fetchTemplates() {
  loading.value = true
  try {
    const { data } = await listTemplates()
    templates.value = data
  } catch {
    ElMessage.error('加载模板列表失败')
  } finally {
    loading.value = false
  }
}

function handleCategoryChange() {
  // 数据已全量加载，仅前端过滤
}

function openEditDialog(row: PromptTemplate) {
  editForm.value = {
    code: row.code,
    name: row.name,
    description: row.description,
    content: row.content,
    _variables: row.variable_schema,
  }
  editDialogVisible.value = true
}

async function handleSave() {
  if (!editForm.value) return
  saving.value = true
  try {
    await updateTemplate(editForm.value.code, {
      name: editForm.value.name,
      description: editForm.value.description,
      content: editForm.value.content,
    })
    ElMessage.success('保存成功')
    editDialogVisible.value = false
    await fetchTemplates()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

async function handleReset(row: PromptTemplate) {
  try {
    await ElMessageBox.confirm(`确定要将「${row.name}」重置为默认提示词吗？当前的自定义内容将被覆盖。`, '确认重置', { type: 'warning', confirmButtonText: '确认重置', cancelButtonText: '取消' })
    await resetTemplate(row.code)
    ElMessage.success('已重置为默认提示词')
    await fetchTemplates()
  } catch {
    // cancelled
  }
}

async function handleToggleActive(row: PromptTemplate, active: boolean) {
  try {
    await updateTemplate(row.code, { is_active: active })
    ElMessage.success(active ? '已启用' : '已停用')
    await fetchTemplates()
  } catch {
    ElMessage.error('操作失败')
  }
}

onMounted(() => {
  fetchCategories()
  fetchTemplates()
})
</script>

<style scoped>
.variable-list {
  background: var(--color-bg-secondary, #f5f7fa);
  border-radius: var(--radius-md, 8px);
  padding: 8px 12px;
  width: 100%;
}
</style>
