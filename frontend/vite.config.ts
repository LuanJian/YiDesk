import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    rollupOptions: {
      output: {
        // 前端分包：大依赖单独拆包，利于浏览器缓存（echarts 按需注册后由 core/charts/components/renderers 入口分包）
        manualChunks: {
          echarts: ['echarts/core', 'echarts/charts', 'echarts/components', 'echarts/renderers'],
          'element-plus': ['element-plus'],
          vue_vendor: ['vue', 'vue-router', 'pinia'],
        },
      },
    },
    // element-plus 全量注册（app.use(ElementPlus) + 全部图标注册）是管理台主入口的固有体积，
    // 已单独成 chunk；阈值提到 1200 让构建输出保持干净，不掩盖真实分包效果
    chunkSizeWarningLimit: 1200,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8300',
    },
  },
})
