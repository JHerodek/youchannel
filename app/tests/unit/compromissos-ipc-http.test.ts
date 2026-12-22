import { describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { type IpcMainLike, registerAppointmentHandlers } from '../../src/main/ipc'
import { IPC_CHANNELS, validaIdDoCompromisso, validaNovoCompromisso } from '../../src/shared/ipc'

const novoValido = {
  kind: 'reuniao',
  title: '  Reunião com parceiro  ',
  allDay: false,
  startsAt: '2026-12-16T12:00:00.000Z',
  endsAt: '2026-12-16T13:00:00.000Z',
  location: ' Sala 2 ',
  link: '',
  notes: null,
  reminderMinutes: 30,
}

function respostaJson(corpo: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => corpo }
}

describe('validação de compromissos (RF-30)', () => {
  it('rf30_valida_e_normaliza_o_compromisso', () => {
    expect(validaNovoCompromisso([novoValido])).toEqual({
      kind: 'reuniao',
      title: 'Reunião com parceiro',
      allDay: false,
      startsAt: '2026-12-16T12:00:00.000Z',
      endsAt: '2026-12-16T13:00:00.000Z',
      location: 'Sala 2',
      link: null,
      notes: null,
      reminderMinutes: 30,
    })
  })

  it.each([
    ['sem argumento', []],
    ['argumento não-objeto', ['x']],
    ['tipo desconhecido', [{ ...novoValido, kind: 'festa' }]],
    ['título vazio', [{ ...novoValido, title: '   ' }]],
    ['título longo', [{ ...novoValido, title: 'x'.repeat(201) }]],
    ['dia inteiro não booleano', [{ ...novoValido, allDay: 'sim' }]],
    ['datas ausentes', [{ ...novoValido, startsAt: 1 }]],
    ['fim antes do início', [{ ...novoValido, endsAt: '2026-12-16T11:00:00.000Z' }]],
    ['data inválida', [{ ...novoValido, endsAt: 'nao-e-data' }]],
    ['lembrete negativo', [{ ...novoValido, reminderMinutes: -5 }]],
  ])('rf30_rejeita_entrada_invalida: %s', (_nome, args) => {
    expect(() => validaNovoCompromisso(args as unknown[])).toThrow()
  })

  it('rf30_valida_o_id_do_compromisso', () => {
    expect(validaIdDoCompromisso([7])).toBe(7)
    expect(() => validaIdDoCompromisso([])).toThrow()
    expect(() => validaIdDoCompromisso(['7'])).toThrow()
  })
})

describe('canais de compromissos no main (RF-30)', () => {
  it('rf30_registra_canais_e_valida_antes_de_chamar_o_motor', async () => {
    const canais = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
    const ipc: IpcMainLike = {
      handle: (canal, ouvinte) => {
        canais.set(canal, ouvinte)
      },
    }
    const handlers = {
      listar: vi.fn(async () => ({ items: [] })),
      criar: vi.fn(async () => ({ id: 1 }) as never),
      atualizar: vi.fn(async () => ({ id: 1 }) as never),
      cancelar: vi.fn(async () => ({ id: 2 }) as never),
      lembretes: vi.fn(async () => ({ items: [] })),
    }
    registerAppointmentHandlers(ipc, handlers)

    await canais.get(IPC_CHANNELS.listarCompromissos)?.({})
    expect(handlers.listar).toHaveBeenCalledOnce()

    await canais.get(IPC_CHANNELS.criarCompromisso)?.({}, novoValido)
    expect(handlers.criar).toHaveBeenCalledWith(
      expect.objectContaining({ title: 'Reunião com parceiro' }),
    )

    await canais.get(IPC_CHANNELS.cancelarCompromisso)?.({}, 2)
    expect(handlers.cancelar).toHaveBeenCalledWith(2)

    await canais.get(IPC_CHANNELS.lembretesVencidos)?.({})
    expect(handlers.lembretes).toHaveBeenCalledOnce()

    expect(() => canais.get(IPC_CHANNELS.cancelarCompromisso)?.({}, 'x')).toThrow()
    expect(handlers.cancelar).toHaveBeenCalledOnce()
  })
})

describe('cliente HTTP do motor: compromissos (RF-30)', () => {
  const compromissoJson = {
    id: 5,
    kind: 'prazo',
    title: 'Entrega',
    all_day: true,
    starts_at: '2026-12-16T03:00:00Z',
    ends_at: '2026-12-17T03:00:00Z',
    location: null,
    link: null,
    notes: null,
    reminder_minutes: null,
    state: 'ativo',
  }

  it('rf30_lista_e_traduz_compromissos', async () => {
    const fetch = vi.fn().mockResolvedValue(respostaJson({ items: [compromissoJson] }))
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch })
    const lista = await motor.listarCompromissos()
    expect(lista.items[0]).toMatchObject({ id: 5, allDay: true, startsAt: '2026-12-16T03:00:00Z' })
    expect(fetch.mock.calls[0][0]).toBe('http://127.0.0.1:8765/api/v1/appointments')
  })

  it('rf30_cria_envia_corpo_em_snake_case', async () => {
    const fetch = vi.fn().mockResolvedValue(respostaJson(compromissoJson, 201))
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch })
    const criado = await motor.criarCompromisso({
      kind: 'prazo',
      title: 'Entrega',
      allDay: true,
      startsAt: '2026-12-16T03:00:00Z',
      endsAt: '2026-12-17T03:00:00Z',
      location: null,
      link: null,
      notes: null,
      reminderMinutes: null,
    })
    expect(criado.allDay).toBe(true)
    const [, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(JSON.parse(init.body as string)).toMatchObject({ all_day: true, reminder_minutes: null })
  })

  it('rf30_cancela_e_consulta_lembretes_vencidos', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(respostaJson({ ...compromissoJson, state: 'cancelado' }))
      .mockResolvedValueOnce(
        respostaJson({
          items: [{ id: 5, kind: 'prazo', title: 'Entrega', starts_at: 'a', ends_at: 'b' }],
        }),
      )
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch })
    expect((await motor.cancelarCompromisso(5)).state).toBe('cancelado')
    expect(fetch.mock.calls[0][0]).toBe('http://127.0.0.1:8765/api/v1/appointments/5/cancelar')
    const lembretes = await motor.lembretesVencidos()
    expect(lembretes.items[0]).toMatchObject({ id: 5, startsAt: 'a' })
  })
})
