// 菜单与路由的唯一数据源。
// 增删入口只改这里的数组，SideNav 与路由表都从它生成，不改任何 .vue 文件。
// view 对应 src/views/admin 下的文件名（不含 .vue）。

export const appNav = [
  { key: 'start', title: '开始面试', path: '/app/start', name: 'app-start' },
  { key: 'history', title: '历史记录', path: '/app/history', name: 'app-history' },
]

export const adminNav = [
  { key: 'overview', title: '概览', path: '/admin/overview', name: 'admin-overview', view: 'OverviewView' },
  { key: 'users', title: '用户', path: '/admin/users', name: 'admin-users', view: 'UsersView' },
  { key: 'sessions', title: '会话', path: '/admin/sessions', name: 'admin-sessions', view: 'SessionsView' },
  { key: 'knowledge', title: '知识库', path: '/admin/knowledge', name: 'admin-knowledge', view: 'KnowledgeView' },
  { key: 'feedback', title: '反馈', path: '/admin/feedback', name: 'admin-feedback', view: 'FeedbackView' },
]
