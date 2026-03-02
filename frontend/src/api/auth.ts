import { api } from './client'

export interface LoginReq {
  username: string
  password: string
}

export interface LoginRes {
  access_token: string
  token_type: string
}

export function login(data: LoginReq) {
  return api.post<LoginRes>('/api/auth/login', data)
}

export function getMe() {
  return api.get('/api/auth/me')
}
