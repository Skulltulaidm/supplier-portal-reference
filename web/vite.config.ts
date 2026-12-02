import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // En desarrollo, las peticiones a /v1 se reenvían a la API local (puerto 8000).
  // Así el navegador cree que todo viene del mismo origen y no hay problemas de CORS con la API.
  server: { proxy: { '/v1': 'http://localhost:8000' } },
})
