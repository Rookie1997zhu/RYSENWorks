import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

const prodProxy = {
  '/api': {
    target: 'https://www.rysenworks.com',
    changeOrigin: true,
    secure: true,
  },
  '/media': {
    target: 'https://www.rysenworks.com',
    changeOrigin: true,
    secure: true,
  },
}

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [
    uni(),
  ],
  css: {
    preprocessorOptions: {
      scss: {
        // 让 uni.scss / 各页 @import 'styles/tokens.scss' 能解析到 src/
        includePaths: [path.resolve(__dirname, 'src')],
        loadPaths: [path.resolve(__dirname, 'src')],
      },
    },
  },
  server: {
    proxy: prodProxy,
  },
  preview: {
    proxy: prodProxy,
  },
})
