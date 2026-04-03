import { api } from './client'

export interface MappingItem {
  pc_ip: string
  pc_ip_id: number
  remark: string
  proxy: { id: number; name: string; addr: string } | null
  proxy_id: number | null
  is_override: boolean
}

export interface MappingListRes {
  mappings: MappingItem[]
  proxies: { id: number; name: string; addr: string }[]
  pc_list: { id: number; ip_or_range: string; remark: string }[]
}

export function getMappingList() {
  return api.get<MappingListRes>('/api/mappings/list')
}

export function getPcList() {
  return api.get<{ items: { id: number; ip_or_range: string; remark: string }[] }>('/api/mappings/pc-list')
}

export function addPc(ip_or_range: string, remark?: string) {
  return api.post('/api/mappings/pc', { ip_or_range, remark: remark || '' })
}

export function batchAddPc(items: { ip_or_range: string; remark?: string }[]) {
  return api.post<{ count: number; message?: string }>('/api/mappings/pc/batch', { items })
}

export function removePc(pcId: number) {
  return api.delete(`/api/mappings/pc/${pcId}`)
}

export function batchRemovePc(ids: number[]) {
  return api.post<{ ok: boolean; deleted: number; message: string }>(
    '/api/mappings/pc/batch-delete',
    { ids },
  )
}

export function setOverride(pcId: number, proxyNodeId: number | null) {
  return api.put<{
    ok: boolean
    iptables?: {
      ok: boolean
      executed?: boolean
      message?: string
      script_path?: string
      overrides_count?: number
      error?: string
    }
  }>(`/api/mappings/override/${pcId}`, { proxy_node_id: proxyNodeId })
}

export function applyIptablesOverrides() {
  return api.post<{
    ok: boolean
    script_path: string
    executed: boolean
    message: string
    overrides_count: number
  }>('/api/mappings/apply-iptables-overrides')
}
