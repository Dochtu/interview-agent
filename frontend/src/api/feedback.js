import client from './client'

// 未提交时后端返回 null，调用方据此显示「填写反馈」
export const getMyFeedback = (sessionId) =>
  client.get(`/v1/sessions/${sessionId}/feedback`)

// 提交与修改共用一个 upsert 接口；管理员开始处理后后端会锁定原文
export const upsertMyFeedback = (sessionId, payload) =>
  client.post(`/v1/sessions/${sessionId}/feedback`, payload)

export const listMyFeedback = (params = {}) =>
  client.get('/v1/feedback/mine', { params })
