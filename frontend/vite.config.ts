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
        name: 'VelanmAI',
        short_name: 'VelanmAI',
        theme_color: '#1B5E20',
        background_color: '#FBFBF8',
        display: 'standalone',
        icons: [
          { src: '/logo-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/logo.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
        navigateFallbackDenylist: [/^\/api/],
        runtimeCaching: [
          // Saved data (schedule, alerts, weather, prices, saved chats, claim to-do): network first, saved copy when offline or the server is down
          {
            urlPattern: /\/api\/(weather|alerts|farm|schemes|mandi|profile|ask\/chats\/\d+$|claims\/(latest|\d+$|\d+\/tasks))/, method: 'GET', handler: 'NetworkFirst',
            options: {
              cacheName: 'api-data', networkTimeoutSeconds: 4,
              plugins: [{ fetchDidSucceed: async ({ response }) => { if (response.status >= 500) throw new Error('server down'); return response } }],
            },
          },
          { urlPattern: /\/api\/audio\//, handler: 'CacheFirst', options: { cacheName: 'audio', expiration: { maxEntries: 400 } } },
          { urlPattern: /\/api\/(uploads|refphotos)\//, handler: 'CacheFirst', options: { cacheName: 'photos', expiration: { maxEntries: 200 } } },
        ],
      },
    }),
  ],
  server: {
    host: true,
    proxy: { '/api': { target: API, rewrite: (p) => p.replace(/^\/api/, '') } },
  },
  preview: {
    host: true,
    port: 4173,
    proxy: { '/api': { target: API, rewrite: (p) => p.replace(/^\/api/, '') } },
  },
})
