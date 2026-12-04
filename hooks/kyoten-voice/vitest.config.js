// The workspace config skips git-ignored folders such as plugins/, so this
// plugin runs its own tests: pnpm exec vitest run --config plugins/hooks/kyoten-voice/vitest.config.js
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  // Keep Vite's cache out of the plugin folder, so kyoten plugin add copies only the plugin.
  cacheDir: fileURLToPath(
    new URL('../../../node_modules/.vite/kyoten-voice-plugin', import.meta.url)
  ),
  test: {
    root: fileURLToPath(new URL('.', import.meta.url)),
    environment: 'node',
    include: ['__tests__/**/*.test.js'],
  },
});
