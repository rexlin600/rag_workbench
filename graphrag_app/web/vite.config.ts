import vue from '@vitejs/plugin-vue'
import path from 'node:path'
import { defineConfig } from 'vite'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  build: {
    chunkSizeWarningLimit: 1000,
    rollupOptions: {
      onwarn(warning, warn) {
        // Circular chunk warning between md-editor-v3 and codemirror is benign (load-order hint)
        if (warning.code === 'CIRCULAR_CHUNK') return
        warn(warning)
      },
      output: {
        manualChunks: {
          'vue-vendor': ['vue', 'vue-router', 'pinia', '@vueuse/core'],
          'codemirror': ['codemirror', '@codemirror/view', '@codemirror/state', '@codemirror/language', '@codemirror/lang-json', '@codemirror/autocomplete', '@codemirror/commands', '@codemirror/search', '@codemirror/lint', '@codemirror/theme-one-dark'],
          'ui-vendor': ['radix-vue', 'lucide-vue-next'],
          'md-editor': ['md-editor-v3'],
        },
      },
    },
  },
  server: {
    host: '127.0.0.1', // 只监听 IPv4，避免 IPv6 权限问题
    port: 9999, // 前端开发服务器端口（Graphrag App）
    strictPort: true, // 如果端口被占用，直接报错，避免前端地址漂移
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
    },
  },
})
