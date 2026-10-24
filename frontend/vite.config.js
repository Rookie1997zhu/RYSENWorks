import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
      // 强制所有 import 'quill' 指向同一物理路径，避免双 Registry
      quill: fileURLToPath(new URL('./node_modules/quill', import.meta.url)),
    },
    dedupe: ['quill'],
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          if (id.includes('element-plus')) return 'element-plus'
          if (id.includes('@fullcalendar')) return 'fullcalendar'
          if (id.includes('quill')) return 'quill'
          if (id.includes('pdfjs-dist')) return 'pdfjs'
          if (id.includes('three')) return 'three'
          if (id.includes('mammoth') || id.includes('xlsx')) return 'doc-preview'
          if (id.includes('@univerjs') || id.includes('node_modules/react')) return 'univer'
        },
      },
    },
  },
  server: {
    host: '0.0.0.0',
    port: 3000,
    proxy: {
      '/api': 'http://localhost:8000',
      '/media': 'http://localhost:8000',
    },
  },
  preview: {
    host: '0.0.0.0',
    port: 3000,
    proxy: {
      '/api': 'http://localhost:8000',
      '/media': 'http://localhost:8000',
    },
  },
})
