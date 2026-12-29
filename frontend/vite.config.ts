import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173 },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'charts', test: /[\\/]echarts[\\/]/ },
            { name: 'render', priority: 10, test: /[\\/]zrender[\\/]/ },
          ],
        },
      },
    },
  },
});
