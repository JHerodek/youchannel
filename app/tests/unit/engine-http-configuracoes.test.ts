import { describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'

function http(resposta: () => Response) {
  const fetch = vi.fn().mockImplementation(async () => resposta())
  return { cliente: new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 'tok', fetch }), fetch }
}

const json =
  (corpo: unknown, status = 200) =>
  () =>
    new Response(JSON.stringify(corpo), { status })

describe('RF-22 e RN-08: cliente do main para Configurações e contas', () => {
  it('rf22_grava_so_as_mudancas_enviadas', async () => {
    const { cliente, fetch } = http(json({ values: { timezone: 'Europe/Lisbon' } }))
    await cliente.gravarConfiguracoes({ timezone: 'Europe/Lisbon' })
    const [url, init] = fetch.mock.calls[0] ?? []
    expect(url).toBe('http://127.0.0.1:9/api/v1/settings')
    expect((init as RequestInit).method).toBe('PUT')
    expect(JSON.parse(String((init as RequestInit).body))).toEqual({ timezone: 'Europe/Lisbon' })
  })

  it('rn08_chave_do_llm_vai_no_corpo_e_o_teste_nao_grava', async () => {
    const { cliente, fetch } = http(json({ ok: true }))
    await cliente.testarChaveLlm('anthropic', null, 'chave-x')
    expect(fetch.mock.calls[0]?.[0]).toBe('http://127.0.0.1:9/api/v1/settings/llm-key/teste')
    expect(JSON.parse(String((fetch.mock.calls[0]?.[1] as RequestInit).body))).toEqual({
      api_key: 'chave-x',
      provider: 'anthropic',
      model: null,
    })
  })

  it('rf22_download_do_modelo_envia_consentimento_e_devolve_o_job', async () => {
    const { cliente, fetch } = http(json({ job_id: 7 }, 202))
    expect(await cliente.baixarModeloTranscricao('base')).toEqual({ jobId: 7 })
    expect(JSON.parse(String((fetch.mock.calls[0]?.[1] as RequestInit).body))).toEqual({
      model: 'base',
      consent: true,
    })
  })

  it('rf07_lista_contas_e_desconecta_com_resposta_204_sem_corpo', async () => {
    const lista = http(
      json({
        items: [
          { id: 2, network: 'youtube', display_name: 'C', external_id: 'UC', state: 'conectada' },
        ],
      }),
    )
    expect(await lista.cliente.listarContas()).toEqual([
      { id: 2, network: 'youtube', displayName: 'C', externalId: 'UC', state: 'conectada' },
    ])
    const apagada = http(() => new Response(null, { status: 204 }))
    await expect(apagada.cliente.desconectarConta(2)).resolves.toBeUndefined()
    expect(apagada.fetch.mock.calls[0]?.[0]).toBe('http://127.0.0.1:9/api/v1/accounts/2')
  })

  it('fc1_t01_empurra_o_token_da_conta_ao_motor', async () => {
    const r = http(() => new Response(null, { status: 204 }))
    await r.cliente.definirTokenDaConta(3, 'tok', '2026-12-21T12:00:50.000Z')
    const [url, init] = r.fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://127.0.0.1:9/api/v1/accounts/3/token')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(String(init.body))).toEqual({
      access_token: 'tok',
      expira_em: '2026-12-21T12:00:50.000Z',
    })
  })
})
