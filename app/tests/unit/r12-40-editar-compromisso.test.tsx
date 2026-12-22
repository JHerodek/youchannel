// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EngineHttp } from '../../src/main/engine/http'
import { type IpcMainLike, registerAppointmentHandlers } from '../../src/main/ipc'
import { CompromissoForm } from '../../src/renderer/src/features/appointments/CompromissoForm'
import { CalendarioPage } from '../../src/renderer/src/features/calendar/CalendarioPage'
import { TEXTOS } from '../../src/renderer/src/lib/strings'
import { type Compromisso, IPC_CHANNELS, type YouChannelApi } from '../../src/shared/ipc'

const dados = {
  kind: 'gravacao' as const,
  title: 'Gravar episódio',
  allDay: false,
  startsAt: '2026-12-16T12:00:00.000Z',
  endsAt: '2026-12-16T13:00:00.000Z',
  location: 'Estúdio',
  link: 'https://example.com/a',
  notes: 'Levar microfone',
  reminderMinutes: 30,
}
const existente: Compromisso = { id: 7, state: 'ativo', ...dados }

function instalarApi(api: Record<string, unknown>): void {
  ;(window as unknown as { youchannel: Partial<YouChannelApi> }).youchannel =
    api as Partial<YouChannelApi>
}

function campo(rotulo: string): HTMLInputElement {
  return screen.getByLabelText(rotulo) as HTMLInputElement
}

function renderizaEdicao(compromisso: Compromisso, onSalvo = vi.fn()) {
  render(
    <CompromissoForm
      dia="2026-12-16"
      fuso="America/Sao_Paulo"
      compromisso={compromisso}
      onSalvo={onSalvo}
      onFechar={vi.fn()}
    />,
  )
  return onSalvo
}

const salvar = () =>
  fireEvent.click(screen.getByRole('button', { name: TEXTOS.compromissos.salvar }))

describe('R12-40: editar compromisso (RF-30)', () => {
  afterEach(() => {
    cleanup()
    delete (window as unknown as { youchannel?: unknown }).youchannel
  })

  it('rf30_canal_appointments_update_valida_antes_de_chamar_o_motor', async () => {
    expect(IPC_CHANNELS.atualizarCompromisso).toBe('appointments:update')
    const canais = new Map<string, (event: unknown, ...args: unknown[]) => unknown>()
    const ipc: IpcMainLike = { handle: (canal, ouvinte) => void canais.set(canal, ouvinte) }
    const atualizar = vi.fn(async () => existente)
    registerAppointmentHandlers(ipc, {
      listar: vi.fn(),
      criar: vi.fn(),
      atualizar,
      cancelar: vi.fn(),
      lembretes: vi.fn(),
    })
    const canal = canais.get('appointments:update')!

    await canal({}, 7, { ...dados, title: '  Novo título ' })
    expect(atualizar).toHaveBeenCalledWith(7, { ...dados, title: 'Novo título' })

    expect(() => canal({}, 'x', dados)).toThrow()
    expect(() => canal({}, 7)).toThrow()
    expect(() => canal({}, 7, { ...dados, endsAt: dados.startsAt })).toThrow()
    expect(atualizar).toHaveBeenCalledOnce()
  })

  it('rf30_cliente_http_chama_put_appointments_id', async () => {
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ id: 7, kind: 'gravacao', title: 'X', all_day: false, state: 'ativo' }),
    })
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:8765', token: 't', fetch })
    await motor.atualizarCompromisso(7, dados)
    const [url, init] = fetch.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://127.0.0.1:8765/api/v1/appointments/7')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(init.body as string)).toMatchObject({
      starts_at: dados.startsAt,
      ends_at: dados.endsAt,
      reminder_minutes: 30,
    })
  })

  it('rf30_formulario_em_edicao_abre_preenchido_e_envia_o_id', async () => {
    const atualizar = vi.fn().mockResolvedValue(existente)
    const criar = vi.fn()
    instalarApi({ atualizarCompromisso: atualizar, criarCompromisso: criar })
    const onSalvo = renderizaEdicao(existente)

    expect(campo(TEXTOS.compromissos.campoTitulo).value).toBe('Gravar episódio')
    expect(campo(TEXTOS.compromissos.data).value).toBe('2026-12-16')
    expect(campo(TEXTOS.compromissos.inicio).value).toBe('09:00')
    expect(campo(TEXTOS.compromissos.fim).value).toBe('10:00')
    expect(campo(TEXTOS.compromissos.local).value).toBe('Estúdio')
    expect(campo(TEXTOS.compromissos.lembrete).value).toBe('30')

    fireEvent.change(campo(TEXTOS.compromissos.data), { target: { value: '2026-12-18' } })
    fireEvent.change(campo(TEXTOS.compromissos.inicio), { target: { value: '14:00' } })
    fireEvent.change(campo(TEXTOS.compromissos.fim), { target: { value: '15:00' } })
    salvar()

    await waitFor(() => expect(onSalvo).toHaveBeenCalledWith(existente))
    expect(atualizar).toHaveBeenCalledWith(7, {
      ...dados,
      startsAt: '2026-12-18T17:00:00.000Z',
      endsAt: '2026-12-18T18:00:00.000Z',
    })
    expect(criar).not.toHaveBeenCalled()
  })

  it.each([
    ['dia inteiro de vários dias', true, '2026-12-16T03:00:00.000Z', '2026-12-19T03:00:00.000Z'],
    ['horário que vira a noite', false, '2026-12-17T02:00:00.000Z', '2026-12-17T04:00:00.000Z'],
  ])('rf30_editar_so_o_titulo_preserva_as_datas: %s', async (_n, allDay, startsAt, endsAt) => {
    const atualizar = vi.fn().mockResolvedValue(existente)
    instalarApi({ atualizarCompromisso: atualizar })
    renderizaEdicao({ ...existente, allDay, startsAt, endsAt, reminderMinutes: 45 })
    fireEvent.change(campo(TEXTOS.compromissos.campoTitulo), { target: { value: 'Outro' } })
    salvar()
    await waitFor(() => expect(atualizar).toHaveBeenCalled())
    expect(atualizar.mock.calls[0][1]).toMatchObject({
      title: 'Outro',
      allDay,
      startsAt,
      endsAt,
      reminderMinutes: 45,
    })
  })

  it('rf30_edicao_mostra_o_erro_de_salvar', async () => {
    instalarApi({ atualizarCompromisso: vi.fn().mockRejectedValue(new Error('409')) })
    renderizaEdicao(existente)
    salvar()
    expect((await screen.findByRole('alert')).textContent).toBe(TEXTOS.compromissos.erroSalvar)
  })

  it('rf30_calendario_edita_o_compromisso_sem_criar_outro', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-16T12:00:00Z') })
    const atualizar = vi.fn().mockResolvedValue({ ...existente, title: 'Novo nome' })
    const criar = vi.fn()
    instalarApi({
      lerConfiguracoes: vi.fn().mockResolvedValue({ values: { timezone: 'America/Sao_Paulo' } }),
      listarPublicacoes: vi.fn().mockResolvedValue({ items: [] }),
      listarCompromissos: vi.fn().mockResolvedValue({ items: [existente] }),
      atualizarCompromisso: atualizar,
      criarCompromisso: criar,
    })
    try {
      render(<CalendarioPage />)
      fireEvent.click(
        await screen.findByRole('button', {
          name: TEXTOS.compromissos.editarItem('Gravar episódio'),
        }),
      )
      fireEvent.change(campo(TEXTOS.compromissos.campoTitulo), { target: { value: 'Novo nome' } })
      salvar()
      await screen.findByRole('button', { name: TEXTOS.compromissos.editarItem('Novo nome') })
      expect(atualizar).toHaveBeenCalledWith(7, expect.objectContaining({ title: 'Novo nome' }))
      expect(criar).not.toHaveBeenCalled()
      expect(document.querySelectorAll('[data-compromisso]')).toHaveLength(1)
    } finally {
      vi.useRealTimers()
    }
  })
})
