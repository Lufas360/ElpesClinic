import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  // ./dev.sh runs Django on 8000 (or DEV_API_PORT); same-origin requests keep session cookies
  // and CSRF simple.
  server: {
    proxy: Object.fromEntries(
      ['/api', '/admin', '/static'].map((path) => [path, {
        target: `http://127.0.0.1:${process.env.DEV_API_PORT ?? 8000}`,
        // Preserve the browser Host so Django can compare it with Origin for CSRF.
        changeOrigin: false,
      }]),
    ),
  },
  test: {
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    clearMocks: true,
  },
});
