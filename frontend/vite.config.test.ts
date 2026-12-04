import { resolve } from 'node:path'

import { createServer } from 'vite'
import { afterEach, describe, expect, it, vi } from 'vitest'

// The deploy criterion (SCRUM-26): `curl -s https://<host>/ | grep <hash>` must find the commit hash,
// so index.html has to carry it, not only the JS bundle.
async function renderIndexHtml() {
  const server = await createServer({
    configFile: resolve(import.meta.dirname, 'vite.config.ts'),
    root: import.meta.dirname,
    appType: 'custom',
    logLevel: 'silent',
    server: { middlewareMode: true },
  })
  try {
    return await server.transformIndexHtml('/', '<meta name="version" content="%VITE_GIT_SHA%" />')
  } finally {
    await server.close()
  }
}

describe('<meta name="version"> in index.html', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('is declared in index.html with the build-time placeholder', async () => {
    const { readFile } = await import('node:fs/promises')
    const html = await readFile(resolve(import.meta.dirname, 'index.html'), 'utf8')

    expect(html).toContain('<meta name="version" content="%VITE_GIT_SHA%" />')
  })

  it('carries the commit hash passed to the build', async () => {
    vi.stubEnv('VITE_GIT_SHA', 'abc1234')

    expect(await renderIndexHtml()).toContain('<meta name="version" content="abc1234" />')
  })

  it.each([undefined, ''])('falls back to "dev" when the variable is %j', async (value) => {
    vi.stubEnv('VITE_GIT_SHA', value)

    const html = await renderIndexHtml()

    expect(html).toContain('<meta name="version" content="dev" />')
    expect(html).not.toContain('%VITE_GIT_SHA%')
  })
})
