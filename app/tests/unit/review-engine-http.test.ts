import { describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'

const itemJson = {
  id: 7,
  source_path: 'C:/v/aula.mp4',
  state: 'transcrito',
  duration_ms: 2000,
  approved_at: null,
  scheduled_for: null,
}
const revisaoJson = {
  item: itemJson,
  transcript: { language: 'pt', text: 'oi' },
  metadata: [
    {
      network: 'youtube',
      title: 'T',
      description: 'D',
      hashtags: [],
      tags: [],
      adjusted: false,
      limits: {
        title_max: 100,
        description_max: 5000,
        tags_total_max: 500,
        tag_max: 30,
        forbidden_chars: '<>',
        hashtags_max: 30,
        mentions_max: 20,
        description_utf16: false,
      },
    },
  ],
}

function http(resposta: unknown = revisaoJson, status = 200) {
  const fetch = vi
    .fn()
    .mockImplementation(async () => new Response(JSON.stringify(resposta), { status }))
  const cliente = new EngineHttp({ baseUrl: 'http://127.0.0.1:9', token: 'tok', fetch })
  return { cliente, fetch }
}

describe('RF-05: cliente do main para as rotas de revisão', () => {
  it('fc2_t07_422_leva_o_motivo_do_motor_na_mensagem', async () => {
    const { cliente } = http({ detail: 'hashtags: reduzidas a 30' }, 422)
    await expect(
      cliente.editarMetadados(7, 'instagram', {
        title: 'T',
        description: 'D',
        hashtags: [],
        tags: [],
      }),
    ).rejects.toMatchObject({
      status: 422,
      message: 'o motor respondeu HTTP 422: hashtags: reduzidas a 30',
    })
  })

  it('fc2_t05_le_o_proximo_pico_da_rede', async () => {
    const { cliente, fetch } = http({
      rede: 'youtube',
      fuso: 'America/Sao_Paulo',
      momento_utc: '2026-12-22T22:00:00Z',
    })
    const pico = await cliente.lerProximoPico('youtube')
    expect(fetch.mock.calls[0]?.[0]).toBe('http://127.0.0.1:9/api/v1/peaks/youtube/proximo')
    expect(pico).toEqual({
      rede: 'youtube',
      fuso: 'America/Sao_Paulo',
      momentoUtc: '2026-12-22T22:00:00Z',
    })
  })

  it('rf05_le_revisao_convertendo_para_camel_case', async () => {
    const { cliente, fetch } = http()
    const revisao = await cliente.lerRevisao(7)
    expect(fetch.mock.calls[0]?.[0]).toBe('http://127.0.0.1:9/api/v1/videos/7/revisao')
    expect(revisao.item.sourcePath).toBe('C:/v/aula.mp4')
    expect(revisao.metadata[0]?.limits?.titleMax).toBe(100)
    expect(revisao.metadata[0]?.limits?.hashtagsMax).toBe(30)
    expect(revisao.metadata[0]?.limits?.descriptionUtf16).toBe(false)
  })

  it('rf05_edita_metadados_com_PUT_e_corpo_snake_case_do_motor', async () => {
    const { cliente, fetch } = http()
    await cliente.editarMetadados(7, 'youtube', {
      title: 'Novo',
      description: 'D',
      hashtags: ['#a'],
      tags: ['b'],
    })
    const [url, init] = fetch.mock.calls[0] ?? []
    expect(url).toBe('http://127.0.0.1:9/api/v1/videos/7/metadados/youtube')
    expect((init as RequestInit).method).toBe('PUT')
    expect(JSON.parse(String((init as RequestInit).body))).toEqual({
      title: 'Novo',
      description: 'D',
      hashtags: ['#a'],
      tags: ['b'],
    })
  })

  it('rn03_aprova_so_com_o_horario_enviado_e_descarta_por_post', async () => {
    const { cliente, fetch } = http()
    await cliente.aprovarRevisao(7, '2026-12-20T10:30:00Z')
    expect(JSON.parse(String((fetch.mock.calls[0]?.[1] as RequestInit).body))).toEqual({
      scheduled_for: '2026-12-20T10:30:00Z',
    })
    await cliente.descartarRevisao(7)
    expect((fetch.mock.calls[1]?.[1] as RequestInit).method).toBe('POST')
    expect(fetch.mock.calls[1]?.[0]).toBe('http://127.0.0.1:9/api/v1/videos/7/descartar')
  })

  it('fc4_t06_agenda_as_redes_que_faltam_por_post', async () => {
    const { cliente, fetch } = http()
    await cliente.agendarRedesFaltantes(7, '2026-12-20T10:30:00Z')
    expect(fetch.mock.calls[0]?.[0]).toBe(
      'http://127.0.0.1:9/api/v1/videos/7/agendar-redes-faltantes',
    )
    expect(JSON.parse(String((fetch.mock.calls[0]?.[1] as RequestInit).body))).toEqual({
      scheduled_for: '2026-12-20T10:30:00Z',
    })
  })

  it('lista vídeos da biblioteca para a tela escolher', async () => {
    const { cliente } = http({ items: [itemJson], total: 1, limit: 200, offset: 0 })
    const lista = await cliente.listarVideos()
    expect(lista.items[0]).toEqual({
      id: 7,
      sourcePath: 'C:/v/aula.mp4',
      state: 'transcrito',
      durationMs: 2000,
      scheduledFor: null,
    })
  })

  it('rf05_erro_do_motor_vira_excecao_sem_corpo', async () => {
    const { cliente } = http({ detail: 'x' }, 422)
    await expect(
      cliente.editarMetadados(7, 'youtube', {
        title: 'a',
        description: '',
        hashtags: [],
        tags: [],
      }),
    ).rejects.toThrow(/HTTP 422/)
  })
})
