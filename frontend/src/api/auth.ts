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

export interface ChangePasswordReq {
  old_password: string
  new_password: string
}

export function changePassword(data: ChangePasswordReq) {
  return api.post('/api/auth/change-password', data)
}
