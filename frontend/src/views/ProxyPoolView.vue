<script setup lang="ts">
import { ref, onMounted } from 'vue'
import {
  listProxies,
  importProxies,
  downloadImportTemplate,
  syncProxies,
  checkProxiesNow,
  createProxy,
  updateProxy,
  deleteProxy,
  batchUpdateStatus,
  batchDeleteProxies,
  type ProxyNode,
  type ProxyCreate,
} from '@/api/proxies'
import { ElMessage, ElMessageBox } from 'element-plus'

const nodes = ref<ProxyNode[]>([])
const loading = ref(false)
const importLoading = ref(false)
const syncLoading = ref(false)
const checkLoading = ref(false)

const dialogVisible = ref(false)
const dialogTitle = ref('新增代理')
const formLoading = ref(false)
const editId = ref<number | null>(null)
const form = ref<ProxyCreate & { id?: number }>({
  host: '',
  region: '',
  port: 1080,
  protocol: 'http',
  username: '',
  password: '',
  expires_at: null,
  status: 'active',
})

const selectedRows = ref<ProxyNode[]>([])
const batchLoading = ref(false)

const searchQuery = ref('')
const statusFilter = ref('')
const currentPage = ref(1)
const pageSize = ref(50)
const total = ref(0)

const protocolOptions = [
  { label: 'HTTP', value: 'http' },
  { label: 'HTTPS', value: 'https' },
  { label: 'SOCKS5', value: 'socks5' },
]
const statusOptions = [
  { label: '启用', value: 'active' },
  { label: '暂停', value: 'paused' },
]

function formatDate(s: string | null) {
  if (!s) return '—'
  try {
    const d = new Date(s)
    return d.toLocaleDateString('zh-CN') + ' ' + d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  } catch {
    return s
  }
}

async function loadProxies() {
  loading.value = true
  try {
    const { data } = await listProxies({
      search: searchQuery.value,
      status: statusFilter.value,
      page: currentPage.value,
      pageSize: pageSize.value,
    })
    nodes.value = (data.nodes || []) as ProxyNode[]
    total.value = data.total ?? data.count ?? 0
  } catch {
    ElMessage.error('加载失败')
    nodes.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editId.value = null
  dialogTitle.value = '新增代理'
  form.value = {
    host: '',
    region: '',
    port: 1080,
    protocol: 'http',
    username: '',
    password: '',
    expires_at: null,
    status: 'active',
  }
  dialogVisible.value = true
}

function openEdit(row: ProxyNode) {
  editId.value = row.id
  dialogTitle.value = '编辑代理'
  form.value = {
    host: row.host,
    region: row.region || '',
    port: row.port,
    protocol: row.protocol || 'http',
    username: row.username || '',
    password: row.password || '',
    expires_at: row.expires_at || null,
    status: (row.status === 'paused' ? 'paused' : 'active') as 'active' | 'paused',
  }
  dialogVisible.value = true
}

async function submitForm() {
  if (!form.value.host?.trim()) {
    ElMessage.warning('请填写地址')
    return
  }
  const port = Number(form.value.port)
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    ElMessage.warning('端口为 1–65535 的整数')
    return
  }
  formLoading.value = true
  try {
    if (editId.value != null) {
      await updateProxy(editId.value, {
        host: form.value.host.trim(),
        region: form.value.region ?? '',
        port,
        protocol: form.value.protocol,
        username: form.value.username ?? '',
        password: form.value.password ?? '',
        expires_at: form.value.expires_at || null,
        status: form.value.status ?? 'active',
      })
      ElMessage.success('更新成功')
      await syncProxies()
    } else {
      await createProxy({
        host: form.value.host.trim(),
        region: form.value.region ?? '',
        port,
        protocol: form.value.protocol,
        username: form.value.username ?? '',
        password: form.value.password ?? '',
        expires_at: form.value.expires_at || null,
        status: form.value.status ?? 'active',
      })
      ElMessage.success('添加成功')
      await syncProxies()
    }
    dialogVisible.value = false
    await loadProxies()
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '操作失败')
  } finally {
    formLoading.value = false
  }
}

async function handleDelete(row: ProxyNode) {
  try {
    await ElMessageBox.confirm(`确定删除代理「${row.addr}」？`, '删除确认', {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await deleteProxy(row.id)
    ElMessage.success('已删除')
    await loadProxies()
    await syncProxies()
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '删除失败')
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

async function handleDownloadTemplate() {
  try {
    const { data } = await downloadImportTemplate()
    const url = window.URL.createObjectURL(data)
    const a = document.createElement('a')
    a.href = url
    a.download = 'proxy-template.csv'
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.URL.revokeObjectURL(url)
    ElMessage.success('模板下载成功')
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '模板下载失败')
  }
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

async function handleCheckClick() {
  checkLoading.value = true
  try {
    const { data } = await checkProxiesNow()
    ElMessage.success(`已检测 ${data.checked} 个代理`)
    await loadProxies()
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '检测失败')
  } finally {
    checkLoading.value = false
  }
}

async function onSelectionChange(rows: ProxyNode[]) {
  selectedRows.value = rows
}

function handleSearch() {
  currentPage.value = 1
  loadProxies()
}

function handlePageChange(page: number) {
  currentPage.value = page
  loadProxies()
}

function handleSizeChange(size: number) {
  pageSize.value = size
  currentPage.value = 1
  loadProxies()
}

async function handleBatchStatus(status: 'active' | 'paused') {
  const rows = selectedRows.value
  if (!rows.length) {
    ElMessage.warning('请先勾选要操作的代理')
    return
  }
  batchLoading.value = true
  try {
    const { data } = await batchUpdateStatus(rows.map((r) => r.id), status)
    if (data.sync_ok === false) {
      ElMessage.warning(data.message || `已更新 ${data.updated} 个，但同步到 GOST 失败`)
    } else {
      ElMessage.success(data.message || `已更新 ${data.updated} 个`)
    }
    await loadProxies()
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '批量操作失败')
  } finally {
    batchLoading.value = false
  }
}

async function handleBatchDelete() {
  const rows = selectedRows.value
  if (!rows.length) {
    ElMessage.warning('请先勾选要删除的代理')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定批量删除选中的 ${rows.length} 个代理？此操作不可撤销。`,
      '批量删除确认',
      { type: 'warning' },
    )
  } catch {
    return
  }
  batchLoading.value = true
  try {
    const { data } = await batchDeleteProxies(rows.map((r) => r.id))
    if (data.sync_ok === false) {
      ElMessage.warning(data.message || `已删除 ${data.deleted} 个，但同步到 GOST 失败`)
    } else {
      ElMessage.success(data.message || `已删除 ${data.deleted} 个`)
    }
    await loadProxies()
  } catch (err: unknown) {
    const e = err as { response?: { data?: { detail?: string } } }
    ElMessage.error(e.response?.data?.detail || '批量删除失败')
  } finally {
    batchLoading.value = false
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
            <el-button type="primary" @click="openCreate">新增代理</el-button>
            <el-button type="primary" :loading="syncLoading" @click="handleSyncClick">
              同步到 GOST
            </el-button>
            <el-button :loading="checkLoading" @click="handleCheckClick">
              立即检测
            </el-button>
            <el-button :loading="importLoading" @click="handleImportClick">
              导入 Excel/CSV
            </el-button>
            <el-button @click="handleDownloadTemplate">
              下载模板 CSV
            </el-button>
          </div>
        </div>
      </template>
      <el-alert type="info" :closable="false" show-icon style="margin-bottom: 16px">
        支持 Excel 或 CSV，需包含「地址」「端口」列，可选「协议」「账号」「密码」「地区」。协议支持 http、https、socks5。导入为合并模式：按地址+端口更新或新增，不会删除文件中未出现的已有代理。同一文件中地址+端口重复将拒绝导入。建议下载 UTF-8 模板；WPS 默认 CSV 也可识别。暂停或已到期的代理不会同步到 GOST。
      </el-alert>
      <div class="filter-bar">
        <el-input
          v-model="searchQuery"
          placeholder="搜索地址/端口"
          clearable
          style="width: 220px"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        />
        <el-select
          v-model="statusFilter"
          placeholder="全部状态"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option label="启用" value="active" />
          <el-option label="暂停" value="paused" />
        </el-select>
        <el-button @click="handleSearch">搜索</el-button>
      </div>
      <div v-if="selectedRows.length > 0" class="batch-bar">
        <span>已选 {{ selectedRows.length }} 项</span>
        <el-button size="small" :loading="batchLoading" @click="handleBatchStatus('active')">批量启用</el-button>
        <el-button size="small" :loading="batchLoading" @click="handleBatchStatus('paused')">批量暂停</el-button>
        <el-button size="small" type="danger" :loading="batchLoading" @click="handleBatchDelete">批量删除</el-button>
      </div>
      <el-table :data="nodes" v-loading="loading" stripe @selection-change="onSelectionChange">
        <el-table-column type="selection" width="48" />
        <el-table-column prop="name" label="名称" width="100" />
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag v-if="(row.status || 'active') === 'active'" type="success" size="small">启用</el-tag>
            <el-tag v-else type="info" size="small">暂停</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="可用性" width="90">
          <template #default="{ row }">
            <el-tag v-if="row.last_ok === true" type="success" size="small">可用</el-tag>
            <el-tag v-else-if="row.last_ok === false" type="danger" size="small">不可用</el-tag>
            <span v-else style="color: var(--el-text-color-secondary)">—</span>
          </template>
        </el-table-column>
        <el-table-column prop="addr" label="地址" min-width="160" />
        <el-table-column prop="region" label="地区" min-width="120" />
        <el-table-column label="协议" width="90">
          <template #default="{ row }">{{ row.connector?.type || row.protocol || 'tcp' }}</template>
        </el-table-column>
        <el-table-column label="延迟" width="90">
          <template #default="{ row }">
            <span v-if="typeof row.last_latency_ms === 'number'">{{ row.last_latency_ms }} ms</span>
            <span v-else style="color: var(--el-text-color-secondary)">—</span>
          </template>
        </el-table-column>
        <el-table-column label="最近检测" width="160">
          <template #default="{ row }">{{ formatDate(row.last_check_at || null) }}</template>
        </el-table-column>
        <el-table-column label="最近错误" min-width="200">
          <template #default="{ row }">
            <el-tooltip v-if="row.last_error" :content="row.last_error" placement="top" :show-after="300">
              <span class="ellipsis">{{ row.last_error }}</span>
            </el-tooltip>
            <span v-else style="color: var(--el-text-color-secondary)">—</span>
          </template>
        </el-table-column>
        <el-table-column label="认证" width="70">
          <template #default="{ row }">
            <el-tag v-if="row.connector?.auth?.username || row.username" type="success" size="small">是</el-tag>
            <el-tag v-else type="info" size="small">否</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="160">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="到期时间" width="160">
          <template #default="{ row }">{{ formatDate(row.expires_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination-bar" v-if="total > 0">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100, 200]"
          layout="total, sizes, prev, pager, next, jumper"
          @current-change="handlePageChange"
          @size-change="handleSizeChange"
        />
      </div>
      <el-empty v-if="nodes.length === 0 && !loading" description="暂无代理，可点击「新增代理」或导入 Excel/CSV" />

      <el-dialog v-model="dialogVisible" :title="dialogTitle" width="440" destroy-on-close>
        <el-form :model="form" label-width="80px">
          <el-form-item label="地址" required>
            <el-input v-model="form.host" placeholder="IP 或域名" clearable />
          </el-form-item>
          <el-form-item label="地区">
            <el-input v-model="form.region" placeholder="可选（如：上海/美国-西海岸）" clearable />
          </el-form-item>
          <el-form-item label="端口" required>
            <el-input-number v-model="form.port" :min="1" :max="65535" :precision="0" style="width: 100%" />
          </el-form-item>
          <el-form-item label="协议">
            <el-select v-model="form.protocol" placeholder="协议" style="width: 100%">
              <el-option
                v-for="opt in protocolOptions"
                :key="opt.value"
                :label="opt.label"
                :value="opt.value"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="账号">
            <el-input v-model="form.username" placeholder="可选" clearable />
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="form.password" type="password" placeholder="可选" clearable show-password />
          </el-form-item>
          <el-form-item label="到期时间">
            <el-date-picker
              v-model="form.expires_at"
              type="datetime"
              placeholder="可选，不填则长期有效"
              value-format="YYYY-MM-DDTHH:mm:ss"
              format="YYYY-MM-DD HH:mm"
              style="width: 100%"
              clearable
            />
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="form.status" placeholder="状态" style="width: 100%">
              <el-option v-for="opt in statusOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
            </el-select>
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="formLoading" @click="submitForm">确定</el-button>
        </template>
      </el-dialog>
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
.batch-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  padding: 8px 12px;
  background: var(--el-fill-color-light);
  border-radius: 4px;
}
.filter-bar {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  align-items: center;
}
.pagination-bar {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
.ellipsis {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: bottom;
}
</style>
