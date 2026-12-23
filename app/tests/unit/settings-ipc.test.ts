import { describe, expect, it, vi } from 'vitest'
import {
  type IpcMainLike,
  registerAccountHandlers,
  registerSettingsHandlers,
} from '../../src/main/ipc'
import {
  IPC_CHANNELS,
  validaChaveLlm,
  validaDownloadDeModelo,
  validaIdDeConta,
  validaMudancasDeConfiguracao,
} from '../../src/shared/ipc'

function fakeIpc() {
  const handlers = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
  const ipc: IpcMainLike = { handle: (canal, listener) => void handlers.set(canal, listener) }
  return { ipc, handlers }
}

describe('RF-22 e RN-08: entrada das Configurações validada no main', () => {
  it('rf22_recusa_chave_fora_da_lista_de_configuracao', () => {
    expect(() => validaMudancasDeConfiguracao([{ silence_threshold_db: '-35' }])).toThrow(
      /desconhecida/,
    )
    expect(() => validaMudancasDeConfiguracao([{ timezone: 1 }])).toThrow(/inválido/)
    expect(() => validaMudancasDeConfiguracao([{ start_with_windows: 'sim' }])).toThrow(/booleano/)
    expect(
      validaMudancasDeConfiguracao([{ timezone: 'Europe/Lisbon', start_with_windows: false }]),
    ).toEqual({
      timezone: 'Europe/Lisbon',
      start_with_windows: false,
    })
  })

  it('rn08_chave_do_llm_precisa_de_provedor_conhecido_e_chave', () => {
    expect(() => validaChaveLlm(['outro', null, 'k'])).toThrow(/provedor/)
    expect(() => validaChaveLlm(['anthropic', null, '   '])).toThrow(/chave/)
    expect(validaChaveLlm(['openai', '', ' sk-x '])).toEqual({
      provedor: 'openai',
      modelo: null,
      chave: 'sk-x',
    })
  })

  it('rf22_download_do_modelo_exige_consentimento_e_modelo_conhecido', () => {
    expect(() => validaDownloadDeModelo(['small', false])).toThrow(/consentimento/)
    expect(() => validaDownloadDeModelo(['gigante', true])).toThrow(/inválido/)
    expect(validaDownloadDeModelo(['base', true])).toEqual({ modelo: 'base' })
  })

  it('rf07_id_de_conta_precisa_ser_inteiro_positivo', () => {
    expect(validaIdDeConta([3])).toBe(3)
    expect(() => validaIdDeConta([0])).toThrow(/inválido/)
  })

  it('rf22_canais_de_configuracao_chamam_o_handler_depois_de_validar', async () => {
    const { ipc, handlers } = fakeIpc()
    const alvo = {
      ler: vi.fn().mockResolvedValue({ values: {} }),
      gravar: vi.fn().mockResolvedValue({ values: {} }),
      salvarChave: vi.fn().mockResolvedValue(undefined),
      baixarModelo: vi.fn().mockResolvedValue({ jobId: 1 }),
    }
    registerSettingsHandlers(ipc, alvo)
    await handlers.get(IPC_CHANNELS.gravarConfiguracoes)?.({}, { timezone: 'Europe/Lisbon' })
    expect(alvo.gravar).toHaveBeenCalledWith({ timezone: 'Europe/Lisbon' })
    expect(() => handlers.get(IPC_CHANNELS.gravarConfiguracoes)?.({}, { x: 1 })).toThrow(
      /desconhecida/,
    )
    expect(() => handlers.get(IPC_CHANNELS.baixarModeloTranscricao)?.({}, 'small', false)).toThrow(
      /consentimento/,
    )
    expect(alvo.baixarModelo).not.toHaveBeenCalled()
  })

  it('rf07_canais_de_contas_validam_o_id_antes_do_motor', () => {
    const { ipc, handlers } = fakeIpc()
    const alvo = {
      listar: vi.fn().mockResolvedValue([]),
      conectarYoutube: vi.fn().mockResolvedValue({}),
      conectarInstagram: vi.fn().mockResolvedValue({}),
      conectarTikTok: vi.fn().mockResolvedValue({}),
      desconectar: vi.fn().mockResolvedValue(undefined),
    }
    registerAccountHandlers(ipc, alvo)
    expect(() => handlers.get(IPC_CHANNELS.desconectarConta)?.({}, -5)).toThrow(/inválido/)
    expect(alvo.desconectar).not.toHaveBeenCalled()
  })
})
