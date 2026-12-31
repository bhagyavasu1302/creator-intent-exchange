import { copyFile, mkdir } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { build, defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

const root = resolve(import.meta.dirname, '../..')
const publicDir = resolve(import.meta.dirname, '.library-public')
const libraryFiles = [
  'README.md',
  'apps/prototype/README.md',
  'contracts/openapi.json',
  'docs/intent-exchange/prd.md',
  'docs/intent-exchange/business-evaluation.md',
  'docs/intent-exchange/unit-economics.csv',
  'docs/intent-exchange/deck/pitch.md',
  'docs/intent-exchange/deck/pitch.pdf',
  'docs/intent-exchange/deck/pitch.pptx',
]

async function prepareLibrary() {
  await Promise.all(libraryFiles.map(async file => {
    const target = resolve(publicDir, 'library-files', file)
    await mkdir(dirname(target), { recursive: true })
    await copyFile(resolve(root, file), target)
  }))
  await build({
    configFile: false,
    root: resolve(root, 'apps/prototype'),
    base: './',
    publicDir: false,
    build: {
      outDir: resolve(publicDir, 'library-files/prototype'),
      emptyOutDir: true,
    },
  })
}

export default defineConfig(async ({ mode, isPreview }) => {
  if (!isPreview) await prepareLibrary()
  const env = loadEnv(mode, process.cwd(), '')
  return {
    plugins: [react()],
    publicDir,
    server: {
      proxy: { '/api': { target: env.API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: false } },
    },
  }
})
