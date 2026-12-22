import { _electron as electron, expect, test } from '@playwright/test'
import { join } from 'node:path'
import { pastaComVideoSintetico } from './helpers'

const RAIZ_DO_APP = join(__dirname, '..', '..')

// Motor com transcrição e LLM falsos (YOUCHANNEL_FAKE_PIPELINE=1): nada de rede nem de LLM real.
async function abrirApp(escolha: string) {
  const app = await electron.launch({
    args: [RAIZ_DO_APP],
    env: { ...process.env, YOUCHANNEL_FAKE_PIPELINE: '1' },
  })
  await app.evaluate(({ dialog }, caminho) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [caminho] })
  }, escolha)
  const window = await app.firstWindow()
  await expect(window.getByText('Motor pronto', { exact: true })).toBeVisible({ timeout: 30_000 })
  return { app, window }
}

async function importarEEsperarRevisao(
  window: Awaited<ReturnType<typeof abrirApp>>['window'],
  nome: string,
) {
  // Os testes de revisão precisam do modo revisão: o modo automático agendaria sozinho.
  const config = window.getByRole('region', { name: 'Configurações' })
  await config.getByLabel('Revisão (eu aprovo cada vídeo)').check()
  await config.getByRole('button', { name: 'Salvar configurações' }).click()
  await expect(config.getByRole('status')).toHaveText(/Configurações salvas\.|Nenhuma alteração/)
  await window.getByRole('button', { name: 'Escolher arquivos ou pastas' }).click()
  await expect(window.getByRole('status').filter({ hasText: '1 vídeo importado' })).toBeVisible({
    timeout: 60_000,
  })
  const revisao = window.getByRole('region', { name: 'Revisão' })
  const seletor = revisao.getByRole('combobox', { name: 'Vídeo a revisar' })
  const opcao = seletor.locator('option', { hasText: nome })
  await expect(opcao).toHaveCount(1, { timeout: 30_000 })
  await seletor.selectOption((await opcao.getAttribute('value')) ?? '')
  await expect(revisao.getByText('Pronto para revisão')).toBeVisible({ timeout: 90_000 })
  return revisao
}

test('rf05_editar_e_aprovar: edita o título, aprova e o título editado permanece na revisão', async () => {
  const nome = `e2e-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  const { app, window } = await abrirApp(pasta)
  try {
    const revisao = await importarEEsperarRevisao(window, `aula-${nome}.mp4`)
    await revisao.getByLabel('Título').first().fill('Aula editada no e2e')
    await revisao.getByRole('button', { name: 'Salvar metadados' }).first().click()
    await expect(revisao.getByLabel('Título').first()).toHaveValue('Aula editada no e2e')

    await revisao.getByLabel('Agendar para').fill('2030-01-15T10:30')
    await revisao.getByRole('button', { name: 'Aprovar e agendar' }).click()
    await expect(revisao.getByText(/^Aprovado/)).toBeVisible({ timeout: 30_000 })
    await expect(revisao.getByText(/Agendado para/)).toBeVisible()
    await expect(revisao.getByLabel('Título').first()).toHaveValue('Aula editada no e2e')
  } finally {
    await app.close()
  }
})

test('rn03_sem_aprovacao_nao_agenda: sem horário e sem clique, o item continua pronto e nada é agendado', async () => {
  const nome = `e2e-${Date.now()}`
  const pasta = pastaComVideoSintetico(nome)
  const { app, window } = await abrirApp(pasta)
  try {
    const revisao = await importarEEsperarRevisao(window, `aula-${nome}.mp4`)
    const aprovar = revisao.getByRole('button', { name: 'Aprovar e agendar' })
    const horario = revisao.getByLabel('Agendar para')
    // O horário sugerido (RF-11) chega depois da revisão e habilita o botão: espere-o assentar.
    await expect(revisao.getByText(/^Próximo horário sugerido: /)).toBeVisible()
    await expect(horario).not.toHaveValue('')
    await expect(aprovar).toBeEnabled()
    await horario.fill('')
    await expect(aprovar).toBeDisabled()
    await expect(revisao.getByText(/Agendado para/)).toHaveCount(0)
    await expect(revisao.getByText('Pronto para revisão')).toBeVisible()
  } finally {
    await app.close()
  }
})
