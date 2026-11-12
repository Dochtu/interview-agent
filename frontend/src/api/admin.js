import client from './client'

export const overview = () => client.get('/admin/stats/overview')

export const dimensions = () => client.get('/admin/stats/dimensions')

export const weakQuestions = (limit = 5) =>
  client.get('/admin/stats/weak-questions', { params: { limit } })

export const users = (params = {}) => client.get('/admin/users', { params })

export const sessions = (params = {}) => client.get('/admin/sessions', { params })

// 会话全过程回放：准入 → 逐轮问答 → 终止判定 → 报告 → 反馈
export const sessionDetail = (id) => client.get(`/admin/sessions/${id}/detail`)

// 修正单轮评分与评语；后端会同步重算报告总分
export const updateRound = (sessionId, roundId, payload) =>
  client.patch(`/admin/sessions/${sessionId}/rounds/${roundId}`, payload)

// 硬删除整场面试，级联清理轮次/评分/报告/反馈
export const deleteSession = (id) => client.delete(`/admin/sessions/${id}`)

// ---- 用户管理 ----
export const userDetail = (id) => client.get(`/admin/users/${id}`)

export const createUser = (payload) => client.post('/admin/users', payload)

export const updateUser = (id, payload) => client.patch(`/admin/users/${id}`, payload)

// ---- 反馈管理 ----
export const feedbackStats = () => client.get('/admin/feedback/stats')

export const feedbackList = (params = {}) => client.get('/admin/feedback', { params })

export const feedbackDetail = (id) => client.get(`/admin/feedback/${id}`)

export const patchFeedback = (id, payload) =>
  client.patch(`/admin/feedback/${id}`, payload)

export const deleteFeedback = (id) => client.delete(`/admin/feedback/${id}`)

export const questions = (params = {}) => client.get('/admin/questions', { params })

export const createQuestion = (payload) => client.post('/admin/questions', payload)

export const deleteQuestion = (id, force = false) =>
  client.delete(`/admin/questions/${id}`, { params: { force } })

// 文件导入要跑批量 embedding，单独放宽超时（全局是 120s）
export const importQuestions = (form) =>
  client.post('/admin/questions/import', form, { timeout: 300000 })

// 模板接口也要带 token，所以用 axios 取 blob，不能用 <a href> 直连
export async function downloadQuestionTemplate(fmt = 'json') {
  const resp = await client.get('/admin/questions/template', {
    params: { fmt },
    responseType: 'blob',
  })
  const url = URL.createObjectURL(new Blob([resp.data]))
  const link = document.createElement('a')
  link.href = url
  link.download = `questions-template.${fmt}`
  link.click()
  URL.revokeObjectURL(url)
}
