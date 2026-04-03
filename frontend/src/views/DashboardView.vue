<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { listProxies } from '@/api/proxies'
import { getPcList } from '@/api/mappings'
import { getMyIp } from '@/api/net'

const router = useRouter()
const proxyCount = ref(0)
const pcCount = ref(0)
const loading = ref(true)
const myIp = ref<string>('-')

onMounted(async () => {
  try {
    const [p1, p2] = await Promise.all([listProxies(), getPcList()])
    proxyCount.value = p1.data.count
    pcCount.value = p2.data.items.length
    try {
      const { data } = await getMyIp()
      myIp.value = data.ip || '-'
    } catch {
      myIp.value = '-'
    }
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="dashboard">
    <el-row :gutter="24">
      <el-col :span="8">
        <el-card shadow="hover" class="stat-card" @click="router.push('/proxies')">
          <div class="stat-value">{{ loading ? '-' : proxyCount }}</div>
          <div class="stat-label">代理节点</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover" class="stat-card" @click="router.push('/mappings')">
          <div class="stat-value">{{ loading ? '-' : pcCount }}</div>
          <div class="stat-label">PC 映射</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="never" class="stat-card">
          <div class="stat-value">{{ loading ? '-' : myIp }}</div>
          <div class="stat-label">本机内网 IP</div>
        </el-card>
      </el-col>
    </el-row>
    <el-card shadow="never" style="margin-top: 24px">
      <template #header>
        <span>快速操作</span>
      </template>
      <div class="quick-actions">
        <el-button type="primary" @click="router.push('/proxies')">管理代理池</el-button>
        <el-button @click="router.push('/mappings')">PC-代理映射</el-button>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.dashboard {
  padding: 24px;
}
.stat-card {
  cursor: pointer;
  text-align: center;
}
.stat-value {
  font-size: 32px;
  font-weight: 600;
  color: #409eff;
}
.stat-label {
  margin-top: 8px;
  color: #909399;
  font-size: 14px;
}
.quick-actions {
  display: flex;
  gap: 12px;
}
</style>
