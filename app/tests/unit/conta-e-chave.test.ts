import { describe, expect, it, vi } from 'vitest'
import { buscarCanal, ContaYoutube, ErroDeCanal } from '../../src/main/conta/contaYoutube'
import {
  chaveNoCofre,
  entregarChaveSalva,
  salvarChaveLlm,
} from '../../src/main/configuracao/chaveLlm'
import type { FetchLike } from '../../src/main/oauth/google'

const canalOk: FetchLike = async () => ({
  ok: true,
  status: 200,
  json: async () => ({ items: [{ id: 'UC9', snippet: { title: 'Meu canal' } }] }),
})

describe('RF-07 e RN-08: conta do YouTube', () => {
  it('rf07_conectar_registra_so_id_e_nome_no_motor', async () => {
    const motor = {
      listarContas: vi.fn(),
      conectarConta: vi.fn().mockResolvedValue({
        id: 1,
        network: 'youtube',
        displayName: 'Meu canal',
        externalId: 'UC9',
        state: 'conectada',
      }),
      desconectarConta: vi.fn(),
    }
    const oauth = {
      connect: vi.fn(),
      disconnect: vi.fn(),
      getAccessToken: vi.fn().mockResolvedValue('TOKEN-SECRETO'),
    }
    const conta = new ContaYoutube({ oauth, fetch: canalOk, motor: () => motor })

    await conta.conectar()

    expect(motor.conectarConta).toHaveBeenCalledWith({
      display_name: 'Meu canal',
      external_id: 'UC9',
    })
    expect(JSON.stringify(motor.conectarConta.mock.calls)).not.toContain('TOKEN-SECRETO')
  })

  it('rf07_desconectar_revoga_o_oauth_e_marca_a_conta', async () => {
    const motor = {
      listarContas: vi.fn().mockResolvedValue([{ id: 4, network: 'youtube' }]),
      conectarConta: vi.fn(),
      desconectarConta: vi.fn().mockResolvedValue(undefined),
    }
    const oauth = {
      connect: vi.fn(),
      disconnect: vi.fn().mockResolvedValue(undefined),
      getAccessToken: vi.fn(),
    }
    await new ContaYoutube({ oauth, fetch: canalOk, motor: () => motor }).desconectar(4)
    expect(oauth.disconnect).toHaveBeenCalledTimes(1)
    expect(motor.desconectarConta).toHaveBeenCalledWith(4)
  })

  it('rf07_canal_ilegivel_vira_erro_claro', async () => {
    const semCanal: FetchLike = async () => ({
      ok: true,
      status: 200,
      json: async () => ({ items: [] }),
    })
    await expect(buscarCanal(semCanal, 't')).rejects.toBeInstanceOf(ErroDeCanal)
    const recusado: FetchLike = async () => ({ ok: false, status: 401, json: async () => ({}) })
    await expect(buscarCanal(recusado, 't')).rejects.toBeInstanceOf(ErroDeCanal)
  })
})

describe('RN-08: chave do LLM só no cofre, depois de testada', () => {
  function cofreMemoria() {
    const dados = new Map<string, string>()
    return {
      dados,
      get: (chave: string) => dados.get(chave),
      set: (chave: string, valor: string) => void dados.set(chave, valor),
    }
  }

  it('rn08_chave_que_falha_no_teste_nao_vai_ao_cofre', async () => {
    const cofre = cofreMemoria()
    const motor = {
      testarChaveLlm: vi.fn().mockRejectedValue(new Error('422')),
      definirChaveLlm: vi.fn(),
    }
    await expect(salvarChaveLlm({ cofre, motor }, 'anthropic', null, 'ruim')).rejects.toThrow()
    expect(cofre.dados.size).toBe(0)
    expect(motor.definirChaveLlm).not.toHaveBeenCalled()
  })

  it('rn08_chave_aprovada_vai_ao_cofre_e_ao_motor_em_memoria', async () => {
    const cofre = cofreMemoria()
    const motor = { testarChaveLlm: vi.fn().mockResolvedValue(undefined), definirChaveLlm: vi.fn() }
    await salvarChaveLlm({ cofre, motor }, 'openai', 'gpt-x', 'boa')
    expect(cofre.get(chaveNoCofre('openai'))).toBe('boa')
    expect(motor.definirChaveLlm).toHaveBeenCalledWith('boa', 'openai')
  })

  it('rn08_ao_subir_o_motor_entrega_a_chave_salva_do_provedor', async () => {
    const cofre = cofreMemoria()
    cofre.set(chaveNoCofre('anthropic'), 'salva')
    const motor = { testarChaveLlm: vi.fn(), definirChaveLlm: vi.fn() }
    expect(await entregarChaveSalva({ cofre, motor }, 'anthropic')).toBe(true)
    expect(await entregarChaveSalva({ cofre, motor }, 'gemini')).toBe(false)
    expect(motor.definirChaveLlm).toHaveBeenCalledTimes(1)
  })
})
