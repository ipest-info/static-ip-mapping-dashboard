import { api } from './client'

export function listProxies() {
  return api.get<{ nodes: unknown[]; count: number }>('/api/proxies/list')
}

export function importProxies(file: File) {
  const form = new FormData()
  form.append('file', file)
  return api.post<{ ok: boolean; count: number; message: string }>('/api/proxies/import', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function syncProxies() {
  return api.post<{ ok: boolean; count: number; message: string }>('/api/proxies/sync')
}
