import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
    // './' makes all asset paths relative — required for GCS static hosting.
    // Absolute paths (/assets/...) resolve to storage.googleapis.com/assets/
    // instead of storage.googleapis.com/realai-pilot-portal/assets/ and 404.
    base: './',
    plugins: [react()],
    server: {
        proxy: {
            '/api': { target: 'http://localhost:8080', changeOrigin: true },
        },
    },
})
