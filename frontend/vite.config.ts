import { defineConfig } from 'vite';

// Vite config for LUMEN frontend
// The frontend runs on port 3000 and communicates with:
//   - llama-server on port 8080 (direct, for inference)
//   - FastAPI backend on port 8000 (for persistence & tools)
export default defineConfig({
  server: {
    port: 3000,
    open: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
    rollupOptions: {
      // Multi-page: the CHW app + the standalone supervisor triage view.
      input: {
        main: 'index.html',
        supervisor: 'supervisor.html',
      },
    },
  },
});
