import { api } from './client'

export interface ProxyNode {
  id: number
  name: string
  host: string
  region?: string
  port: number
  protocol: string
  username: string
  password: string
  addr: string
  status: 'active' | 'paused'
  created_at: string | null
  expires_at: string | null
  last_check_at?: string | null
  last_ok?: boolean | null
  last_latency_ms?: number | null
  last_error?: string | null
  connector?: { type: string; auth?: { username?: string } }
}

export interface ProxyCreate {
  host: string
  region?: string
  port: number
  protocol?: string
  username?: string
  password?: string
  expires_at?: string | null
  status?: 'active' | 'paused'
}

export function batchUpdateStatus(ids: number[], status: 'active' | 'paused') {
  return api.post<{ ok: boolean; updated: number; sync_ok?: boolean; message: string }>(
    '/api/proxies/batch-status',
    { ids, status },
  )
}

export function batchDeleteProxies(ids: number[]) {
  return api.post<{ ok: boolean; deleted: number; sync_ok?: boolean; message: string }>(
    '/api/proxies/batch-delete',
    { ids },
  )
}

export function listProxies(params?: { search?: string; status?: string; page?: number; pageSize?: number }) {
  return api.get<{ nodes: ProxyNode[]; count: number; total: number }>('/api/proxies/list', {
    params: {
      search: params?.search || '',
      status: params?.status || '',
      page: params?.page || 1,
      page_size: params?.pageSize || 50,
    },
  })
}

export function getProxy(id: number) {
  return api.get<ProxyNode>(`/api/proxies/${id}`)
}

export function createProxy(data: ProxyCreate) {
  return api.post<ProxyNode>('/api/proxies', data)
}

export function updateProxy(id: number, data: Partial<ProxyCreate>) {
  return api.put<ProxyNode>(`/api/proxies/${id}`, data)
}

export function deleteProxy(id: number) {
  return api.delete(`/api/proxies/${id}`)
}

export function importProxies(file: File) {
  const form = new FormData()
  form.append('file', file)
  return api.post<{ ok: boolean; count: number; message: string }>('/api/proxies/import', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function downloadImportTemplate() {
  return api.get('/api/proxies/import-template', { responseType: 'blob' })
}

export function syncProxies() {
  return api.post<{ ok: boolean; count: number; message: string }>('/api/proxies/sync')
}

export function checkProxiesNow() {
  return api.post<{ ok: boolean; checked: number }>('/api/proxies/check-now')
}
