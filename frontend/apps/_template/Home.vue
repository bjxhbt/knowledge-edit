<script setup lang="ts">
// 模板壳演示页：证明「共享装配 + 自有壳面」——品牌/主题/登录态来自 appShell
// 流水线（含定制层 customizations 声明），页面与路由完全本壳自有。
import { getInitialBrand } from '../../src/config/branding'
import { useUserStore } from '../../src/stores/user'

const brand = getInitialBrand()
const userStore = useUserStore()
</script>

<template>
  <main class="shell-home">
    <h1>{{ brand.productName }} · 薄壳模板</h1>
    <p>共享品牌 / 主题 / 登录态装配（src/appShell.ts），路由与页面为本壳自有。</p>
    <p class="shell-home__user">
      {{
        userStore.isLoggedIn
          ? `已登录：${userStore.user?.display_name || userStore.user?.username || ''}`
          : '未登录（演示页免登录）'
      }}
    </p>
  </main>
</template>

<style scoped>
.shell-home {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 24px;
}
.shell-home__user {
  color: var(--el-text-color-secondary);
}
</style>
