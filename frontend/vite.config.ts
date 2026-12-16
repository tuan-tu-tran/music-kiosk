import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
export default defineConfig({
  base: './',
  server: {
    host: '0.0.0.0',
  },
  devtools: {
    // Remove this `apply` property to enable devtools for build as well
    apply: 'serve',
  },
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'Music Kiosk',
        short_name: 'Music Kiosk',
        description: 'A simple music player for little listeners.',
        start_url: '.',
        scope: './',
        display: 'standalone',
        background_color: '#ffffff',
        theme_color: '#ffffff',
        icons: [
          {
            src: 'pwa-icon-192.png',
            sizes: '192x192',
            type: 'image/png',
          },
          {
            src: 'pwa-icon-512.png',
            sizes: '512x512',
            type: 'image/png',
          },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,ico,json,png,svg,webmanifest,mp3}'],
        maximumFileSizeToCacheInBytes: 10 * 1024 * 1024,
        globIgnores: [
          '**/manifest.webmanifest',
          '**/pwa-icon-192.png',
          '**/pwa-icon-512.png',
        ],
        runtimeCaching: [
          {
            urlPattern: /\.(mp3|wav)$/i,
            handler: 'CacheFirst',
            options: {
              cacheName: 'track-audio',
              expiration: {
                maxEntries: 100,
              },
              cacheableResponse: {
                statuses: [200],
              },
            },
          },
        ],
      },
    }),
  ],
})
