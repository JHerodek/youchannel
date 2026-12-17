import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'

const RAIZ_DO_APP = join(__dirname, '..', '..')

test('rf31_conectar_google_agenda: conecta a agenda com OAuth simulado e mostra a agenda criada', async () => {
  const env: Record<string, string> = {}
  for (const [chave, valor] of Object.entries(process.env)) {
    if (valor !== undefined) env[chave] = valor
  }
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...env, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
  })
  try {
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
    const painel = window.getByRole('region', { name: 'Google Agenda' })
    await painel.getByRole('button', { name: 'Conectar Google Agenda' }).click()
    await expect(painel.getByText('Conectado. Agenda "YouChannel" pronta.')).toBeVisible({
      timeout: 15_000,
    })
  } finally {
    await app.close()
  }
})

test('rf31_escolher_sincronizacao: a escolha do que sincronizar fica salva na tela Contas', async () => {
  const env: Record<string, string> = {}
  for (const [chave, valor] of Object.entries(process.env)) {
    if (valor !== undefined) env[chave] = valor
  }
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...env, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
  })
  try {
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
    const painel = window.getByRole('region', { name: 'Google Agenda' })
    await painel.getByRole('button', { name: 'Conectar Google Agenda' }).click()
    await expect(painel.getByText('Conectado. Agenda "YouChannel" pronta.')).toBeVisible({
      timeout: 15_000,
    })
    const escolha = painel.getByLabel('O que sincronizar')
    await escolha.selectOption('publicacoes')
    await expect(escolha).toHaveValue('publicacoes', { timeout: 15_000 })
  } finally {
    await app.close()
  }
})
