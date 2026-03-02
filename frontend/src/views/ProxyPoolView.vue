<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { listProxies, importProxies, syncProxies } from '@/api/proxies'
import { ElMessage } from 'element-plus'

interface ProxyNode {
  id?: number
  name: string
  addr: string
  connector?: { type: string; auth?: { username?: string } }
}

const nodes = ref<ProxyNode[]>([])
const loading = ref(false)
const importLoading = ref(false)
const syncLoading = ref(false)

async function loadProxies() {
  loading.value = true
  try {
    const { data } = await listProxies()
    nodes.value = (data.nodes || []) as ProxyNode[]
  } catch {
    ElMessage.error('加载失败')
    nodes.value = []
  } finally {
    loading.value = false
  }
}

function handleImportClick() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.xlsx,.xls,.csv'
  input.onchange = async (e) => {
    const file = (e.target as HTMLInputElement).files?.[0]
    if (!file) return
    importLoading.value = true
    try {
      const { data } = await importProxies(file)
      ElMessage.success(data.message || `成功导入 ${data.count} 个代理`)
      await loadProxies()
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } }
      ElMessage.error(e.response?.data?.detail || '导入失败')
    } finally {
      importLoading.value = false
    }
  }
  input.click()
}

async function handleSyncClick() {
  syncLoading.value = true
  try {
    const { data } = await syncProxies()
    ElMessage.success(data.message || '同步成功')
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '同步失败')
  } finally {
    syncLoading.value = false
  }
}

onMounted(loadProxies)
</script>

<template>
  <div class="proxy-page">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <span class="title">代理 IP 池</span>
          <div class="actions">
            <el-button type="primary" :loading="syncLoading" @click="handleSyncClick">
              同步到 GOST
            </el-button>
            <el-button :loading="importLoading" @click="handleImportClick">
              导入 Excel/CSV
            </el-button>
          </div>
        </div>
      </template>
      <el-alert type="info" :closable="false" show-icon style="margin-bottom: 16px">
        支持 Excel 或 CSV，需包含「地址」「端口」列，可选「协议」「账号」「密码」。协议支持 http、https、socks5。
      </el-alert>
      <el-table :data="nodes" v-loading="loading" stripe>
        <el-table-column prop="name" label="名称" width="100" />
        <el-table-column prop="addr" label="地址" min-width="180" />
        <el-table-column label="协议" width="100">
          <template #default="{ row }">{{ row.connector?.type || 'tcp' }}</template>
        </el-table-column>
        <el-table-column label="认证" width="80">
          <template #default="{ row }">
            <el-tag v-if="row.connector?.auth?.username" type="success" size="small">是</el-tag>
            <el-tag v-else type="info" size="small">否</el-tag>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="nodes.length === 0 && !loading" description="暂无代理，请导入 Excel 或 CSV" />
    </el-card>
  </div>
</template>

<style scoped>
.proxy-page {
  padding: 24px;
}
.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.card-header .title {
  font-size: 16px;
  font-weight: 500;
}
.actions {
  display: flex;
  gap: 8px;
}
</style>
