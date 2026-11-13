<!--
  CollaboratorSelector.vue — 协作人选择器对话框

  用于文档所有者选择多人进行协作编辑。按登录类型自动切换数据源（隔离）：
  - SSO 用户：左部门树（本单位 deptParentNo 子树）+ 右部门成员多选，来自主平台
  - 本地用户：按用户名/显示名搜索本系统用户（且排除 SSO 占位账号）

  选中主平台用户由后端按 userNo 自动建档（复用 SSO 连接逻辑），协作关系仍挂在本地
  user_id 上，已有协作人列表/移除/只读展示逻辑两种模式共用、保持一致。

  Props:
    modelValue  - 是否显示对话框
    docId       - 文档 ID（加载已有协作人列表用）
    readonly    - 只读模式（协作者查看，不可编辑）
    ownerName   - 所属人名称（只读模式下显示）
    pickMode    - 单选批阅人模式（送审用）：同样的选人交互，但单选、不写协作关系，
                  不展示已有协作人列表，确认后仅 emit pick 交给父组件

  Emits:
    update:modelValue - 关闭对话框
    done              - 完成添加后通知父组件刷新
    pick              - pickMode 下确认选人（PickedReviewer）
-->

<template>
  <el-dialog v-model="visible" :title="dialogTitle" :width="dialogWidth" :close-on-click-modal="false" append-to-body @closed="handleClosed">
    <!-- 所属人信息（只读模式） -->
    <div v-if="readonly && ownerName" class="owner-section">
      <div class="section-title">所属人</div>
      <div class="user-row owner-row">
        <div class="user-info">
          <el-avatar :size="32" :style="{ backgroundColor: 'var(--color-primary)' }">
            {{ ownerName.charAt(0) }}
          </el-avatar>
          <div class="user-text">
            <span class="user-name">{{ ownerName }}</span>
            <span class="user-sub">文档所属人</span>
          </div>
        </div>
        <el-tag size="small" type="primary" effect="plain">所属人</el-tag>
      </div>
    </div>

    <!-- 本地模式：搜索框 -->
    <el-input v-if="!readonly && !isSso" v-model="searchQuery" placeholder="搜索用户名或显示名..." :prefix-icon="Search" clearable @input="handleSearch" />

    <!-- SSO 模式：部门树 + 成员两栏 -->
    <div v-if="!readonly && isSso" class="picker-wrapper">
      <div class="picker-left">
        <div class="section-title">部门</div>
        <div v-if="orgTreeLoading" class="empty-hint">加载中…</div>
        <el-tree v-else :data="orgTreeData" :props="treeProps" node-key="orgNo" :default-expanded-keys="defaultExpandedKeys" :expand-on-click-node="false" highlight-current @node-click="onDeptClick" />
      </div>
      <div class="picker-right">
        <div class="section-title">{{ currentDeptName ? currentDeptName + ' 的成员' : '请选择左侧部门' }}</div>
        <div v-if="orgUsersLoading" class="empty-hint">加载中…</div>
        <template v-else>
          <div v-if="orgUsers.length === 0" class="empty-hint">{{ currentDeptName ? '该部门暂无可选成员' : '' }}</div>
          <div v-for="u in orgUsers" :key="u.userNo" class="user-row" :class="{ selected: isPlatformSelected(u.userNo) }" @click="togglePlatformSelect(u)">
            <div class="user-info">
              <el-avatar :size="32" :style="{ backgroundColor: isPlatformSelected(u.userNo) ? 'var(--color-primary)' : 'var(--color-text-placeholder)' }">
                {{ (u.nickname || u.username || '?').charAt(0) }}
              </el-avatar>
              <div class="user-text">
                <span class="user-name">{{ u.nickname || u.username || u.userNo }}</span>
                <span class="user-sub">{{ u.username ? '@' + u.username : u.userNo }}</span>
              </div>
            </div>
            <el-icon v-if="isPlatformSelected(u.userNo)" color="var(--color-primary)" :size="20"><CircleCheckFilled /></el-icon>
          </div>
        </template>
      </div>
    </div>

    <!-- 已选用户标签（仅所属人可见） -->
    <div v-if="!readonly && selectedTagsList.length > 0" class="selected-tags">
      <el-tag v-for="item in selectedTagsList" :key="item.key" closable type="info" size="default" @close="removeSelected(item.key)">
        {{ item.label }}
      </el-tag>
    </div>
    <div v-if="!readonly && !pickMode && selectedTagsList.length > 0" class="permission-picker">
      <span class="permission-picker__label">新协作人权限</span>
      <el-select v-model="selectedPermission" size="small" style="width: 130px">
        <el-option label="可编辑" value="edit" />
        <el-option label="仅查看" value="view" />
      </el-select>
      <span class="permission-picker__hint">仅查看可同步内容和光标，不能修改正文或批注</span>
    </div>

    <!-- 已有协作人列表（选批阅人模式下不展示） -->
    <div v-if="!pickMode && existingCollaborators.length > 0" class="section">
      <div class="section-title">协作人 ({{ existingCollaborators.length }})</div>
      <div v-for="collab in existingCollaborators" :key="collab.user_id" class="user-row">
        <div class="user-info">
          <el-avatar :size="32" :style="{ backgroundColor: 'var(--color-primary)' }">
            {{ (collab.display_name || collab.username).charAt(0) }}
          </el-avatar>
          <div class="user-text">
            <span class="user-name">{{ collab.display_name || collab.username }}</span>
            <span class="user-sub">@{{ collab.username }}</span>
          </div>
        </div>
        <el-select v-if="!readonly" :model-value="collab.permission" size="small" class="permission-select" @change="handlePermissionChange(collab, $event as 'view' | 'edit')">
          <el-option label="可编辑" value="edit" />
          <el-option label="仅查看" value="view" />
        </el-select>
        <el-tag v-else size="small" :type="collab.permission === 'edit' ? 'success' : 'info'" effect="plain">
          {{ collab.permission === 'edit' ? '可编辑' : '仅查看' }}
        </el-tag>
        <el-button v-if="!readonly" size="small" type="danger" link @click="handleRemoveExisting(collab.user_id)"><span>移除</span></el-button>
      </div>
    </div>

    <!-- 本地模式：搜索结果 -->
    <div v-if="!readonly && !isSso" class="section">
      <div class="section-title">搜索结果</div>
      <div v-if="filteredSearchResults.length === 0 && searchLoaded" class="empty-hint">未找到匹配的用户</div>
      <div v-for="user in filteredSearchResults" :key="user.id" class="user-row" :class="{ selected: isSelected(user.id) }" @click="toggleSelect(user)">
        <div class="user-info">
          <el-avatar :size="32" :style="{ backgroundColor: isSelected(user.id) ? 'var(--color-primary)' : 'var(--color-text-placeholder)' }">
            {{ (user.display_name || user.username).charAt(0) }}
          </el-avatar>
          <div class="user-text">
            <span class="user-name">{{ user.display_name || user.username }}</span>
            <span class="user-sub">@{{ user.username }}</span>
          </div>
        </div>
        <el-icon v-if="isSelected(user.id)" color="var(--color-primary)" :size="20"><CircleCheckFilled /></el-icon>
      </div>
    </div>

    <!-- 无协作人空状态 -->
    <div v-if="existingCollaborators.length === 0 && readonly" class="empty-hint">暂无其他协作人</div>

    <template #footer>
      <el-button @click="visible = false">{{ readonly ? '关闭' : '取消' }}</el-button>
      <el-button v-if="!readonly" type="primary" :disabled="selectedTagsList.length === 0" :loading="submitting" @click="handleConfirm"
        ><span>{{ pickMode ? '确定' : '添加 ' + selectedTagsList.length + ' 人' }}</span></el-button
      >
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Search, CircleCheckFilled } from '@element-plus/icons-vue'
import { searchUsers, addCollaborators, getCollaborators, removeCollaborator, updateCollaboratorPermission, type UserSearchResult, type CollaboratorInfo } from '../../api/modules/document'
import { getOrgTree, getOrgUsers, addCollaboratorsFromPlatform, type OrgNode, type PlatformUser } from '../../api/modules/collab'
import type { PickedReviewer } from '@zhishu/editor/api/modules/review'
import { useUserStore } from '../../stores/user'

const props = defineProps<{
  modelValue: boolean
  docId: string
  readonly?: boolean
  ownerName?: string
  pickMode?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', val: boolean): void
  (e: 'done'): void
  (e: 'pick', payload: PickedReviewer): void
}>()

const userStore = useUserStore()
const visible = computed({
  get: () => props.modelValue,
  set: val => emit('update:modelValue', val),
})

// SSO 用户走主平台部门选人；本地用户走本地搜索
const isSso = computed(() => userStore.isSso)
const dialogWidth = computed(() => (isSso.value && !props.readonly ? '720px' : '520px'))
const dialogTitle = computed(() => {
  if (props.pickMode) return '选择批阅人'
  return props.readonly ? '协作人列表' : '选择协作人'
})

// ── 共用状态 ──
const existingCollaborators = ref<CollaboratorInfo[]>([])
const submitting = ref(false)

// ── 本地模式状态 ──
const searchQuery = ref('')
const searchResults = ref<UserSearchResult[]>([])
const searchLoaded = ref(false)
const selectedUsers = ref<UserSearchResult[]>([])
const selectedPermission = ref<'view' | 'edit'>('edit')
let searchTimer: ReturnType<typeof setTimeout> | null = null

// ── SSO 模式状态 ──
const orgTreeData = ref<OrgNode[]>([])
const defaultExpandedKeys = ref<string[]>([])
const orgTreeLoading = ref(false)
const currentDeptName = ref('')
const orgUsers = ref<PlatformUser[]>([])
const orgUsersLoading = ref(false)
const selectedPlatformUsers = ref<PlatformUser[]>([])
const treeProps = { label: 'orgName', children: 'org' }

// ── 统一的已选抽象（两种模式共用标签展示 / 提交按钮态）──
const selectedTagsList = computed(() => {
  if (isSso.value) {
    return selectedPlatformUsers.value.map(u => ({ key: u.userNo, label: u.nickname || u.username || u.userNo }))
  }
  return selectedUsers.value.map(u => ({ key: u.id, label: u.display_name || u.username }))
})

// ── 已有协作人 ──
async function reloadExisting() {
  if (!props.docId) return
  try {
    const res = await getCollaborators(props.docId)
    existingCollaborators.value = res.data
  } catch {
    existingCollaborators.value = []
  }
}

// ── 本地模式 ──
const filteredSearchResults = computed(() => {
  // 选批阅人模式不展示协作人列表，搜索结果不排除协作人（协作人也可被选为批阅人）
  if (props.pickMode) return searchResults.value
  const existingIds = new Set(existingCollaborators.value.map(c => c.user_id))
  return searchResults.value.filter(u => !existingIds.has(u.id))
})

function handleSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(async () => {
    try {
      const res = await searchUsers(searchQuery.value)
      searchResults.value = res.data
      searchLoaded.value = true
    } catch {
      searchResults.value = []
    }
  }, 300)
}

function isSelected(userId: string): boolean {
  return selectedUsers.value.some(u => u.id === userId)
}

function toggleSelect(user: UserSearchResult) {
  // pick 模式单选：选即替换，再点取消；与平台选人互斥
  if (props.pickMode) {
    selectedUsers.value = isSelected(user.id) ? [] : [user]
    selectedPlatformUsers.value = []
    return
  }
  const idx = selectedUsers.value.findIndex(u => u.id === user.id)
  if (idx >= 0) {
    selectedUsers.value.splice(idx, 1)
  } else {
    selectedUsers.value.push(user)
  }
}

// pick 模式下不展示协作人列表，批阅人统一从部门树/搜索选取

// ── SSO 模式：部门树 + 成员 ──
function normalizeNode(n: OrgNode): OrgNode {
  // el-tree 子节点 null 需归一为 []，避免渲染告警
  return { ...n, org: n.org ? n.org.map(normalizeNode) : [] }
}

async function loadOrgTree() {
  orgTreeLoading.value = true
  try {
    const res = await getOrgTree()
    const root = res.data
    const tree = root ? [normalizeNode(root)] : []
    orgTreeData.value = tree
    defaultExpandedKeys.value = tree.map(n => n.orgNo)
  } catch {
    orgTreeData.value = []
    ElMessage.error('部门树加载失败')
  } finally {
    orgTreeLoading.value = false
  }
}

function onDeptClick(node: OrgNode) {
  currentDeptName.value = node.orgName
  loadOrgUsers(node.orgNo)
}

async function loadOrgUsers(orgNo: string) {
  orgUsersLoading.value = true
  try {
    const res = await getOrgUsers(orgNo)
    orgUsers.value = res.data || []
  } catch {
    orgUsers.value = []
  } finally {
    orgUsersLoading.value = false
  }
}

function isPlatformSelected(userNo: string): boolean {
  return selectedPlatformUsers.value.some(u => u.userNo === userNo)
}

function togglePlatformSelect(u: PlatformUser) {
  if (props.pickMode) {
    selectedPlatformUsers.value = isPlatformSelected(u.userNo) ? [] : [u]
    selectedUsers.value = []
    return
  }
  const idx = selectedPlatformUsers.value.findIndex(x => x.userNo === u.userNo)
  if (idx >= 0) {
    selectedPlatformUsers.value.splice(idx, 1)
  } else {
    selectedPlatformUsers.value.push(u)
  }
}

// ── 已选标签移除（两种模式）──
function removeSelected(key: string) {
  if (isSso.value) {
    selectedPlatformUsers.value = selectedPlatformUsers.value.filter(u => u.userNo !== key)
  } else {
    selectedUsers.value = selectedUsers.value.filter(u => u.id !== key)
  }
}

// ── 移除已有协作人 ──
async function handleRemoveExisting(userId: string) {
  if (!props.docId) return
  try {
    await removeCollaborator(props.docId, userId)
    existingCollaborators.value = existingCollaborators.value.filter(c => c.user_id !== userId)
    ElMessage.success('已移除协作人')
  } catch {
    ElMessage.error('移除失败')
  }
}

async function handlePermissionChange(collab: CollaboratorInfo, permission: 'view' | 'edit') {
  if (permission === collab.permission) return
  const previous = collab.permission
  collab.permission = permission
  try {
    await updateCollaboratorPermission(props.docId, collab.user_id, permission)
    ElMessage.success('协作权限已更新')
  } catch {
    collab.permission = previous
    ElMessage.error('权限更新失败')
  }
}

// ── 确认（pick 模式仅回传选人；协作模式按数据源分发添加）──
async function handleConfirm() {
  if (!props.docId) return
  if (props.pickMode) {
    if (selectedPlatformUsers.value.length > 0) {
      const u = selectedPlatformUsers.value[0]
      emit('pick', { kind: 'platform', userNo: u.userNo, username: u.username, nickname: u.nickname, name: u.nickname || u.username || u.userNo })
    } else if (selectedUsers.value.length > 0) {
      const u = selectedUsers.value[0]
      emit('pick', { kind: 'local', id: u.id, name: u.display_name || u.username })
    }
    visible.value = false
    return
  }
  if (isSso.value) {
    await handleConfirmPlatform()
  } else {
    await handleConfirmLocal()
  }
}

async function handleConfirmLocal() {
  if (selectedUsers.value.length === 0) return
  submitting.value = true
  try {
    const userIds = selectedUsers.value.map(u => u.id)
    const res = await addCollaborators(props.docId, userIds, selectedPermission.value)
    ElMessage.success('已添加 ' + res.data.added + ' 位协作人')
    selectedUsers.value = []
    await reloadExisting()
    emit('done')
  } catch {
    ElMessage.error('添加失败')
  } finally {
    submitting.value = false
  }
}

async function handleConfirmPlatform() {
  if (selectedPlatformUsers.value.length === 0) return
  submitting.value = true
  try {
    const payload = selectedPlatformUsers.value.map(u => ({ userNo: u.userNo, username: u.username, nickname: u.nickname }))
    const res = await addCollaboratorsFromPlatform(props.docId, payload, selectedPermission.value)
    ElMessage.success('已添加 ' + res.data.added + ' 位协作人')
    selectedPlatformUsers.value = []
    await reloadExisting()
    emit('done')
  } catch {
    ElMessage.error('添加失败')
  } finally {
    submitting.value = false
  }
}

// ── 打开时初始化 ──
watch(
  () => props.modelValue,
  async val => {
    if (val && props.docId) {
      selectedUsers.value = []
      selectedPlatformUsers.value = []
      selectedPermission.value = 'edit'
      searchQuery.value = ''
      currentDeptName.value = ''
      orgUsers.value = []
      // 选批阅人模式不展示协作人列表，无需加载
      if (!props.pickMode) await reloadExisting()
      if (!props.readonly) {
        if (isSso.value) {
          loadOrgTree()
        } else {
          handleSearch()
        }
      }
    }
  },
  { immediate: true },
)

function handleClosed() {
  emit('done')
}
</script>

<style scoped>
.owner-section {
  margin-bottom: 16px;
}

.owner-row {
  background: var(--color-primary-light);
  border-radius: var(--radius-md);
}

.permission-picker {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 10px 0 4px;
  font-size: 13px;
}

@supports not (gap: 1px) {
  .permission-picker > * + * {
    margin-left: 8px;
  }
}

.permission-picker__label {
  color: var(--color-text);
  white-space: nowrap;
}

.permission-picker__hint {
  color: var(--color-text-secondary);
  font-size: 12px;
}

.permission-select {
  width: 92px;
  margin-left: auto;
  margin-right: 8px;
}

.picker-wrapper {
  display: flex;
  height: 360px;
  margin-top: 4px;
  border: 1px solid var(--color-border, #e4e7ed);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.picker-left {
  width: 220px;
  border-right: 1px solid var(--color-border, #e4e7ed);
  overflow: auto;
  padding: 10px;
}

.picker-right {
  flex: 1;
  overflow: auto;
  padding: 10px 14px;
}

.selected-tags {
  display: flex;
  flex-wrap: wrap;
  margin-top: 12px;
}

.selected-tags > * + * {
  margin-left: 6px;
}

.selected-tags .el-tag {
  margin-top: 4px;
}

.section {
  margin-top: 20px;
}

.section-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 8px;
}

.empty-hint {
  padding: 20px;
  text-align: center;
  color: var(--color-text-placeholder);
  font-size: 14px;
}

.user-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s;
}

.user-row:hover {
  background: var(--color-bg);
}

.user-row.selected {
  background: var(--color-primary-light);
}

.user-row > * + * {
  margin-left: 8px;
}

.user-info {
  display: flex;
  align-items: center;
  flex: 1;
  min-width: 0;
}

.user-info > * + * {
  margin-left: 10px;
}

.user-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.user-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--color-text-primary);
}

.user-sub {
  font-size: 12px;
  color: var(--color-text-placeholder);
}
</style>
