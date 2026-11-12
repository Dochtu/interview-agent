import client from './client'

export const createSession = (payload) => client.post('/v1/sessions', payload)

export const listSessions = (params = {}) => client.get('/v1/sessions', { params })

export const getSession = (id) => client.get(`/v1/sessions/${id}`)

export const listRounds = (id) => client.get(`/v1/sessions/${id}/rounds`)

export async function streamQuestion(id, onUpdate, signal) {
  let response
  try {
    response = await client.post(`/v1/sessions/${id}/next-question/stream`, null, {
      adapter: 'fetch',
      responseType: 'stream',
      signal,
    })
  } catch (error) {
    if (error.response?.data instanceof ReadableStream) {
      // 非 2xx 响应仍是 FastAPI 的 JSON 错误，交回既有的错误处理。
      error.response.data = await new Response(error.response.data).json().catch(() => null)
    }
    throw error
  }

  const interrupted = '题目传输中断，请重试'
  if (!response.data?.getReader) throw new Error(interrupted)
  const reader = response.data.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let question = null

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      const lines = (buffer + decoder.decode(value, { stream: true })).split('\n')
      buffer = lines.pop()

      for (const line of lines) {
        if (!line.trim()) continue
        const event = JSON.parse(line)
        if (event.type === 'start' && !question && Number.isInteger(event.data?.round_id)) {
          question = { ...event.data, question_text: '' }
        } else if (event.type === 'delta' && question && typeof event.text === 'string') {
          question.question_text += event.text
        } else if (event.type === 'done' && question?.question_text) {
          return question
        } else {
          throw new Error(interrupted)
        }
        onUpdate({ ...question })
      }
    }
    throw new Error(interrupted)
  } catch {
    throw new Error(interrupted)
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

export const answerRound = (sessionId, roundId, answerText) =>
  client.post(`/v1/sessions/${sessionId}/rounds/${roundId}/answer`, {
    answer_text: answerText,
  })

export const clarifyRound = (sessionId, roundId, requestText, afterTurn, signal) =>
  client.post(`/v1/sessions/${sessionId}/rounds/${roundId}/clarify`, {
    request_text: requestText,
    after_turn: afterTurn,
  }, { signal })

export const finishSession = (id) => client.post(`/v1/sessions/${id}/finish`)

// 删除本人的历史记录（硬删除，连带轮次/评分/报告/反馈）
export const deleteSession = (id) => client.delete(`/v1/sessions/${id}`)

export const getReport = (id) => client.get(`/v1/sessions/${id}/report`)

// 阶段一 · 准备与准入：首次解析要调模型，可能 3~10 秒
export const analyzeSession = (id, params = {}) =>
  client.post(`/v1/sessions/${id}/analyze`, null, { params })

// 补填 JD / 项目细节，后端会清空解析缓存以触发重新分析
export const updateSessionInputs = (id, payload) =>
  client.patch(`/v1/sessions/${id}/inputs`, payload)

// 简历上传：MinerU 解析约 20 秒，超时要放宽
export const uploadResume = (id, file, onUploadProgress) => {
  const form = new FormData()
  form.append('file', file)
  return client.post(`/v1/sessions/${id}/resume`, form, { timeout: 180000, onUploadProgress })
}
