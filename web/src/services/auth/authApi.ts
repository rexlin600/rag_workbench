import api from '../axios'

export interface LoginRequest {
  email: string
  password: string
}

export interface RegisterRequest {
  email: string
  password: string
}

export interface UserInfo {
  id: number
  account: string
  role: string
  nickname?: string | null
  email?: string | null
  avatar_url?: string | null
}

export interface UpdateProfileRequest {
  account?: string
  nickname?: string | null
  password?: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user: UserInfo
}

export async function login(data: LoginRequest): Promise<TokenResponse> {
  return api.post<TokenResponse>('/api/v1/auth/login', data)
}

export async function register(data: RegisterRequest): Promise<TokenResponse> {
  return api.post<TokenResponse>('/api/v1/auth/register', data)
}

export async function logout(): Promise<{ success: boolean } | any> {
  return api.post('/api/v1/auth/logout')
}

export async function getProfile(): Promise<UserInfo> {
  return api.get<UserInfo>('/api/v1/auth/profile')
}

export async function updateProfile(data: UpdateProfileRequest): Promise<UserInfo> {
  return api.put<UserInfo>('/api/v1/auth/profile', data)
}
