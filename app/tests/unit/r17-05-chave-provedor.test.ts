import { describe, expect, it, vi } from 'vitest'
import {
  chaveNoCofre,
  entregarChaveSalva,
  reentregarAoTrocarProvedor,
  salvarChaveLlm,
} from '../../src/main/configuracao/chaveLlm'
import { EngineHttp } from '../../src/main/engine/http'

function deps() {
  const dados = new Map<string, string>([
    [chaveNoCofre('anthropic'), 'chave-a'],
    [chaveNoCofre('openai'), 'chave-o'],
  ])
  return {
    cofre: {
      get: (chave: string) => dados.get(chave),
      set: (chave: string, valor: string) => void dados.set(chave, valor),
    },
    motor: { testarChaveLlm: vi.fn(), definirChaveLlm: vi.fn() },
  }
}

describe('R17-05: chave do LLM por provedor', () => {
  it('r17_05_trocar_o_provedor_reentrega_a_chave_dele', async () => {
    const d = deps()
    await reentregarAoTrocarProvedor(d, { llm_provider: 'openai' })
    expect(d.motor.definirChaveLlm).toHaveBeenCalledExactlyOnceWith('chave-o', 'openai')
  })

  it('r17_05_sem_chave_do_provedor_novo_ou_sem_troca_nada_e_entregue', async () => {
    const d = deps()
    await reentregarAoTrocarProvedor(d, { llm_provider: 'gemini' })
    await reentregarAoTrocarProvedor(d, { llm_model: 'x' })
    expect(d.motor.definirChaveLlm).not.toHaveBeenCalled()
  })

  it('r17_05_o_motor_recebe_o_provedor_junto_da_chave', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    const http = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 't', fetch })
    await http.definirChaveLlm('chave-o', 'openai')
    expect(JSON.parse(String((fetch.mock.calls[0]?.[1] as RequestInit).body))).toEqual({
      api_key: 'chave-o',
      provider: 'openai',
    })
  })

  it('r17_05_testar_com_um_provedor_entrega_a_chave_marcada_com_ele', async () => {
    const d = deps()
    await salvarChaveLlm(d, 'gemini', 'm', 'nova')
    await entregarChaveSalva(d, 'anthropic')
    expect(d.motor.definirChaveLlm.mock.calls).toEqual([
      ['nova', 'gemini'],
      ['chave-a', 'anthropic'],
    ])
  })
})
