<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import {
  getMappingList,
  addPc,
  batchAddPc,
  removePc,
  batchRemovePc,
  setOverride,
  applyIptablesOverrides,
  type MappingItem,
} from '@/api/mappings'
import { ElMessage, ElMessageBox } from 'element-plus'

const mappings = ref<MappingItem[]>([])
const proxies = ref<{ id: number; name: string; addr: string }[]>([])
const loading = ref(false)
const addDialogVisible = ref(false)
const batchDialogVisible = ref(false)
const newIp = ref('')
const newRemark = ref('')
const batchText = ref('')
const addLoading = ref(false)
const applyLoading = ref(false)
const searchQuery = ref('')
const selectedRows = ref<MappingItem[]>([])
const batchDeleteLoading = ref(false)

const filteredMappings = computed(() => {
  if (!searchQuery.value.trim()) return mappings.value
  const q = searchQuery.value.trim().toLowerCase()
  return mappings.value.filter(
    (m) =>
      m.pc_ip.toLowerCase().includes(q) ||
      (m.remark || '').toLowerCase().includes(q),
  )
})

function onSelectionChange(rows: MappingItem[]) {
  selectedRows.value = rows
}

async function handleBatchDelete() {
  const rows = selectedRows.value
  if (!rows.length) {
    ElMessage.warning('请先勾选要删除的 PC')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定批量删除选中的 ${rows.length} 个 PC？关联的映射覆盖也会被删除。`,
      '批量删除确认',
      { type: 'warning' },
    )
  } catch {
    return
  }
  batchDeleteLoading.value = true
  try {
    const { data } = await batchRemovePc(rows.map((r) => r.pc_ip_id))
    ElMessage.success(data.message || `已删除 ${data.deleted} 个`)
    await load()
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '批量删除失败')
  } finally {
    batchDeleteLoading.value = false
  }
}

async function load() {
  loading.value = true
  try {
    const { data } = await getMappingList()
    mappings.value = data.mappings
    proxies.value = data.proxies
  } catch {
    ElMessage.error('加载失败')
  } finally {
    loading.value = false
  }
}

async function handleAdd() {
  if (!newIp.value.trim()) {
    ElMessage.warning('请输入 IP 或网段')
    return
  }
  addLoading.value = true
  try {
    await addPc(newIp.value.trim(), newRemark.value.trim())
    ElMessage.success('添加成功')
    addDialogVisible.value = false
    newIp.value = ''
    newRemark.value = ''
    await load()
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } } }
    ElMessage.error(err.response?.data?.detail || '添加失败')
  } finally {
    addLoading.value = false
  }
}

async function handleBatchAdd() {
  const lines = batchText.value
    .split(/[\n,;\s]+/)
    .map((s) => s.trim())
    .filter(Boolean)
  if (!lines.length) {
    ElMessage.warning('请输入至少一个 IP 或网段')
    return
  }
  addLoading.value = true
  try {
    const { data } = await batchAddPc(lines.map((ip) => ({ ip_or_range: ip })))
    ElMessage.success(data.message || `成功添加 ${data.count} 个`)
    batchDialogVisible.value = false
    batchText.value = ''
    await load()
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } } }
    ElMessage.error(err.response?.data?.detail || '批量添加失败')
  } finally {
    addLoading.value = false
  }
}

async function handleRemove(m: MappingItem) {
  try {
    await ElMessageBox.confirm(`确认删除 ${m.pc_ip}？`, '提示', {
      type: 'warning',
    })
    await removePc(m.pc_ip_id)
    ElMessage.success('已删除')
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error('删除失败')
  }
}

async function handleOverride(m: MappingItem, proxyId: number | null) {
  try {
    const { data } = await setOverride(m.pc_ip_id, proxyId)
    ElMessage.success(proxyId ? '已指定代理' : '已清除指定')
    if (data.iptables?.ok === false) {
      ElMessage.warning(data.iptables.error || '映射已保存，但自动应用 iptables 失败')
    } else if (data.iptables?.executed) {
      ElMessage.success('iptables 覆盖已自动应用')
    }
    await load()
  } catch {
    ElMessage.error('操作失败')
  }
}

async function handleApplyIptablesOverrides() {
  applyLoading.value = true
  try {
    const { data } = await applyIptablesOverrides()
    ElMessage.success(data.message || '已生成并保存脚本')
    if (data.executed) {
      ElMessage.success('iptables 规则已应用')
    }
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } } }
    ElMessage.error(err.response?.data?.detail || '应用失败')
  } finally {
    applyLoading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="mapping-page">
    <el-card shadow="never">
      <template #header>
        <div class="card-header">
          <span class="title">PC IP ↔ 代理映射</span>
          <div class="actions">
            <el-input
              v-model="searchQuery"
              placeholder="搜索 IP / 备注"
              clearable
              style="width: 200px"
            />
            <el-button :loading="applyLoading" @click="handleApplyIptablesOverrides">
              应用 iptables 覆盖
            </el-button>
            <el-button type="primary" @click="addDialogVisible = true">
              添加 PC
            </el-button>
            <el-button @click="batchDialogVisible = true">批量添加</el-button>
          </div>
        </div>
      </template>
      <el-alert type="info" :closable="false" show-icon style="margin-bottom: 16px">
        Hash 策略按源 IP 自动分配代理。可手动指定某 PC 固定使用某代理；指定后点击「应用 iptables 覆盖」生成并可选执行脚本，宿主机流量才会按覆盖生效。
      </el-alert>
      <div v-if="selectedRows.length > 0" class="batch-bar">
        <span>已选 {{ selectedRows.length }} 项</span>
        <el-button size="small" type="danger" :loading="batchDeleteLoading" @click="handleBatchDelete">批量删除</el-button>
      </div>
      <el-table :data="filteredMappings" v-loading="loading" stripe @selection-change="onSelectionChange">
        <el-table-column type="selection" width="48" />
        <el-table-column prop="pc_ip" label="PC IP / 网段" min-width="140">
          <template #default="{ row }">
            <span>{{ row.pc_ip }}</span>
            <el-tag v-if="row.is_override" size="small" type="warning" style="margin-left: 8px">手动指定</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" width="120" />
        <el-table-column label="绑定代理" min-width="200">
          <template #default="{ row }">
            <el-select
              :model-value="row.proxy_id"
              placeholder="自动分配"
              clearable
              style="width: 100%"
              @update:model-value="(v: number | null) => handleOverride(row, v)"
            >
              <el-option label="自动 (Hash)" :value="null" />
              <el-option
                v-for="p in proxies"
                :key="p.id"
                :label="`${p.name} - ${p.addr}`"
                :value="p.id"
              />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="当前代理" width="180">
          <template #default="{ row }">
            <span v-if="row.proxy">{{ row.proxy.name }} ({{ row.proxy.addr }})</span>
            <el-text v-else type="info">-</el-text>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button type="danger" link size="small" @click="handleRemove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="filteredMappings.length === 0 && !loading" description="暂无 PC 列表，请添加" />
    </el-card>

    <el-dialog v-model="addDialogVisible" title="添加 PC" width="400px" destroy-on-close>
      <el-form label-width="80px">
        <el-form-item label="IP/网段">
          <el-input v-model="newIp" placeholder="192.168.1.100 或 192.168.1.0/24" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="newRemark" placeholder="选填" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="addLoading" @click="handleAdd">确定</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="batchDialogVisible" title="批量添加" width="500px" destroy-on-close>
      <el-input
        v-model="batchText"
        type="textarea"
        :rows="6"
        placeholder="每行一个 IP 或网段，支持逗号、分号分隔"
      />
      <template #footer>
        <el-button @click="batchDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="addLoading" @click="handleBatchAdd">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.mapping-page {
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
.batch-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  padding: 8px 12px;
  background: var(--el-fill-color-light);
  border-radius: 4px;
}
</style>
