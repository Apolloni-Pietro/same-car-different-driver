import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// base './' so the production build works from any static file server path
export default defineConfig({
  base: './',
  plugins: [vue()],
})
