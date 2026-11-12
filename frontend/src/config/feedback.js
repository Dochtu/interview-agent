// 反馈枚举文案的唯一数据源，候选人端与管理端共用，避免两侧各写一份。
// 值必须与后端 app/schemas/feedback.py 保持一致。

export const FEEDBACK_CATEGORIES = [
  '题目质量',
  '评分公正',
  '系统体验',
  '流程建议',
  '其他',
]

export const FEEDBACK_STATUS = {
  pending: { label: '待处理', tone: 'warn' },
  reviewed: { label: '处理中', tone: 'progress' },
  resolved: { label: '已解决', tone: 'done' },
}

export const RATING_LABEL = {
  1: '很不满意',
  2: '不满意',
  3: '一般',
  4: '满意',
  5: '非常满意',
}

export function fmtTime(value) {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 16)
}
