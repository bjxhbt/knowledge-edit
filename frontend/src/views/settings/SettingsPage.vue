<template>
  <div class="settings-page app-page app-page__stack">
    <!-- 系统概览 -->
    <BaseSection title="系统概览">
      <div class="overview-grid">
        <BaseStatCard :value="overviewStats.docCount" label="文档总数" tone="primary">
          <template #icon>
            <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6zm-1 2l5 5h-5V4zM6 20V4h5v7h7v9H6z" />
            </svg>
          </template>
        </BaseStatCard>
        <BaseStatCard :value="overviewStats.userCount" label="注册用户" tone="success">
          <template #icon>
            <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor">
              <path d="M16 11c1.66 0 2.99-1.34 2.99-3S17.66 5 16 5c-1.66 0-3 1.34-3 3s1.34 3 3 3zm-8 0c1.66 0 2.99-1.34 2.99-3S9.66 5 8 5C6.34 5 5 6.34 5 8s1.34 3 3 3zm0 2c-2.33 0-7 1.17-7 3.5V19h14v-2.5c0-2.33-4.67-3.5-7-3.5zm8 0c-.29 0-.62.02-.97.05 1.16.84 1.97 1.97 1.97 3.45V19h6v-2.5c0-2.33-4.67-3.5-7-3.5z" />
            </svg>
          </template>
        </BaseStatCard>
        <BaseStatCard :value="overviewStats.opCount" label="操作记录" tone="warning">
          <template #icon>
            <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor">
              <path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-5 14H7v-2h7v2zm3-4H7v-2h10v2zm0-4H7V7h10v2z" />
            </svg>
          </template>
        </BaseStatCard>
        <BaseStatCard :value="aiStatusText" label="AI 服务" :tone="overviewStats.aiConnected ? 'success' : 'danger'">
          <template #icon>
            <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor">
              <path d="M21 10.12h-6.78l2.74-2.82c-2.73-2.7-7.15-2.8-9.88-.1-2.73 2.71-2.73 7.08 0 9.79s7.15 2.71 9.88 0C18.32 15.65 19 14.08 19 12.1h2c0 1.98-.88 4.55-2.64 6.29-3.51 3.48-9.21 3.48-12.72 0-3.5-3.47-3.53-9.11-.02-12.58s9.14-3.49 12.65 0L21 3v7.12z" />
            </svg>
          </template>
        </BaseStatCard>
      </div>
    </BaseSection>

    <!-- 用户管理 / 角色管理 -->
    <el-tabs v-model="activeTab" class="settings-tabs">
      <el-tab-pane v-if="canManageUsers" label="用户管理" name="users">
        <UserManagement />
      </el-tab-pane>
      <el-tab-pane v-if="canManageDepts" label="部门管理" name="departments">
        <DepartmentManagement />
      </el-tab-pane>
      <el-tab-pane v-if="canManageRoles" label="角色管理" name="roles">
        <RoleManagement />
      </el-tab-pane>
      <el-tab-pane v-if="canManageTenants" label="租户管理" name="tenants">
        <TenantManagement />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { listModels } from '../../api/modules/config'
import { listUsers } from '../../api/modules/auth'
import UserManagement from './UserManagement.vue'
import RoleManagement from './RoleManagement.vue'
import TenantManagement from './TenantManagement.vue'
import DepartmentManagement from './DepartmentManagement.vue'
import { listDocuments } from '../../api/modules/document'
import request from '../../api/request'
import BaseSection from '../../components/base/BaseSection.vue'
import BaseStatCard from '../../components/base/BaseStatCard.vue'
import { useUserStore } from '../../stores/user'

const userStore = useUserStore()
const canManageUsers = computed(() => userStore.hasAnyPermission(['user:manage', 'system:manage']))
const canManageRoles = computed(() => userStore.hasAnyPermission(['role:manage', 'system:manage']))
// 租户管理后端硬性要求平台超管（is_super_admin 按 role.code 判定，持有 tenant:manage
// 权限点的自定义角色也会被 403 拒绝），前端按同一口径只对超管显示，避免进页签即报错
const canManageTenants = computed(() => userStore.isSuperAdmin)
const canManageDepts = computed(() => userStore.hasAnyPermission(['dept:manage', 'system:manage']))
const activeTab = ref<'users' | 'roles' | 'tenants' | 'departments'>(canManageUsers.value ? 'users' : canManageRoles.value ? 'roles' : canManageTenants.value ? 'tenants' : 'departments')

// Overview stats
const overviewStats = ref({
  docCount: 0,
  userCount: 0,
  opCount: 0,
  aiConnected: false,
})

const aiStatusText = computed(() => (overviewStats.value.aiConnected ? '已连接' : '未连接'))

async function loadOverview() {
  try {
    const docsRes = await listDocuments()
    overviewStats.value.docCount = docsRes.data?.length || 0
  } catch {
    /* ignore */
  }
  try {
    const res = await listUsers({ page_size: 1 })
    overviewStats.value.userCount = res.data?.total || 0
  } catch {
    /* ignore */
  }
  try {
    const res = await request.get('/operations/?limit=1')
    overviewStats.value.opCount = res.data?.total || res.data?.data?.length || 0
  } catch {
    /* ignore */
  }
  try {
    await listModels()
    overviewStats.value.aiConnected = true
  } catch {
    overviewStats.value.aiConnected = false
  }
}

onMounted(() => {
  loadOverview()
})
</script>

<style scoped>
.overview-grid {
  display: flex;
  flex-wrap: wrap;
}

.overview-grid > * {
  margin-right: var(--space-4);
  margin-bottom: var(--space-4);
  flex: 1 1 180px;
  min-width: 0;
}
</style>
