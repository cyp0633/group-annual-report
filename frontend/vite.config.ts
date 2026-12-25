import { defineConfig } from 'vite'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Bind IPv4 loopback: WSL2 mirrored networking only forwards 127.0.0.1 to Windows,
    // while the default (localhost -> ::1) is unreachable from the Windows host.
    host: '127.0.0.1',
    // All the data: python3 server/app.py --dev
    proxy: { '/api': 'http://127.0.0.1:8787' },
  },
})
