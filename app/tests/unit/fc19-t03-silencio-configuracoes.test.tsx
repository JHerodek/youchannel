// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { SettingsPage } from '../../src/renderer/src/features/settings/SettingsPage'
import { validaMudancasDeConfiguracao, type YouChannelApi } from '../../src/shared/ipc'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

/** A tela passa pela mesma validação que o main aplica antes de chegar ao motor. */
function producao() {
  const valores: Record<string, string> = {
    start_with_windows: 'true',
    silence_threshold_db: '-35',
    silence_min_duration_s: '0.5',
  }
  const gravadas: unknown[] = []
  window.youchannel = {
    lerConfiguracoes: async () => ({ values: { ...valores } }),
    gravarConfiguracoes: async (mudancas: unknown) => {
      const aceitas = validaMudancasDeConfiguracao([mudancas])
      gravadas.push(aceitas)
      Object.assign(valores, aceitas)
      return { values: { ...valores } }
    },
  } as unknown as YouChannelApi
  return { gravadas }
}

const campo = async (nome: RegExp) =>
  (await screen.findByRole('textbox', { name: nome })) as HTMLInputElement

describe('limiar e duração do silêncio configuráveis (RF-18)', () => {
  it('rf18_main_aceita_numeros_na_faixa_do_motor', () => {
    const mudancas = { silence_threshold_db: '-42', silence_min_duration_s: '0,8' }
    expect(validaMudancasDeConfiguracao([mudancas])).toEqual(mudancas)
  })

  it.each([
    ['silence_threshold_db', '5'],
    ['silence_threshold_db', '-120'],
    ['silence_threshold_db', ''],
    ['silence_threshold_db', 'baixo'],
    ['silence_threshold_db', true],
    ['silence_min_duration_s', '-1'],
    ['silence_min_duration_s', '0'],
    ['silence_min_duration_s', '120'],
    ['silence_min_duration_s', '0x10'],
  ])('rf18_main_recusa_%s_igual_a_%s', (chave, valor) => {
    expect(() => validaMudancasDeConfiguracao([{ [chave]: valor }])).toThrow(/inválido/)
  })

  it('rf18_tela_mostra_os_valores_e_salva_os_novos', async () => {
    const { gravadas } = producao()
    render(<SettingsPage />)
    const limiar = await campo(/Limiar do silêncio/)
    const duracao = await campo(/Duração mínima do silêncio/)
    expect([limiar.value, duracao.value]).toEqual(['-35', '0.5'])

    fireEvent.change(limiar, { target: { value: '-42' } })
    fireEvent.change(duracao, { target: { value: '0,8' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar configurações' }))

    expect(await screen.findByText('Configurações salvas.')).toBeTruthy()
    await waitFor(() =>
      expect(gravadas).toEqual([{ silence_threshold_db: '-42', silence_min_duration_s: '0,8' }]),
    )
  })
})
