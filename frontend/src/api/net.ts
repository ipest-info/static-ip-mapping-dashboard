import { api } from './client'

export interface MyIpResponse {
  ip: string
  source: 'x-forwarded-for' | 'x-real-ip' | 'remote'
  raw?: {
    x_forwarded_for?: string
    x_real_ip?: string
    remote?: string | null
  }
}

export function getMyIp() {
  return api.get<MyIpResponse>('/api/net/my-ip')
}

