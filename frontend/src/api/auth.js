import qs from 'qs'

import client from './client'

// 登录接口用的是 OAuth2PasswordRequestForm：
// 必须是 form-urlencoded，发 JSON 会直接 422。
export const login = (username, password) =>
  client.post('/v1/auth/login', qs.stringify({ username, password }), {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })

// 注册接口是普通 JSON
export const register = (payload) => client.post('/v1/auth/register', payload)

export const me = () => client.get('/v1/auth/me')
