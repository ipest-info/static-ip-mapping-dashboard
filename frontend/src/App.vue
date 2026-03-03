<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import { ArrowDown } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { changePassword } from '@/api/auth'

const authStore = useAuthStore()
const route = useRoute()

const showChangePassword = ref(false)
const changePasswordForm = reactive({
  old_password: '',
  new_password: '',
  confirm_password: '',
})
const changePasswordLoading = ref(false)

onMounted(async () => {
  if (authStore.isLoggedIn() && !authStore.username) {
    try {
      await authStore.fetchUser()
    } catch {
      authStore.logout()
    }
  }
})

function handleCommand(cmd: string) {
  if (cmd === 'logout') {
    authStore.logout()
    window.location.href = '/login'
  } else if (cmd === 'change-password') {
    showChangePassword.value = true
    changePasswordForm.old_password = ''
    changePasswordForm.new_password = ''
    changePasswordForm.confirm_password = ''
  }
}

function handleChangePassword() {
  if (changePasswordForm.new_password !== changePasswordForm.confirm_password) {
    ElMessage.error('两次输入的新密码不一致')
    return
  }
  if (changePasswordForm.new_password.length < 6) {
    ElMessage.error('新密码长度至少为 6 位')
    return
  }
  changePasswordLoading.value = true
  changePassword({
    old_password: changePasswordForm.old_password,
    new_password: changePasswordForm.new_password,
  })
    .then(() => {
      ElMessage.success('密码已修改，请重新登录')
      showChangePassword.value = false
      authStore.logout()
      window.location.href = '/login'
    })
    .catch((err: { response?: { data?: { detail?: string } } }) => {
      ElMessage.error(err?.response?.data?.detail || '修改失败')
    })
    .finally(() => {
      changePasswordLoading.value = false
    })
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
            <el-dropdown @command="handleCommand">
              <span class="el-dropdown-link">
                {{ authStore.username || 'admin' }}
                <el-icon class="el-icon--right"><ArrowDown /></el-icon>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="change-password">修改密码</el-dropdown-item>
                  <el-dropdown-item command="logout">退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-dialog
              v-model="showChangePassword"
              title="修改密码"
              width="400px"
              :close-on-click-modal="false"
            >
              <el-form :model="changePasswordForm" label-width="80px">
                <el-form-item label="原密码">
                  <el-input
                    v-model="changePasswordForm.old_password"
                    type="password"
                    placeholder="请输入原密码"
                    show-password
                    autocomplete="off"
                  />
                </el-form-item>
                <el-form-item label="新密码">
                  <el-input
                    v-model="changePasswordForm.new_password"
                    type="password"
                    placeholder="至少 6 位"
                    show-password
                    autocomplete="off"
                  />
                </el-form-item>
                <el-form-item label="确认新密码">
                  <el-input
                    v-model="changePasswordForm.confirm_password"
                    type="password"
                    placeholder="请再次输入新密码"
                    show-password
                    autocomplete="off"
                  />
                </el-form-item>
              </el-form>
              <template #footer>
                <el-button @click="showChangePassword = false">取消</el-button>
                <el-button type="primary" :loading="changePasswordLoading" @click="handleChangePassword">
                  确定
                </el-button>
              </template>
            </el-dialog>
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
