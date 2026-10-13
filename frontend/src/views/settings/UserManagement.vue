<template>
  <div class="user-management">
    <BaseSection title="用户管理" description="管理系统用户账号、角色分配、来源与启用状态">
      <template #actions>
        <el-button type="primary" :icon="Plus" @click="openAddDialog"><span>新增用户</span></el-button>
      </template>

      <!-- 统计概览 -->
      <div class="um-stats">
        <BaseStatCard :value="stats.total" label="用户总数" tone="primary" />
        <BaseStatCard :value="stats.active" label="启用" tone="success" />
        <BaseStatCard :value="stats.disabled" label="禁用" tone="warning" />
      </div>

      <!-- 工具条：搜索 + 筛选 -->
      <div class="um-toolbar">
        <el-input v-model="search" placeholder="搜索用户名 / 显示名" :prefix-icon="Search" clearable style="width: 240px" @keyup.enter="applySearch" @clear="applySearch" />
        <el-select v-model="roleFilter" placeholder="全部角色" clearable style="width: 160px" @change="reload">
          <el-option v-for="r in roles" :key="r.id" :label="r.name" :value="r.id" />
        </el-select>
        <el-select v-model="statusFilter" placeholder="全部状态" clearable style="width: 140px" @change="reload">
          <el-option label="启用" :value="true" />
          <el-option label="禁用" :value="false" />
        </el-select>
        <el-select v-model="sourceFilter" placeholder="全部来源" clearable style="width: 140px" @change="reload">
          <el-option label="本地" value="local" />
          <el-option label="单点登录" value="sso" />
          <el-option label="协同办公" value="cos" />
        </el-select>
        <el-select v-if="isSuperAdmin" v-model="tenantFilter" placeholder="全部租户" clearable style="width: 160px" @change="onTenantFilterChange">
          <el-option v-for="t in tenants" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>
        <el-tree-select v-model="deptFilter" :data="filterDeptTree" :props="{ label: 'name', children: 'children' }" node-key="id" check-strictly :render-after-expand="false" default-expand-all placeholder="全部部门" clearable style="width: 220px" @change="reload" />
        <el-button @click="applySearch"><span>查询</span></el-button>
        <el-button v-if="search || roleFilter || statusFilter || sourceFilter || tenantFilter || deptFilter" text @click="resetFilter"><span>重置</span></el-button>
      </div>

      <!-- 批量操作条 -->
      <div v-if="selected.length" class="um-batch">
        <span>已选 {{ selected.length }} 项</span>
        <el-button size="small" @click="handleBatch('enable')"><span>批量启用</span></el-button>
        <el-button size="small" @click="handleBatch('disable')"><span>批量禁用</span></el-button>
        <el-button size="small" type="danger" @click="handleBatch('delete')"><span>批量删除</span></el-button>
      </div>

      <el-table :data="users" v-loading="loading" stripe @selection-change="onSelectionChange">
        <el-table-column type="selection" width="44" />
        <el-table-column prop="username" label="用户名" min-width="140" />
        <el-table-column prop="display_name" label="显示名" min-width="120">
          <template #default="{ row }">{{ row.display_name || '-' }}</template>
        </el-table-column>
        <el-table-column label="角色" min-width="120">
          <template #default="{ row }">
            <el-tag :type="row.role_code === 'super_admin' ? 'danger' : 'primary'" size="small">
              {{ row.role_name || row.role_code || '-' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="来源" min-width="72">
          <template #default="{ row }">
            <el-tag :type="sourceTagType(row.source)" size="small" effect="plain">
              {{ sourceLabel(row.source) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="租户" min-width="88">
          <template #default="{ row }">{{ row.tenant_code || '-' }}</template>
        </el-table-column>
        <el-table-column label="部门" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ row.department_path || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" min-width="68">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'warning'" size="small">
              {{ row.is_active ? '正常' : '禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="140">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" min-width="240" fixed="right">
          <template #default="{ row }">
            <el-button link size="small" @click="openEditDialog(row)">编辑</el-button>
            <el-button link size="small" :disabled="row.source !== 'local'" @click="openResetDialog(row)">重置密码</el-button>
            <el-button link size="small" :type="row.is_active ? 'warning' : 'success'" @click="handleToggleActive(row)">
              {{ row.is_active ? '禁用' : '启用' }}
            </el-button>
            <el-button link size="small" type="danger" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination class="um-pager" :current-page="page" :page-size="page_size" :page-sizes="[10, 20, 50]" :total="total" layout="total, sizes, prev, pager, next" background @current-change="onPageChange" @size-change="onSizeChange" />
    </BaseSection>

    <!-- 新增用户 -->
    <el-dialog v-model="showAddDialog" title="新增用户" width="460px" :append-to-body="true">
      <el-form ref="addFormRef" :model="addForm" :rules="addRules" label-width="80px">
        <el-form-item label="用户名" prop="username">
          <el-input v-model="addForm.username" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="addForm.password" type="password" show-password />
        </el-form-item>
        <el-form-item label="显示名" prop="display_name">
          <el-input v-model="addForm.display_name" placeholder="可选" />
        </el-form-item>
        <el-form-item label="角色" prop="role_id">
          <el-select v-model="addForm.role_id" placeholder="选择角色" style="width: 100%">
            <el-option v-for="r in assignableRoles" :key="r.id" :label="`${r.name}${r.is_system ? '（内置）' : ''}`" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="isSuperAdmin" label="租户">
          <el-select v-model="addForm.tenant_id" placeholder="不选则归默认租户" style="width: 100%" clearable @change="loadDepartments(undefined, true)">
            <el-option v-for="t in tenants" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="部门" prop="department_id">
          <el-tree-select v-model="addForm.department_id" :data="deptTree" :props="{ label: 'name', children: 'children' }" node-key="id" check-strictly :render-after-expand="false" default-expand-all placeholder="不选则不挂部门" clearable style="width: 100%" />
          <div v-if="isSuperAdmin && !addForm.tenant_id" class="form-tip">未选租户时用户将归默认租户，此处仅显示您所属租户的部门，建议先选租户</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showAddDialog = false"><span>取消</span></el-button>
        <el-button type="primary" :loading="saving" @click="handleAddUser"><span>创建</span></el-button>
      </template>
    </el-dialog>

    <!-- 编辑用户 -->
    <el-dialog v-model="showEditDialog" title="编辑用户" width="460px" :append-to-body="true">
      <el-form :model="editForm" label-width="80px">
        <el-form-item label="用户名">
          <el-input :value="editForm.username" disabled />
        </el-form-item>
        <el-form-item label="显示名">
          <el-input v-model="editForm.display_name" />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="editForm.role_id" style="width: 100%">
            <el-option v-for="r in assignableRoles" :key="r.id" :label="`${r.name}${r.is_system ? '（内置）' : ''}`" :value="r.id" />
          </el-select>
          <div v-if="editForm.source !== 'local'" class="form-tip">该用户来源「{{ sourceLabel(editForm.source) }}」，角色可能在下次登录时被平台同步覆盖</div>
        </el-form-item>
        <el-form-item label="租户">
          <el-select v-if="isSuperAdmin" v-model="editForm.tenant_id" placeholder="选择租户" style="width: 100%" @change="loadDepartments(editForm.tenant_id || undefined, true)">
            <el-option v-for="t in tenants" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <el-input v-else :value="editForm.tenant_id || '-'" disabled />
          <div v-if="!isSuperAdmin" class="form-tip">仅平台超管可修改</div>
          <div class="form-tip">改租户后，历史文档留原租户，仅影响后续新建文档归属</div>
        </el-form-item>
        <el-form-item label="部门">
          <el-tree-select v-model="editForm.department_id" :data="deptTree" :props="{ label: 'name', children: 'children' }" node-key="id" check-strictly :render-after-expand="false" default-expand-all placeholder="不选则不挂部门" clearable style="width: 100%" />
          <div class="form-tip">调整部门后，用户可见范围与 AI 问答引用的文档范围随之变化</div>
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="editForm.is_active" active-text="启用" inactive-text="禁用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showEditDialog = false"><span>取消</span></el-button>
        <el-button type="primary" :loading="saving" @click="handleUpdateUser"><span>保存</span></el-button>
      </template>
    </el-dialog>

    <!-- 重置密码 -->
    <el-dialog v-model="showResetDialog" title="重置密码" width="440px" :append-to-body="true">
      <el-form :model="resetForm" label-width="80px">
        <el-form-item label="用户">
          <el-input :value="resetForm.username" disabled />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="resetForm.new_password" type="password" show-password placeholder="至少6个字符" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showResetDialog = false"><span>取消</span></el-button>
        <el-button type="primary" :loading="saving" @click="handleResetPassword"><span>重置</span></el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search } from '@element-plus/icons-vue'
import { listUsers, registerUser, updateUser, deleteUser, resetPassword, batchUsers, type UserInfo } from '../../api/modules/auth'
import { listRoles, type RoleInfo } from '../../api/modules/role'
import { listTenants, type TenantInfo } from '../../api/modules/tenant'
import { getDepartmentTree, getDepartmentListReadonly, type DepartmentInfo, type DepartmentTreeNode } from '../../api/modules/department'
import { useUserStore } from '../../stores/user'
import BaseStatCard from '../../components/base/BaseStatCard.vue'
import BaseSection from '../../components/base/BaseSection.vue'
import { formatDateTime as formatTime } from '../../utils/date'
import { getApiErrorMessage } from '../../api/request'

const userStore = useUserStore()
const isSuperAdmin = computed(() => userStore.user?.role_code === 'super_admin')

const users = ref<UserInfo[]>([])
const roles = ref<RoleInfo[]>([])
// 可分配角色：超管可分配全部；非超管（租户管理员）仅可分配普通用户
const assignableRoles = computed(() => (isSuperAdmin.value ? roles.value : roles.value.filter(r => r.code === 'user')))
const loading = ref(false)
const saving = ref(false)
const total = ref(0)
const page = ref(1)
const page_size = ref(20)
const search = ref('')
const roleFilter = ref('')
const statusFilter = ref<boolean | ''>('')
const sourceFilter = ref<'' | 'local' | 'sso' | 'cos'>('')
const tenantFilter = ref('')
// 部门筛选（含子部门，后端按 path 前缀匹配）：树数据随租户筛选联动
const deptFilter = ref('')
// 筛选区部门树（与新增/编辑弹窗的 deptTree 分离，切换租户筛选时独立重载）
const filterDeptTree = ref<DepartmentTreeNode[]>([])

/** 租户筛选变化：部门筛选联动重载树并清空已选（旧部门不属于新租户） */
async function onTenantFilterChange() {
  deptFilter.value = ''
  await loadFilterDeptTree()
  reload()
}

/** 拉取筛选区部门树（超管按筛选租户、其余本租户；失败静默置空不阻塞列表） */
async function loadFilterDeptTree() {
  try {
    if (isSuperAdmin.value && tenantFilter.value) {
      const res = await getDepartmentTree({ tenant_id: tenantFilter.value, include_inactive: false })
      filterDeptTree.value = res.data || []
    } else {
      const res = await getDepartmentListReadonly()
      filterDeptTree.value = buildDeptTree(res.data || [])
    }
  } catch {
    filterDeptTree.value = []
  }
}
const selected = ref<UserInfo[]>([])

const tenants = ref<TenantInfo[]>([])

// 部门树（新建用户选部门用）：超管按所选租户拉取；非超管用只读接口（恒本租户）
const deptTree = ref<DepartmentTreeNode[]>([])

/** 平铺部门列表组装为树（readonly 接口无 children，按 parent_id 组装） */
function buildDeptTree(list: Omit<DepartmentInfo, 'member_count'>[]): DepartmentTreeNode[] {
  const map = new Map<string, DepartmentTreeNode>()
  list.forEach(d => map.set(d.id, { ...d, member_count: 0, children: [] }))
  const roots: DepartmentTreeNode[] = []
  list.forEach(d => {
    const node = map.get(d.id)!
    if (d.parent_id && map.has(d.parent_id)) {
      map.get(d.parent_id)!.children.push(node)
    } else {
      roots.push(node)
    }
  })
  return roots
}

/** 拉取部门树供部门下拉选择（新建按表单租户、编辑按用户租户；失败静默置空不阻塞保存） */
async function loadDepartments(forTenantId?: string, resetSelection = false) {
  // 目标租户：显式指定（编辑场景按用户租户）> 新建表单所选租户 > 超管自身/普通用户本租户
  const tid = forTenantId || addForm.tenant_id
  if (resetSelection) {
    // 用户主动切换租户：旧选中部门已不属于新租户，清空（编辑场景打开回显时不清空）
    if (editingUserId.value) editForm.department_id = null
    else addForm.department_id = null
  }
  try {
    if (isSuperAdmin.value && tid) {
      // 管理端树支持租户参数（超管可查任意租户的部门树，返回已组装好的树）
      const res = await getDepartmentTree({ tenant_id: tid, include_inactive: false })
      deptTree.value = res.data || []
    } else {
      // 非超管 / 超管未选租户：只读接口（本租户启用部门，平铺需自行组装树）
      const res = await getDepartmentListReadonly()
      deptTree.value = buildDeptTree(res.data || [])
    }
  } catch {
    deptTree.value = []
  }
}

const stats = reactive({ total: 0, active: 0, disabled: 0 })

const showAddDialog = ref(false)
const showEditDialog = ref(false)
const showResetDialog = ref(false)
const addFormRef = ref()
const editingUserId = ref('')
// 打开编辑弹窗时的原部门 id（null=无部门）：判断部门是否变化，决定是否提交 department_id
const originalDepartmentId = ref<string | null>(null)

const addForm = reactive({
  username: '',
  password: '',
  display_name: '',
  role_id: '',
  tenant_id: '',
  department_id: null as string | null,
})

const editForm = reactive({
  username: '',
  display_name: '',
  role_id: '',
  is_active: true,
  source: 'local' as 'local' | 'sso' | 'cos',
  tenant_id: '' as string,
  department_id: null as string | null,
})

const resetForm = reactive({
  id: '',
  username: '',
  new_password: '',
})

const addRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码至少6个字符', trigger: 'blur' },
  ],
  role_id: [{ required: true, message: '请选择角色', trigger: 'change' }],
}

function sourceLabel(s: string): string {
  if (s === 'sso') return '单点登录'
  if (s === 'cos') return '协同办公'
  return '本地'
}

function sourceTagType(s: string): 'primary' | 'success' | 'warning' {
  if (s === 'sso') return 'success'
  if (s === 'cos') return 'warning'
  return 'primary'
}

async function loadRoles() {
  try {
    const res = await listRoles()
    roles.value = res.data
  } catch {
    ElMessage.error('加载角色列表失败')
  }
}

async function loadTenants() {
  if (!isSuperAdmin.value) return
  try {
    const res = await listTenants()
    tenants.value = res.data
  } catch {
    ElMessage.error('加载租户列表失败')
  }
}

async function loadUsers() {
  loading.value = true
  try {
    const params: Record<string, unknown> = {
      page: page.value,
      page_size: page_size.value,
    }
    if (search.value) params.search = search.value
    if (roleFilter.value) params.role_id = roleFilter.value
    if (statusFilter.value !== '') params.is_active = statusFilter.value
    if (sourceFilter.value) params.source = sourceFilter.value
    if (tenantFilter.value) params.tenant_id = tenantFilter.value
    if (deptFilter.value) params.department_id = deptFilter.value
    const res = await listUsers(params as never)
    users.value = res.data.items
    total.value = res.data.total
  } catch {
    ElMessage.error('加载用户列表失败')
  } finally {
    loading.value = false
  }
}

async function loadStats() {
  try {
    const tid = tenantFilter.value || undefined
    const all = await listUsers({ page_size: 1, tenant_id: tid } as never)
    const active = await listUsers({ is_active: true, page_size: 1, tenant_id: tid } as never)
    const disabled = await listUsers({ is_active: false, page_size: 1, tenant_id: tid } as never)
    stats.total = all.data.total
    stats.active = active.data.total
    stats.disabled = disabled.data.total
  } catch {
    /* ignore */
  }
}

function reload() {
  page.value = 1
  loadUsers()
}

function applySearch() {
  reload()
}

function resetFilter() {
  search.value = ''
  roleFilter.value = ''
  statusFilter.value = ''
  sourceFilter.value = ''
  tenantFilter.value = ''
  deptFilter.value = ''
  reload()
}

function onPageChange(p: number) {
  page.value = p
  loadUsers()
}

function onSizeChange(s: number) {
  page_size.value = s
  page.value = 1
  loadUsers()
}

function onSelectionChange(rows: UserInfo[]) {
  selected.value = rows
}

function openAddDialog() {
  addForm.username = ''
  addForm.password = ''
  addForm.display_name = ''
  addForm.role_id = ''
  addForm.tenant_id = ''
  addForm.department_id = null
  showAddDialog.value = true
  loadDepartments()
}

function openEditDialog(row: UserInfo) {
  editingUserId.value = row.id
  editForm.username = row.username
  editForm.display_name = row.display_name || ''
  editForm.role_id = row.role_id || ''
  editForm.is_active = row.is_active
  editForm.source = row.source
  editForm.tenant_id = row.tenant_id || ''
  editForm.department_id = row.department_id || null
  originalDepartmentId.value = editForm.department_id
  showEditDialog.value = true
  // 按用户所属租户加载部门树（编辑回显选中；超管跨租户用户也能正确取树）
  loadDepartments(row.tenant_id || undefined)
}

function openResetDialog(row: UserInfo) {
  resetForm.id = row.id
  resetForm.username = row.username
  resetForm.new_password = ''
  showResetDialog.value = true
}

async function handleAddUser() {
  const valid = await addFormRef.value?.validate().catch(() => false)
  if (!valid) return
  saving.value = true
  try {
    await registerUser({
      username: addForm.username,
      password: addForm.password,
      display_name: addForm.display_name || undefined,
      role_id: addForm.role_id,
      // 仅超管可指定租户；非超管不传，后端强制本租户
      ...(isSuperAdmin.value && addForm.tenant_id ? { tenant_id: addForm.tenant_id } : {}),
      // 可选部门：同租户校验由后端负责
      ...(addForm.department_id ? { department_id: addForm.department_id } : {}),
    })
    ElMessage.success('用户创建成功')
    showAddDialog.value = false
    await Promise.all([loadUsers(), loadStats()])
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '创建失败'))
  } finally {
    saving.value = false
  }
}

async function handleUpdateUser() {
  saving.value = true
  try {
    await updateUser(editingUserId.value, {
      display_name: editForm.display_name || undefined,
      role_id: editForm.role_id || undefined,
      is_active: editForm.is_active,
      // 仅超管可改租户；非超管不传 tenant_id，避免后端误判改租户而 403
      ...(isSuperAdmin.value ? { tenant_id: editForm.tenant_id || undefined } : {}),
      // 部门仅在变化时提交：换绑传新 id，清除传 null（null 不会被 undefined 展开吞掉，需显式构造）
      ...(editForm.department_id !== originalDepartmentId.value ? { department_id: editForm.department_id } : {}),
    })
    ElMessage.success('更新成功')
    showEditDialog.value = false
    await Promise.all([loadUsers(), loadStats()])
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '更新失败'))
  } finally {
    saving.value = false
  }
}

async function handleResetPassword() {
  if (!resetForm.new_password || resetForm.new_password.length < 6) {
    ElMessage.warning('密码至少6个字符')
    return
  }
  saving.value = true
  try {
    await resetPassword(resetForm.id, resetForm.new_password)
    ElMessage.success('密码已重置')
    showResetDialog.value = false
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '重置失败'))
  } finally {
    saving.value = false
  }
}

async function handleToggleActive(row: UserInfo) {
  const action = row.is_active ? '禁用' : '启用'
  try {
    await ElMessageBox.confirm(`确定要${action}用户「${row.username}」吗？`, '确认', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await updateUser(row.id, { is_active: !row.is_active })
    ElMessage.success(`${action}成功`)
    await Promise.all([loadUsers(), loadStats()])
  } catch (e: unknown) {
    if (e !== 'cancel') {
      ElMessage.error(getApiErrorMessage(e, `${action}失败`))
    }
  }
}

async function handleDelete(row: UserInfo) {
  try {
    await ElMessageBox.confirm(`确定要删除用户「${row.username}」吗？此操作不可撤销。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await deleteUser(row.id)
    ElMessage.success('删除成功')
    await Promise.all([loadUsers(), loadStats()])
  } catch (e: unknown) {
    if (e !== 'cancel') {
      ElMessage.error(getApiErrorMessage(e, '删除失败'))
    }
  }
}

async function handleBatch(action: 'enable' | 'disable' | 'delete') {
  const ids = selected.value.map(u => u.id)
  const label = action === 'enable' ? '启用' : action === 'disable' ? '禁用' : '删除'
  try {
    await ElMessageBox.confirm(`确定要批量${label}选中的 ${ids.length} 个用户吗？`, '批量操作', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await batchUsers(ids, action)
    ElMessage.success(`批量${label}成功`)
    selected.value = []
    await Promise.all([loadUsers(), loadStats()])
  } catch (e: unknown) {
    if (e !== 'cancel') {
      ElMessage.error(getApiErrorMessage(e, `批量${label}失败`))
    }
  }
}

onMounted(() => {
  loadRoles()
  loadTenants()
  loadUsers()
  loadStats()
  loadFilterDeptTree()
})
</script>

<style scoped>
.um-stats {
  display: flex;
  flex-wrap: wrap;
  margin-bottom: var(--space-4);
}

.um-stats > * {
  margin-right: var(--space-4);
  margin-bottom: var(--space-3);
  flex: 1 1 160px;
  min-width: 0;
}

.um-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: var(--space-4);
}

.um-toolbar > * {
  margin-right: var(--space-3);
  margin-bottom: var(--space-2);
}

.um-batch {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  padding: var(--space-2) var(--space-4);
  margin-bottom: var(--space-3);
  background: var(--color-primary-light);
  border-radius: var(--radius-md);
}

.um-batch > span {
  margin-right: var(--space-4);
  color: var(--color-primary);
  font-size: var(--font-size-sm);
}

.um-batch > * {
  margin-right: var(--space-2);
}

.um-pager {
  margin-top: var(--space-4);
  justify-content: flex-end;
}

.form-tip {
  margin-top: 4px;
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  line-height: 1.5;
}
</style>
