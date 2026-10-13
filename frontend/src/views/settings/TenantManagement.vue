<template>
  <BaseSection title="租户管理" description="管理租户及其品牌、主题与 AI 配置。主题由超管指定绑定，租户自身不可改">
    <template #actions>
      <el-button type="primary" :icon="Plus" @click="openAddDialog"><span>新增租户</span></el-button>
    </template>

    <!-- 工具条：搜索 + 状态筛选（租户数少，客户端过滤） -->
    <div class="tm-toolbar">
      <el-input v-model="search" placeholder="搜索租户名 / 编码" :prefix-icon="Search" clearable style="width: 240px" />
      <el-select v-model="statusFilter" placeholder="全部状态" clearable style="width: 140px">
        <el-option label="启用" :value="true" />
        <el-option label="停用" :value="false" />
      </el-select>
      <span class="tm-count">共 {{ filteredTenants.length }} 个租户</span>
    </div>

    <el-table :data="filteredTenants" v-loading="loading" stripe>
      <el-table-column prop="name" label="租户名" min-width="140" />
      <el-table-column prop="code" label="编码" min-width="100">
        <template #default="{ row }">
          <span>{{ row.code }}</span>
          <el-tag v-if="row.is_default" size="small" type="success" style="margin-left: 8px">默认</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="主题" min-width="120">
        <template #default="{ row }">
          <span class="theme-cell">
            <span class="theme-dot" :style="{ background: themeColor(row.theme_id) }" />
            {{ themeLabel(row.theme_id) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="品牌主色" min-width="100">
        <template #default="{ row }">
          <span v-if="row.brand?.primary" class="theme-cell">
            <span class="theme-dot" :style="{ background: row.brand.primary }" />
            {{ row.brand.primary }}
          </span>
          <span v-else class="muted">默认</span>
        </template>
      </el-table-column>
      <el-table-column prop="member_count" label="成员数" min-width="80" />
      <el-table-column label="AI 配置" min-width="120">
        <template #default="{ row }">
          <el-tag v-if="row.ai_config?.chat_provider_id" size="small" type="primary">已覆盖</el-tag>
          <span v-else class="muted">全局默认</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" min-width="80">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'warning'" size="small">{{ row.is_active ? '启用' : '停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" min-width="140" fixed="right">
        <template #default="{ row }">
          <el-button link size="small" type="primary" @click="openEditDialog(row)">编辑</el-button>
          <el-button link size="small" type="danger" :disabled="row.is_default || row.member_count > 0" @click="handleDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 新增/编辑对话框 -->
    <el-dialog v-model="showDialog" :title="editingId ? '编辑租户' : '新增租户'" width="520px" :append-to-body="true">
      <el-form :model="form" label-width="96px">
        <el-form-item label="租户名">
          <el-input v-model="form.name" placeholder="如：科技部" />
        </el-form-item>
        <el-form-item label="编码">
          <el-input v-model="form.code" :disabled="!!editingId" placeholder="稳定标识，如 kjb；创建后不可改" />
        </el-form-item>
        <el-form-item label="主题绑定">
          <el-select v-model="form.theme_id" placeholder="默认蓝（不绑定）" clearable style="width: 100%">
            <el-option v-for="t in THEME_OPTS" :key="t.id" :label="t.label" :value="t.id">
              <span class="theme-cell"><span class="theme-dot" :style="{ background: t.color }" />{{ t.label }}</span>
            </el-option>
          </el-select>
          <div class="form-tip">主题由超管指定到租户，租户用户登录即套用且不可自行切换</div>
        </el-form-item>
        <el-form-item label="品牌主色">
          <el-color-picker v-model="form.brand_primary" />
          <span class="muted" style="margin-left: 12px">留空则用主题默认色</span>
        </el-form-item>
        <el-form-item label="产品名称">
          <el-input v-model="form.brand_product_name" placeholder="可选，覆盖默认产品名" />
        </el-form-item>
        <el-form-item label="AI 对话模型">
          <el-select v-model="form.ai_chat_provider_id" placeholder="全局默认（不覆盖）" clearable filterable style="width: 100%">
            <el-option v-for="p in chatProviders" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="AI 向量模型">
          <el-select v-model="form.ai_emb_provider_id" placeholder="全局默认（不覆盖）" clearable filterable style="width: 100%">
            <el-option v-for="p in embProviders" :key="p.id" :label="p.name" :value="p.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.is_active" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showDialog = false"><span>取消</span></el-button>
        <el-button type="primary" :loading="saving" @click="handleSave"><span>保存</span></el-button>
      </template>
    </el-dialog>
  </BaseSection>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search } from '@element-plus/icons-vue'
import { listTenants, createTenant, updateTenant, deleteTenant, type TenantInfo } from '../../api/modules/tenant'
import request, { getApiErrorMessage } from '../../api/request'
import BaseSection from '../../components/base/BaseSection.vue'

// 主题选项（与 themes.ts THEME_PRESETS 对齐）
const THEME_OPTS = [
  { id: '', label: '默认蓝', color: '#2c73c3' },
  { id: 'red', label: '政务红', color: '#c8252a' },
  { id: 'dark', label: '深色', color: '#1a212b' },
]
const THEME_COLOR_MAP: Record<string, string> = { red: '#c8252a', dark: '#1a212b' }
function themeColor(id: string | null): string {
  return THEME_COLOR_MAP[id || ''] || '#2c73c3'
}
function themeLabel(id: string | null): string {
  return THEME_OPTS.find(t => t.id === (id || ''))?.label || '默认蓝'
}

const tenants = ref<TenantInfo[]>([])
const loading = ref(false)
const saving = ref(false)
const showDialog = ref(false)
const editingId = ref('')
const chatProviders = ref<{ id: string; name: string }[]>([])
const embProviders = ref<{ id: string; name: string }[]>([])
const search = ref('')
const statusFilter = ref<boolean | ''>('')

const filteredTenants = computed(() => {
  let list = tenants.value
  const q = search.value.trim().toLowerCase()
  if (q) {
    list = list.filter(t => t.name.toLowerCase().includes(q) || t.code.toLowerCase().includes(q))
  }
  if (statusFilter.value !== '') {
    list = list.filter(t => t.is_active === statusFilter.value)
  }
  return list
})

const form = reactive({
  name: '',
  code: '',
  theme_id: '' as string,
  brand_primary: '',
  brand_product_name: '',
  ai_chat_provider_id: '' as string,
  ai_emb_provider_id: '' as string,
  is_active: true,
})

async function loadTenants() {
  loading.value = true
  try {
    const res = await listTenants()
    tenants.value = res.data
  } catch {
    ElMessage.error('加载租户列表失败')
  } finally {
    loading.value = false
  }
}

async function loadProviders() {
  // 仅超管可达（持 tenant:manage → 必为超管，亦有 ai:config）；失败静默
  try {
    const [chat, emb] = await Promise.all([request.get<{ id: string; name: string }[]>('/config/ai/providers'), request.get<{ id: string; name: string }[]>('/config/ai/emb-providers')])
    chatProviders.value = chat.data || []
    embProviders.value = emb.data || []
  } catch {
    /* ignore */
  }
}

function resetForm() {
  form.name = ''
  form.code = ''
  form.theme_id = ''
  form.brand_primary = ''
  form.brand_product_name = ''
  form.ai_chat_provider_id = ''
  form.ai_emb_provider_id = ''
  form.is_active = true
}

function openAddDialog() {
  editingId.value = ''
  resetForm()
  showDialog.value = true
}

function openEditDialog(row: TenantInfo) {
  editingId.value = row.id
  resetForm()
  form.name = row.name
  form.code = row.code
  form.theme_id = row.theme_id || ''
  form.brand_primary = row.brand?.primary || ''
  form.brand_product_name = row.brand?.productName || ''
  form.ai_chat_provider_id = row.ai_config?.chat_provider_id || ''
  form.ai_emb_provider_id = row.ai_config?.embedding_provider_id || ''
  form.is_active = row.is_active
  showDialog.value = true
}

function buildBrand() {
  const brand: Record<string, string> = {}
  if (form.brand_primary) brand.primary = form.brand_primary
  if (form.brand_product_name) brand.productName = form.brand_product_name
  return Object.keys(brand).length ? brand : undefined
}

function buildAiConfig() {
  const cfg: Record<string, string | null> = {}
  if (form.ai_chat_provider_id) cfg.chat_provider_id = form.ai_chat_provider_id
  if (form.ai_emb_provider_id) cfg.embedding_provider_id = form.ai_emb_provider_id
  // 始终返回对象（空对象 {} = 清除覆盖）；undefined 会被 JSON 丢弃导致后端跳过、无法清除
  return cfg
}

async function handleSave() {
  if (!form.name.trim() || !form.code.trim()) {
    ElMessage.warning('租户名与编码必填')
    return
  }
  saving.value = true
  try {
    const brand = buildBrand()
    if (editingId.value) {
      await updateTenant(editingId.value, {
        name: form.name.trim(),
        brand: brand as never,
        theme_id: form.theme_id,
        ai_config: buildAiConfig() as never,
        is_active: form.is_active,
      })
      ElMessage.success('更新成功')
    } else {
      await createTenant({
        name: form.name.trim(),
        code: form.code.trim(),
        brand: brand as never,
        theme_id: form.theme_id,
        is_active: form.is_active,
      })
      ElMessage.success('创建成功')
    }
    showDialog.value = false
    await loadTenants()
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function handleDelete(row: TenantInfo) {
  try {
    await ElMessageBox.confirm(`确定删除租户「${row.name}」？此操作不可撤销。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await deleteTenant(row.id)
    ElMessage.success('删除成功')
    await loadTenants()
  } catch (e: unknown) {
    if (e !== 'cancel') {
      ElMessage.error(getApiErrorMessage(e, '删除失败'))
    }
  }
}

onMounted(() => {
  loadTenants()
  loadProviders()
})
</script>

<style scoped>
.tm-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: var(--space-4);
}

.tm-toolbar > * {
  margin-right: var(--space-3);
  margin-bottom: var(--space-2);
}

.tm-count {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.theme-cell {
  display: inline-flex;
  align-items: center;
}

.theme-dot {
  display: inline-block;
  width: 14px;
  height: 14px;
  border-radius: var(--radius-pill);
  margin-right: 8px;
  border: 1px solid var(--color-border);
}

.muted {
  color: var(--color-text-placeholder);
}

.form-tip {
  margin-top: 4px;
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  line-height: 1.5;
}
</style>
