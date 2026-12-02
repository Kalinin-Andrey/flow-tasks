import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  envPrefix: ['VITE_', 'API_'],
  server: {
    proxy: {
      '/tasks': 'http://127.0.0.1:8001',
      '/metrics': 'http://127.0.0.1:8001',
      '/stats': 'http://127.0.0.1:8001',
      '/health': 'http://127.0.0.1:8001',
    },
  },
})
