import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { fileURLToPath } from 'node:url'

const api = process.env.PORTAL_API ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    proxy: {
      '^/auth(?:\\?|$)': {
        target: api,
        rewrite: path => path.replace(/^\/auth/, '/account/callback'),
      },
      '/api/v1/ml/explain': {
        target: api,
      },
      '/api': {
        target: api,
        rewrite: path => path.replace(/^\/api/, ''),
      },
    },
  },
})
