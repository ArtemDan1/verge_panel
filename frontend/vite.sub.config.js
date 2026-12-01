import { cp } from 'node:fs/promises'
import { defineConfig, mergeConfig } from 'vite'
import panelConfig from './vite.config.js'

export default defineConfig(mergeConfig({
  ...panelConfig,
  build: { rollupOptions: { output: panelConfig.build.rollupOptions.output } },
}, {
  base: '/s/',
  publicDir: false,
  plugins: [{
    name: 'subscription-branding',
    async closeBundle() {
      await cp('public/branding', 'dist/s/branding', { recursive: true })
    },
  }],
  build: {
    outDir: 'dist/s',
    rollupOptions: { input: { sub: 'sub.html' } },
  },
}))
