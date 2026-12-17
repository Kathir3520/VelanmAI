import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'
import { defineConfig } from 'vite'

const API = process.env.API_URL || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'உழவன் துணை — Farm Helper',
        short_name: 'Farm Helper',
        theme_color: '#1B5E20',
        background_color: '#FAFAF5',
        display: 'standalone',
        icons: [{ src: '/favicon.svg', sizes: 'any', type: 'image/svg+xml' }],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,woff2}'],
        navigateFallbackDenylist: [/^\/api/],
        runtimeCaching: [
          { urlPattern: /\/api\/(weather|alerts|farm|schemes|mandi)/, handler: 'NetworkFirst', options: { cacheName: 'api-data', networkTimeoutSeconds: 4 } },
          { urlPattern: /\/api\/audio\//, handler: 'CacheFirst', options: { cacheName: 'audio' } },
        ],
      },
    }),
  ],
  server: {
    host: true,
    proxy: { '/api': { target: API, rewrite: (p) => p.replace(/^\/api/, '') } },
  },
})
