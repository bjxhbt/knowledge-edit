<template>
  <div class="role-management">
    <BaseSection title="角色管理" description="配置角色及其权限点；系统内置角色不可删除、超管权限不可缩减">
      <template #actions>
        <el-button type="primary" :icon="Plus" @click="openCreateDialog"><span>新增角色</span></el-button>
      </template>

      <el-table :data="roles" v-loading="loading" stripe>
        <el-table-column prop="name" label="角色名称" min-width="140">
          <template #default="{ row }">
            <span>{{ row.name }}</span>
            <el-tag v-if="row.is_system" type="danger" size="small" effect="plain" style="margin-left: 8px">内置</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="code" label="编码" min-width="140" />
        <el-table-column prop="description" label="描述" min-width="180">
          <template #default="{ row }">{{ row.description || '-' }}</template>
        </el-table-column>
        <el-table-column label="权限点" min-width="90">
          <template #default="{ row }">{{ row.permissions.length }}</template>
        </el-table-column>
        <el-table-column prop="user_count" label="用户数" min-width="90" />
        <el-table-column label="操作" min-width="160" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" @click="openEditDialog(row)">编辑</el-button>
            <el-button link size="small" type="danger" :disabled="row.is_system" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </BaseSection>

    <el-dialog v-model="showDialog" :title="editingId ? '编辑角色' : '新增角色'" width="640px" :append-to-body="true">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="80px">
        <el-form-item label="名称" prop="name">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item label="编码" prop="code">
          <el-input v-model="form.code" :disabled="!!editingId" :placeholder="editingId ? '编码不可修改' : '唯一编码，如 editor'" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="权限点">
          <div class="perm-toolbar">
            <el-button text size="small" @click="selectAllPerms"><span>全选</span></el-button>
            <el-button text size="small" @click="form.permissions = []"><span>清空</span></el-button>
            <span v-if="editingId && editingRole?.is_system" class="perm-tip">内置角色权限仅可增加，不可缩减</span>
          </div>
          <el-checkbox-group v-model="form.permissions" class="perm-groups">
            <div v-for="g in groupedPermissions" :key="g.group" class="perm-group">
              <div class="perm-group-title">
                <span>{{ g.group }}</span>
                <el-checkbox :model-value="isGroupAll(g)" :indeterminate="isGroupIndeterminate(g)" @change="(val: boolean) => toggleGroup(g, val)">本组全选</el-checkbox>
              </div>
              <el-checkbox v-for="p in g.items" :key="p.code" :value="p.code" class="perm-item">
                <span>{{ p.name }}</span>
                <span class="perm-desc">{{ p.description }}</span>
              </el-checkbox>
            </div>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showDialog = false"><span>取消</span></el-button>
        <el-button type="primary" :loading="saving" @click="handleSave"><span>保存</span></el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { listRoles, createRole, updateRole, deleteRole, getPermissions, type RoleInfo, type PermissionMeta } from '../../api/modules/role'
import BaseSection from '../../components/base/BaseSection.vue'
import { getApiErrorMessage } from '../../api/request'

const roles = ref<RoleInfo[]>([])
const permissions = ref<PermissionMeta[]>([])
const loading = ref(false)
const saving = ref(false)
const showDialog = ref(false)
const formRef = ref()
const editingId = ref('')
const editingRole = ref<RoleInfo | null>(null)

const form = reactive({
  name: '',
  code: '',
  description: '',
  permissions: [] as string[],
})

const rules = {
  name: [{ required: true, message: '请输入角色名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入角色编码', trigger: 'blur' }],
}

const groupedPermissions = computed(() => {
  const map = new Map<string, PermissionMeta[]>()
  for (const p of permissions.value) {
    if (!map.has(p.group)) map.set(p.group, [])
    map.get(p.group)!.push(p)
  }
  return Array.from(map, ([group, items]) => ({ group, items }))
})

function selectAllPerms() {
  form.permissions = permissions.value.map(p => p.code)
}

function isGroupAll(g: { items: PermissionMeta[] }): boolean {
  return g.items.every(p => form.permissions.includes(p.code))
}

function isGroupIndeterminate(g: { items: PermissionMeta[] }): boolean {
  const some = g.items.some(p => form.permissions.includes(p.code))
  return some && !isGroupAll(g)
}

function toggleGroup(g: { items: PermissionMeta[] }, val: boolean) {
  const codes = g.items.map(p => p.code)
  if (val) {
    form.permissions = Array.from(new Set([...form.permissions, ...codes]))
  } else {
    form.permissions = form.permissions.filter(c => !codes.includes(c))
  }
}

async function loadRoles() {
  loading.value = true
  try {
    const res = await listRoles()
    roles.value = res.data
  } catch {
    ElMessage.error('加载角色列表失败')
  } finally {
    loading.value = false
  }
}

async function loadPermissions() {
  try {
    const res = await getPermissions()
    permissions.value = res.data
  } catch {
    /* ignore */
  }
}

function openCreateDialog() {
  editingId.value = ''
  editingRole.value = null
  form.name = ''
  form.code = ''
  form.description = ''
  form.permissions = []
  showDialog.value = true
}

function openEditDialog(row: RoleInfo) {
  editingId.value = row.id
  editingRole.value = row
  form.name = row.name
  form.code = row.code
  form.description = row.description || ''
  form.permissions = [...row.permissions]
  showDialog.value = true
}

async function handleSave() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    if (editingId.value) {
      await updateRole(editingId.value, {
        name: form.name,
        description: form.description || undefined,
        permissions: form.permissions,
      })
      ElMessage.success('更新成功')
    } else {
      await createRole({
        name: form.name,
        code: form.code,
        description: form.description || undefined,
        permissions: form.permissions,
      })
      ElMessage.success('创建成功')
    }
    showDialog.value = false
    await loadRoles()
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function handleDelete(row: RoleInfo) {
  try {
    await ElMessageBox.confirm(`确定要删除角色「${row.name}」吗？${row.user_count > 0 ? '该角色已被 ' + row.user_count + ' 个用户引用，无法删除。' : ''}`, '删除确认', { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' })
    await deleteRole(row.id)
    ElMessage.success('删除成功')
    await loadRoles()
  } catch (e: unknown) {
    if (e !== 'cancel') {
      ElMessage.error(getApiErrorMessage(e, '删除失败'))
    }
  }
}

onMounted(() => {
  loadRoles()
  loadPermissions()
})
</script>

<style scoped>
.perm-toolbar {
  display: flex;
  align-items: center;
  margin-bottom: var(--space-2);
}

.perm-toolbar > * {
  margin-right: var(--space-3);
}

.perm-tip {
  font-size: var(--font-size-xs);
  color: var(--color-warning-text);
}

.perm-groups {
  width: 100%;
}

.perm-group {
  margin-bottom: var(--space-3);
  padding: var(--space-3);
  background: var(--color-surface-subtle);
  border-radius: var(--radius-md);
}

.perm-group-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-2);
  font-size: var(--font-size-sm);
  font-weight: 600;
  color: var(--color-text-secondary);
}

.perm-item {
  display: block;
  margin-bottom: var(--space-2);
}

.perm-desc {
  margin-left: var(--space-2);
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  font-weight: normal;
}
</style>
