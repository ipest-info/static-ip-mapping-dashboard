<script setup lang="ts">
import { onMounted } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import { ArrowDown } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const route = useRoute()

onMounted(async () => {
  if (authStore.isLoggedIn() && !authStore.username) {
    try {
      await authStore.fetchUser()
    } catch {
      authStore.logout()
    }
  }
})

function handleLogout() {
  authStore.logout()
  window.location.href = '/login'
}

const menuItems = [
  { path: '/', label: '首页' },
  { path: '/proxies', label: '代理池' },
  { path: '/mappings', label: 'PC-代理映射' },
]
</script>

<template>
  <div v-if="authStore.isLoggedIn()" class="layout">
    <el-container>
      <el-aside width="200px" class="aside">
        <div class="logo">ipest.info</div>
        <el-menu
          :default-active="route.path"
          router
          background-color="#001529"
          text-color="rgba(255,255,255,0.65)"
          active-text-color="#fff"
        >
          <el-menu-item v-for="m in menuItems" :key="m.path" :index="m.path">
            {{ m.label }}
          </el-menu-item>
        </el-menu>
      </el-aside>
      <el-container class="main-wrap">
        <el-header class="header">
          <span class="header-title">静态代理 IP 池管理</span>
          <div class="user">
            <el-dropdown @command="handleLogout">
              <span class="el-dropdown-link">
                {{ authStore.username || 'admin' }}
                <el-icon class="el-icon--right"><ArrowDown /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="logout">退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </el-header>
        <el-main class="main">
          <RouterView />
        </el-main>
      </el-container>
    </el-container>
  </div>
  <RouterView v-else />
</template>

<style scoped>
.layout {
  height: 100vh;
  display: flex;
  background: #f0f2f5;
}
.layout :deep(.el-container) {
  height: 100%;
}
.aside {
  background: #001529;
  height: 100%;
}
.logo {
  height: 60px;
  line-height: 60px;
  text-align: center;
  color: #fff;
  font-size: 18px;
  font-weight: 600;
}
.el-menu {
  border-right: none;
}
.main-wrap {
  flex: 1;
  flex-direction: column;
  overflow: hidden;
  min-width: 0;
}
.header {
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 24px;
  flex-shrink: 0;
}
.header-title {
  font-size: 16px;
  color: #333;
}
.user .el-dropdown-link {
  cursor: pointer;
  display: flex;
  align-items: center;
  color: #333;
}
.main {
  flex: 1;
  padding: 0;
  overflow-y: auto;
}
</style>
