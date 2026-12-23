import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { perfilTemporario } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

test('rf31_conectar_google_agenda: conecta a agenda com OAuth simulado e mostra a agenda criada', async () => {
  const perfil = perfilTemporario()
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...perfil.env, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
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
    perfil.remover()
  }
})

test('rf31_escolher_sincronizacao: a escolha do que sincronizar fica salva na tela Contas', async () => {
  const perfil = perfilTemporario()
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...perfil.env, YOUCHANNEL_FAKE_PIPELINE: '1', YOUCHANNEL_FAKE_OAUTH: '1' },
  })
  try {
    const window = await app.firstWindow()
    await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
    const painel = window.getByRole('region', { name: 'Google Agenda' })
    // Espera o painel ler o motor antes de decidir se precisa conectar.
    const conectar = painel.getByRole('button', { name: 'Conectar Google Agenda' })
    const conectada = painel.getByText('Conectado. Agenda "YouChannel" pronta.')
    await expect(conectar.or(conectada)).toBeVisible({ timeout: 15_000 })
    if (await conectar.isVisible()) await conectar.click()
    await expect(conectada).toBeVisible({ timeout: 15_000 })
    const escolha = painel.getByLabel('O que sincronizar')
    await escolha.selectOption('publicacoes')
    await expect(escolha).toHaveValue('publicacoes', { timeout: 15_000 })
  } finally {
    await app.close()
    perfil.remover()
  }
})
