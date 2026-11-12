import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// 后端跑在 8001（8000 被 HBuilderX 占用）
const API_TARGET = 'http://127.0.0.1:8001'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    // 端口被占用时直接报错，而不是悄悄换到 5174。
    // 否则你会以为访问的是新代码，其实打开的是上一个没关掉的旧服务。
    strictPort: true,
    proxy: {
      // 前端统一请求 /api，由 Vite 转发到后端。
      // 浏览器看到的是同源请求，因此不需要后端加 CORS 中间件。
      '/api': {
        target: API_TARGET,
        changeOrigin: true,
      },
    },
  },
})
