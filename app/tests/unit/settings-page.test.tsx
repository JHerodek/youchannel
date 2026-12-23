// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { TEXTOS } from '../../src/renderer/src/lib/strings'
import { SettingsPage } from '../../src/renderer/src/features/settings/SettingsPage'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const valoresIniciais = {
  work_folder: '',
  llm_provider: 'anthropic',
  llm_model: '',
  transcription_model: 'small',
  transcription_language: 'auto',
  metadata_language: 'auto',
  timezone: 'America/Sao_Paulo',
  review_mode: 'revisao',
  start_with_windows: 'true',
  youtube_visibility: 'public',
}

function instalar(overrides: Partial<YouChannelApi> = {}) {
  const api = {
    lerConfiguracoes: vi.fn().mockResolvedValue({ values: valoresIniciais }),
    gravarConfiguracoes: vi
      .fn()
      .mockResolvedValue({ values: { ...valoresIniciais, timezone: 'Europe/Lisbon' } }),
    salvarChaveLlm: vi.fn().mockResolvedValue(undefined),
    baixarModeloTranscricao: vi.fn().mockResolvedValue({ jobId: 9 }),
    ...overrides,
  }
  window.youchannel = api as unknown as YouChannelApi
  return api
}

describe('tela Configurações (RF-22)', () => {
  it('rf22_config_persiste: salva só o fuso alterado', async () => {
    const api = instalar()
    render(<SettingsPage />)
    await screen.findByLabelText('Fuso horário')
    fireEvent.change(screen.getByLabelText('Fuso horário'), { target: { value: 'Europe/Lisbon' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar configurações' }))
    await waitFor(() =>
      expect(api.gravarConfiguracoes).toHaveBeenCalledWith({ timezone: 'Europe/Lisbon' }),
    )
    expect(await screen.findByText('Configurações salvas.')).toBeTruthy()
  })

  it('fc2_t11_visibilidade_do_youtube_e_salva_nas_configuracoes', async () => {
    const api = instalar()
    render(<SettingsPage />)
    const publico = (await screen.findByRole('radio', { name: 'Público' })) as HTMLInputElement
    expect(publico.checked).toBe(true)
    fireEvent.click(screen.getByRole('radio', { name: 'Não listado' }))
    fireEvent.click(screen.getByRole('button', { name: 'Salvar configurações' }))
    await waitFor(() =>
      expect(api.gravarConfiguracoes).toHaveBeenCalledWith({ youtube_visibility: 'unlisted' }),
    )
  })

  it('rf22_pasta_de_trabalho_recusada_mostra_o_motivo_do_motor', async () => {
    const motivo = 'A pasta de trabalho não existe.'
    instalar({
      gravarConfiguracoes: vi
        .fn()
        .mockRejectedValue(new Error(`Error: o motor respondeu HTTP 422: ${motivo}`)),
    })
    render(<SettingsPage />)
    fireEvent.change(await screen.findByLabelText('Pasta de trabalho'), {
      target: { value: 'C:\\nao-existe' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar configurações' }))
    expect((await screen.findByRole('alert')).textContent).toBe(motivo)
    expect(screen.queryByText('Etapas de edição ligadas (fase 4)')).toBeNull()
  })

  it('rn08_chave_do_llm_vai_so_ao_canal_de_teste_e_some_da_tela', async () => {
    const api = instalar()
    render(<SettingsPage />)
    const campo = (await screen.findByLabelText('Chave do provedor')) as HTMLInputElement
    expect(campo.type).toBe('password')
    fireEvent.change(campo, { target: { value: 'chave-de-teste' } })
    fireEvent.click(screen.getByRole('button', { name: 'Testar e salvar chave' }))
    await waitFor(() =>
      expect(api.salvarChaveLlm).toHaveBeenCalledWith('anthropic', null, 'chave-de-teste'),
    )
    await waitFor(() => expect(campo.value).toBe(''))
  })

  it('rf22_chave_recusada_mostra_erro_e_nao_limpa_o_campo', async () => {
    instalar({ salvarChaveLlm: vi.fn().mockRejectedValue(new Error('422')) })
    render(<SettingsPage />)
    const campo = (await screen.findByLabelText('Chave do provedor')) as HTMLInputElement
    fireEvent.change(campo, { target: { value: 'errada' } })
    fireEvent.click(screen.getByRole('button', { name: 'Testar e salvar chave' }))
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(campo.value).toBe('errada')
  })

  it('rf22_download_do_modelo_so_com_consentimento', async () => {
    const api = instalar()
    render(<SettingsPage />)
    const baixar = await screen.findByRole('button', { name: 'Baixar modelo' })
    expect(baixar.hasAttribute('disabled')).toBe(true)
    fireEvent.click(
      screen.getByRole('checkbox', { name: 'Concordo em baixar o modelo escolhido.' }),
    )
    fireEvent.click(baixar)
    await waitFor(() => expect(api.baixarModeloTranscricao).toHaveBeenCalledWith('small'))
  })

  it('rf11_horarios_de_pico_saem_do_grupo_em_breve', async () => {
    instalar()
    render(<SettingsPage />)
    await screen.findByRole('button', { name: TEXTOS.configuracoes.salvar })
    expect(screen.queryByRole('checkbox', { name: /Horários de pico/ })).toBeNull()
    expect(screen.queryByText('Em breve')).toBeNull()
  })
})
