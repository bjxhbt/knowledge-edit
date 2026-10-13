<template>
  <BaseSection title="部门管理" description="维护部门树与成员归属。一期一人一部门，调整成员部门会替换其原有部门">
    <template #actions>
      <!-- 超管可切换租户查看/管理对应部门；租户管理员固定本租户 -->
      <el-select v-if="userStore.isSuperAdmin" v-model="selectedTenantId" placeholder="选择租户" filterable style="width: 220px; margin-right: 12px" @change="reloadAll">
        <el-option v-for="t in tenants" :key="t.id" :label="t.name" :value="t.id" />
      </el-select>
      <el-button type="primary" :icon="Plus" @click="openAddDialog(null)"><span>新增部门</span></el-button>
    </template>

    <div class="dm-layout">
      <!-- 左：部门树 -->
      <div class="dm-left">
        <el-input v-model="treeFilter" placeholder="搜索部门名称" :prefix-icon="Search" clearable class="dm-tree-filter" />
        <!-- 列表式表头：与节点行的固定列对齐，标明各列含义 -->
        <div class="dm-tree-head">
          <span class="dm-th-name">部门名称</span>
          <span class="dm-th-sso">外部标识</span>
          <span class="dm-th-sort">排序</span>
          <span class="dm-th-act">操作</span>
        </div>
        <div v-loading="loading" class="dm-tree-wrap">
          <el-tree ref="treeRef" :data="treeData" :props="{ label: 'name', children: 'children' }" node-key="id" :indent="0" :filter-node-method="filterNode" :expand-on-click-node="false" highlight-current default-expand-all @node-click="handleNodeClick">
            <template #default="{ node, data }">
              <div class="dm-tree-row">
                <!-- 层级缩进放在名称列内（树全局 indent=0），保证右侧各列跨层级严格对齐 -->
                <span class="dm-td-name" :style="{ paddingLeft: (node.level - 1) * 16 + 'px' }">
                  {{ data.name }}
                  <el-tag v-if="!data.is_active" size="small" type="info">停用</el-tag>
                  <span v-if="data.member_count" class="dm-tree-count">{{ data.member_count }}人</span>
                </span>
                <span class="dm-td-sso" :title="data.sso_subject || ''">{{ data.sso_subject || '-' }}</span>
                <span class="dm-td-sort">{{ data.sort_order }}</span>
                <span class="dm-td-act" @click.stop>
                  <el-button link size="small" type="primary" @click="openAddDialog(data)">加子级</el-button>
                  <el-button link size="small" type="primary" @click="openEditDialog(data)">编辑</el-button>
                  <el-button link size="small" type="danger" @click="handleDelete(data)">删除</el-button>
                </span>
              </div>
            </template>
          </el-tree>
          <div v-if="!loading && !treeData.length" class="dm-empty">暂无部门，点击右上角「新增部门」创建</div>
        </div>
      </div>

      <!-- 右：选中部门详情 + 成员管理 -->
      <div class="dm-right">
        <template v-if="currentDept">
          <div class="dm-detail-head">
            <div class="dm-detail-info">
              <div class="dm-detail-title">{{ currentDept.name }}</div>
              <div class="dm-detail-meta-row">
                <span class="dm-meta-item">
                  <span class="dm-meta-label">外部标识</span>
                  <span class="dm-meta-value">{{ currentDept.sso_subject || '未设置' }}</span>
                </span>
                <span class="dm-meta-item">
                  <span class="dm-meta-label">排序</span>
                  <span class="dm-meta-value">{{ currentDept.sort_order }}</span>
                </span>
              </div>
            </div>
            <el-button type="primary" :icon="Plus" @click="showMemberDialog = true"><span>添加成员</span></el-button>
          </div>
          <el-table :data="members" v-loading="membersLoading" stripe>
            <el-table-column prop="username" label="用户名" min-width="140" />
            <el-table-column label="显示名" min-width="120">
              <template #default="{ row }">
                <span>{{ row.display_name || '-' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="角色" min-width="120">
              <template #default="{ row }">
                <el-tag v-if="row.role" size="small" type="info">{{ row.role }}</el-tag>
                <span v-else>-</span>
              </template>
            </el-table-column>
            <el-table-column label="来源" min-width="72">
              <template #default="{ row }">
                <el-tag :type="row.source === 'sso' ? 'success' : row.source === 'cos' ? 'warning' : 'primary'" size="small" effect="plain">
                  {{ row.source === 'sso' ? '单点登录' : row.source === 'cos' ? '协同办公' : '本地' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="状态" min-width="68">
              <template #default="{ row }">
                <el-tag :type="row.is_active ? 'success' : 'warning'" size="small">{{ row.is_active ? '启用' : '停用' }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="创建时间" min-width="140">
              <template #default="{ row }">
                <span>{{ formatTime(row.created_at) }}</span>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button link size="small" type="danger" @click="handleRemoveMember(row)">移除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <div>该部门暂无成员</div>
            </template>
          </el-table>
        </template>
        <div v-else class="dm-empty-panel">
          <div class="dm-empty-card">
            <div class="dm-empty-title">未选择部门</div>
            <div class="dm-empty-desc">点击左侧部门树节点查看并管理成员</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 新增/编辑对话框 -->
    <el-dialog v-model="showDialog" :title="editingId ? '编辑部门' : '新增部门'" width="680px" :append-to-body="true">
      <el-form :model="form" label-width="96px">
        <el-form-item v-if="editingId && userStore.isSuperAdmin" label="所属租户">
          <el-select v-model="form.tenant_id" placeholder="选择租户" style="width: 100%">
            <el-option v-for="t in tenants" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <div class="form-tip">变更租户将把该部门及其全部子部门、部门下成员用户整体迁移到目标租户</div>
        </el-form-item>
        <el-form-item label="部门名称">
          <el-input v-model="form.name" placeholder="如：综合处" />
        </el-form-item>
        <el-form-item label="上级部门">
          <el-tree-select v-model="form.parent_id" :data="parentTreeData" :props="{ label: 'name', children: 'children' }" node-key="id" check-strictly :render-after-expand="false" default-expand-all placeholder="无（作为顶层部门）" clearable :disabled="tenantChangedInForm" style="width: 100%" />
          <div class="form-tip">{{ tenantChangedInForm ? '变更租户后部门将挂到目标租户顶层，不能同时调整上级' : '编辑时变更上级即移动部门，其子部门将随之移动' }}</div>
        </el-form-item>
        <el-form-item label="外部标识">
          <el-input v-model="form.sso_subject" placeholder="可选，一体化平台部门标识，用于集成登录匹配" />
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" :max="9999" />
          <span class="form-tip-inline">数值小的排前面</span>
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

    <!-- 添加成员对话框 -->
    <el-dialog v-model="showMemberDialog" title="添加成员" width="480px" :append-to-body="true">
      <el-form label-width="96px">
        <el-form-item label="选择用户">
          <el-select v-model="memberUserId" placeholder="搜索用户名 / 姓名选择" filterable remote :remote-method="searchUsers" :loading="userSearching" style="width: 100%">
            <el-option v-for="u in userOptions" :key="u.id" :label="`${u.display_name || u.username}（${u.username}）`" :value="u.id" />
          </el-select>
          <div class="form-tip">一人一部门：所选用户如已在其他部门，将直接调整到当前部门</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showMemberDialog = false"><span>取消</span></el-button>
        <el-button type="primary" :loading="savingMember" @click="handleAddMember"><span>确定</span></el-button>
      </template>
    </el-dialog>
  </BaseSection>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search } from '@element-plus/icons-vue'
import type { ElTree } from 'element-plus'
import { getDepartmentTree, createDepartment, updateDepartment, moveDepartment, deleteDepartment, listDepartmentMembers, addDepartmentMember, removeDepartmentMember, type DepartmentTreeNode, type DepartmentMember } from '../../api/modules/department'
import { listTenants, type TenantInfo } from '../../api/modules/tenant'
import { listUsers } from '../../api/modules/auth'
import BaseSection from '../../components/base/BaseSection.vue'
import { useUserStore } from '../../stores/user'
import { formatDateTime } from '../../utils/date'
import { getApiErrorMessage } from '../../api/request'

const userStore = useUserStore()
const treeRef = ref<InstanceType<typeof ElTree>>()

// 租户（超管切换视角用）
const tenants = ref<TenantInfo[]>([])
const selectedTenantId = ref('')

// 部门树
const treeData = ref<DepartmentTreeNode[]>([])
const loading = ref(false)
const treeFilter = ref('')

// 选中部门 + 成员
const currentDept = ref<DepartmentTreeNode | null>(null)
const members = ref<DepartmentMember[]>([])
const membersLoading = ref(false)

// 编辑/新增表单
const showDialog = ref(false)
const saving = ref(false)
const editingId = ref('')
const originalParentId = ref<string | null>(null)
const form = reactive({
  name: '',
  parent_id: null as string | null,
  sso_subject: '',
  sort_order: 0,
  is_active: true,
  tenant_id: '',
})

// 打开编辑对话框时的部门原租户（判断租户是否变更用）
const originalTenantId = ref('')

// 成员添加
const showMemberDialog = ref(false)
const savingMember = ref(false)
const memberUserId = ref('')
const userOptions = ref<{ id: string; username: string; display_name: string | null }[]>([])
const userSearching = ref(false)

/** 超管指定租户查询参数；租户管理员不传（后端锁定其租户） */
const tenantParam = computed(() => (userStore.isSuperAdmin && selectedTenantId.value ? { tenant_id: selectedTenantId.value } : undefined))

/** 编辑态是否变更了所属租户（决定上级部门是否锁定 + 提交时是否需二次确认） */
const tenantChangedInForm = computed(() => !!(editingId.value && userStore.isSuperAdmin && form.tenant_id && form.tenant_id !== originalTenantId.value))

/** 上级部门树：编辑态排除自身及子孙（防环） */
const parentTreeData = computed(() => {
  // 非编辑态直接用整棵树
  if (!editingId.value) return treeData.value
  const prune = (nodes: DepartmentTreeNode[]): DepartmentTreeNode[] => nodes.filter(n => !(editingId.value && n.path.startsWith(currentEditingPath.value))).map(n => ({ ...n, children: prune(n.children) }))
  return prune(treeData.value)
})

// 编辑中部门的 path（用于子树排除）
const currentEditingPath = ref('')

// 树过滤：按名称匹配
watch(treeFilter, v => treeRef.value?.filter(v))
function filterNode(value: string, data: DepartmentTreeNode) {
  if (!value) return true
  return data.name.includes(value)
}

// 加载部门树（管理端含停用节点）。keepSelection=true 时保留当前选中（增删改后刷新用）
async function loadTree(keepSelection = false) {
  loading.value = true
  if (!keepSelection) {
    currentDept.value = null
    members.value = []
  }
  try {
    const res = await getDepartmentTree({ ...tenantParam.value, include_inactive: true })
    treeData.value = res.data || []
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '加载部门树失败'))
  } finally {
    loading.value = false
  }
}

// 加载选中部门成员
async function loadMembers(deptId: string) {
  membersLoading.value = true
  try {
    const res = await listDepartmentMembers(deptId)
    members.value = res.data || []
  } catch {
    members.value = []
  } finally {
    membersLoading.value = false
  }
}

// 创建时间格式化（与用户管理一致：YYYY-MM-DD HH:mm）
/** 空值/无效显示 -（成员表占位符），格式统一走 utils/date */
function formatTime(t?: string) {
  return formatDateTime(t, '-')
}

function handleNodeClick(data: DepartmentTreeNode) {
  currentDept.value = data
  loadMembers(data.id)
}

// 超管切换租户后整体重载
function reloadAll() {
  loadTree()
}

function resetForm() {
  form.name = ''
  form.parent_id = null
  form.sso_subject = ''
  form.sort_order = 0
  form.is_active = true
  form.tenant_id = ''
}

function openAddDialog(parent: DepartmentTreeNode | null) {
  editingId.value = ''
  currentEditingPath.value = ''
  originalParentId.value = parent ? parent.id : null
  resetForm()
  form.parent_id = parent ? parent.id : null
  showDialog.value = true
}

function openEditDialog(row: DepartmentTreeNode) {
  editingId.value = row.id
  currentEditingPath.value = row.path
  originalParentId.value = row.parent_id
  originalTenantId.value = row.tenant_id || ''
  resetForm()
  form.name = row.name
  form.parent_id = row.parent_id || null
  form.sso_subject = row.sso_subject || ''
  form.sort_order = row.sort_order
  form.is_active = row.is_active
  form.tenant_id = row.tenant_id || ''
  showDialog.value = true
}

async function handleSave() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写部门名称')
    return
  }
  // 变更租户需二次确认：提醒级联影响（子部门 + 成员用户整体迁移）
  if (tenantChangedInForm.value) {
    const targetName = tenants.value.find(t => t.id === form.tenant_id)?.name || form.tenant_id
    try {
      await ElMessageBox.confirm(`确定将部门「${form.name.trim()}」的所属租户变更为「${targetName}」？该部门及其全部子部门、部门下的成员用户将整体迁移到「${targetName}」，部门将挂到其顶层。此操作影响范围较大，请谨慎确认。`, '变更租户确认', {
        confirmButtonText: '确认迁移',
        cancelButtonText: '取消',
        type: 'warning',
      })
    } catch {
      return
    }
  }
  saving.value = true
  try {
    if (!editingId.value) {
      // 新增：parent_id 为 null 表示顶层
      await createDepartment({
        name: form.name.trim(),
        parent_id: form.parent_id || null,
        ...tenantParam.value,
        sso_subject: form.sso_subject.trim() || null,
        sort_order: form.sort_order,
        is_active: form.is_active,
      })
      ElMessage.success('创建成功')
    } else {
      // 编辑：上级变化先移动（后端重算整棵子树 path），再更新其他字段
      // 租户变更时后端会将部门挂到新租户顶层，此处的上级须保持原值不动
      const newParent = tenantChangedInForm.value ? originalParentId.value : form.parent_id || null
      if (newParent !== originalParentId.value) {
        await moveDepartment(editingId.value, newParent)
      }
      await updateDepartment(editingId.value, {
        name: form.name.trim(),
        sso_subject: form.sso_subject.trim() || null,
        sort_order: form.sort_order,
        is_active: form.is_active,
        ...(tenantChangedInForm.value ? { tenant_id: form.tenant_id } : {}),
      })
      ElMessage.success('更新成功')
    }
    showDialog.value = false
    await loadTree(true)
    // 编辑的是当前选中部门时同步右侧成员面板标题
    if (editingId.value && currentDept.value && currentDept.value.id === editingId.value) {
      const refreshed = findNode(treeData.value, editingId.value)
      if (refreshed) currentDept.value = refreshed
    }
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '保存失败'))
  } finally {
    saving.value = false
  }
}

// 递归查找树节点（编辑后同步右侧标题用）
function findNode(nodes: DepartmentTreeNode[], id: string): DepartmentTreeNode | null {
  for (const n of nodes) {
    if (n.id === id) return n
    const hit = findNode(n.children, id)
    if (hit) return hit
  }
  return null
}

async function handleDelete(row: DepartmentTreeNode) {
  try {
    await ElMessageBox.confirm(`确定删除部门「${row.name}」？此操作不可撤销。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await deleteDepartment(row.id)
    ElMessage.success('删除成功')
    // 删除的是当前选中部门时清空右侧
    if (currentDept.value?.id === row.id) {
      currentDept.value = null
      members.value = []
    }
    await loadTree()
  } catch (e: unknown) {
    if (e !== 'cancel') {
      ElMessage.error(getApiErrorMessage(e, '删除失败'))
    }
  }
}

// 远程搜索本租户用户（添加成员候选）
async function searchUsers(q: string) {
  if (!q.trim()) {
    userOptions.value = []
    return
  }
  userSearching.value = true
  try {
    const res = await listUsers({ search: q.trim(), page_size: 20, ...tenantParam.value })
    userOptions.value = (res.data?.items || []).map(u => ({ id: u.id, username: u.username, display_name: u.display_name }))
  } catch {
    userOptions.value = []
  } finally {
    userSearching.value = false
  }
}

async function handleAddMember() {
  if (!currentDept.value || !memberUserId.value) {
    ElMessage.warning('请选择用户')
    return
  }
  savingMember.value = true
  try {
    await addDepartmentMember(currentDept.value.id, memberUserId.value)
    ElMessage.success('已添加')
    showMemberDialog.value = false
    memberUserId.value = ''
    userOptions.value = []
    await Promise.all([loadMembers(currentDept.value.id), loadTree(true)])
    // 同步右侧选中节点的成员数
    if (currentDept.value) {
      const refreshed = findNode(treeData.value, currentDept.value.id)
      if (refreshed) currentDept.value = refreshed
    }
  } catch (e: unknown) {
    ElMessage.error(getApiErrorMessage(e, '添加失败'))
  } finally {
    savingMember.value = false
  }
}

async function handleRemoveMember(row: DepartmentMember) {
  try {
    await ElMessageBox.confirm(`确定将「${row.display_name || row.username}」移出本部门？`, '移除确认', {
      confirmButtonText: '移除',
      cancelButtonText: '取消',
      type: 'warning',
    })
    if (!currentDept.value) return
    await removeDepartmentMember(currentDept.value.id, row.user_id)
    ElMessage.success('已移除')
    await Promise.all([loadMembers(currentDept.value.id), loadTree(true)])
    const refreshed = findNode(treeData.value, currentDept.value.id)
    if (refreshed) currentDept.value = refreshed
  } catch (e: unknown) {
    if (e !== 'cancel') {
      ElMessage.error(getApiErrorMessage(e, '移除失败'))
    }
  }
}

// 超管：加载租户列表并默认选中自己的租户（未命中则取第一个，避免无租户选中时树混入全部租户）
async function loadTenants() {
  if (!userStore.isSuperAdmin) return
  try {
    const res = await listTenants()
    tenants.value = res.data || []
    const mine = tenants.value.find(t => t.id === userStore.user?.tenant_id)
    selectedTenantId.value = (mine || tenants.value[0] || { id: '' }).id
  } catch {
    /* ignore */
  }
}

onMounted(async () => {
  await loadTenants()
  await loadTree()
})
</script>

<style scoped>
.dm-layout {
  display: flex;
  align-items: stretch;
  min-height: 420px;
}

.dm-left {
  width: 560px;
  flex-shrink: 0;
  margin-right: var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: var(--space-3);
  overflow: auto;
}

.dm-right {
  flex: 1;
  min-width: 0;
}

.dm-tree-filter {
  margin-bottom: var(--space-3);
}

.dm-tree-wrap {
  min-height: 200px;
}

/* 列表式表头：列宽与节点行严格对齐（组合选择器同时约束两类元素） */
.dm-tree-head,
.dm-tree-row {
  display: flex;
  align-items: center;
}

.dm-tree-head {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--color-text-secondary);
  /* 与树节点行对齐：预留 el-tree 展开箭头区域（icon 18px + 间距 6px） */
  margin-left: 24px;
  padding: 6px 8px;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: var(--space-2);
}

/* 列宽定义：名称自适应 | 外部标识 | 排序 | 操作（表头与数据行共用） */
.dm-th-name,
.dm-td-name {
  flex: 1;
  min-width: 0;
}

.dm-th-sso,
.dm-td-sso {
  width: 110px;
  flex-shrink: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dm-th-sort,
.dm-td-sort {
  width: 40px;
  flex-shrink: 0;
  text-align: center;
}

.dm-th-act,
.dm-td-act {
  width: 168px;
  flex-shrink: 0;
  text-align: right;
  white-space: nowrap;
}

.dm-tree-row {
  flex: 1;
  min-width: 0;
  padding-right: 4px;
}

.dm-td-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dm-td-sso {
  margin-left: 8px;
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

.dm-td-sort {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
}

.dm-tree-count {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  margin-left: 6px;
}

.dm-empty {
  padding: var(--space-6) var(--space-3);
  text-align: center;
  color: var(--color-text-placeholder);
  font-size: var(--font-size-sm);
}

.dm-detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-3);
}

.dm-detail-title {
  font-size: 16px;
  font-weight: 600;
}

/* 详情头部元信息行：外部标识 / 排序，标签-值成对展示，自解释 */
.dm-detail-meta-row {
  display: flex;
  flex-wrap: wrap;
  margin-top: 6px;
}

.dm-meta-item {
  display: inline-flex;
  align-items: center;
  margin-right: var(--space-4);
}

.dm-meta-label {
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  margin-right: 6px;
}

.dm-meta-value {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.dm-empty-panel {
  height: 100%;
  min-height: 360px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.dm-empty-card {
  background: var(--color-surface);
  border: 2px dashed var(--color-border);
  border-radius: var(--radius-lg);
  max-width: 320px;
  padding: var(--space-6) var(--space-5);
  text-align: center;
}

.dm-empty-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: var(--space-2);
}

.dm-empty-desc {
  font-size: 14px;
  color: var(--color-text-secondary);
}

.form-tip {
  margin-top: 4px;
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
  line-height: 1.5;
}

.form-tip-inline {
  margin-left: 12px;
  font-size: var(--font-size-xs);
  color: var(--color-text-placeholder);
}
</style>
