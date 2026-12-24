import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { version } from '../../package.json'

test('RNF-06: o app abre, mostra a versão pelo canal IPC e não expõe Node ao renderer', async () => {
  const app = await electron.launch({ args: [join(__dirname, '..', '..')] })
  try {
    const window = await app.firstWindow()

    await expect(window.getByRole('heading', { name: 'YouChannel' })).toBeVisible()
    await expect(window.getByText(`Versão ${version}`, { exact: true })).toBeVisible()
    // O motor real sobe com `uv run` a partir de ../engine e responde ao health check (RNF-03).
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })

    const requireType = await window.evaluate(
      () => typeof (globalThis as { require?: unknown }).require,
    )
    expect(requireType).toBe('undefined')
  } finally {
    await app.close()
  }
})
