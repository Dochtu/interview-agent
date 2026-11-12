import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router'
import { backend, checkBackend } from './api/client'

// 顺序不能反：base.css 与 glass.css 都要用 tokens.css 定义的变量
import './styles/tokens.css'
import './styles/base.css'
import './styles/glass.css'
import './styles/motion.css'

createApp(App).use(createPinia()).use(router).mount('#app')

// 一进页面就探测后端；断线期间每 10 秒自动重连，后端起来后提示自动消失。
// 只在 down 状态轮询，连上时不会持续发请求。
checkBackend()
setInterval(() => {
  if (backend.state === 'down') checkBackend()
}, 10000)
