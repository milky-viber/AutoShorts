import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { studioApiPlugin } from './server/studioApiPlugin.js';

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    studioApiPlugin(__dirname),
  ],
  server: {
    port: 5173,
    strictPort: false,
  },
});
