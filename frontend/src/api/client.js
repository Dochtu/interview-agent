import axios from 'axios'
import { reactive } from 'vue'

// baseURL 只到 /api，具体路径在调用处区分 /v1/... 与 /admin/...
const client = axios.create({
  baseURL: '/api',
  timeout: 120000, // 出题要调模型，最慢可到 20 秒以上
})

// ---------- 后端连接状态 ----------
// 全局单例：横幅、登录页、轮询都读同一个对象，不各自发探测请求。
// state: checking（首次探测中）| ok | down
export const backend = reactive({
  state: 'checking',
  reason: '',
  checkedAt: null,
})

export function markBackendOk() {
  backend.state = 'ok'
  backend.reason = ''
  backend.checkedAt = Date.now()
}

export function markBackendDown(reason) {
  backend.state = 'down'
  backend.reason = reason
  backend.checkedAt = Date.now()
}

const HEALTH_URL = '/api/v1/health'
const PROBE_TIMEOUT_MS = 4000

/**
 * 主动探测后端是否在线。
 * 用原生 fetch 而不是 client，避免和响应拦截器互相触发、也避免带上登录态。
 * 后端没起时 Vite proxy 会返回 502 text/plain；端口被别的程序占用时
 * 可能返回 200 但正文是纯文本（例如字面量 "404"），两种都要识别。
 */
export async function checkBackend() {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), PROBE_TIMEOUT_MS)
  try {
    const resp = await fetch(HEALTH_URL, { signal: ctrl.signal, cache: 'no-store' })
    const type = resp.headers.get('content-type') || ''

    if (resp.status === 404 && type.includes('application/json')) {
      // 后端在跑，只是加载了新增 health 端点之前的旧代码：业务功能仍可用，
      // 不能误报断线。后续连接状态交给业务请求的响应拦截器维护。
      markBackendOk()
      return true
    }
    if (!resp.ok) throw new Error(`代理返回 HTTP ${resp.status}`)
    if (!type.includes('application/json')) {
      throw new Error(`响应不是 JSON（${type || '无 Content-Type'}），8001 可能被其它程序占用`)
    }

    const data = await resp.json()
    if (data?.status !== 'ok') throw new Error('健康检查返回异常')
    markBackendOk()
  } catch (error) {
    const reason =
      error.name === 'AbortError' ? '探测超时（4 秒无响应）' : error.message || '连接失败'
    markBackendDown(reason)
  } finally {
    clearTimeout(timer)
  }
  return backend.state === 'ok'
}

// 请求拦截：自动带上 token，业务代码不用每次手动加
client.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// 响应拦截：401 统一清 token 并回登录页；同时把连接状态同步给全局
client.interceptors.response.use(
  (resp) => {
    const type = String(resp.headers?.['content-type'] || '')
    if (resp.status === 200 && typeof resp.data === 'string' && !type.includes('json')) {
      // 端口被非 FastAPI 程序占用时会出现这种「假成功」
      markBackendDown('后端返回了纯文本响应，8001 可能被其它程序占用')
    } else {
      markBackendOk()
    }
    return resp
  },
  (error) => {
    const status = error.response?.status
    const hasResponse = Boolean(error.response)

    if (status === 401) {
      // 后端确实响应了，只是登录态失效，不能算断线
      markBackendOk()
      localStorage.removeItem('token')
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    } else if (status === 502 || status === 503 || status === 504) {
      markBackendDown(`代理返回 HTTP ${status}`)
    } else if (!hasResponse && error.code !== 'ECONNABORTED') {
      markBackendDown('无法连接到后端（网络层失败）')
    } else if (status >= 500) {
      markBackendDown(`后端返回 HTTP ${status}`)
    } else if (hasResponse) {
      // 4xx 是业务错误，不代表后端挂了
      markBackendOk()
    }
    // ECONNABORTED 是单次业务请求超时（出题可能很慢），不改变连接状态
    return Promise.reject(error)
  },
)

export default client

// 把后端返回的 detail 抽成一句人能看懂的文案
export function errorMessage(error, fallback = '请求失败，请稍后重试') {
  const status = error.response?.status
  const detail = error.response?.data?.detail

  // 网关类错误且没有结构化 detail，说明请求根本没到 FastAPI
  if ([502, 503, 504].includes(status) && !detail) {
    return '未连接到后端服务：127.0.0.1:8001 无响应，请先启动后端（详见页面顶部提示）'
  }
  if (!error.response && error.code !== 'ECONNABORTED') {
    return '未连接到后端服务：请求未送达，请先启动后端'
  }
  if (typeof detail === 'string') return detail
  if (typeof detail?.message === 'string') return detail.message
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => d.msg || JSON.stringify(d)).join('；')
  }
  if (error.code === 'ECONNABORTED') return '请求超时，模型响应较慢，请重试'
  return fallback
}
