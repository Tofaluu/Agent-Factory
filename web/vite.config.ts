import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// "vite build" makes the page that the app serves; "vite build --mode online" the demo that needs no server.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  base: mode === 'online' ? './' : '/',
  build: { outDir: mode === 'online' ? 'dist' : '../factory/page', emptyOutDir: true },
  server: { host: '127.0.0.1', proxy: { '/api': 'http://127.0.0.1:8321' } },
}))
