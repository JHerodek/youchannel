// @vitest-environment jsdom
// R14-03: os painéis de Contas e do Google Agenda releem o motor (mesma causa do R13-01) e a
// agenda com token revogado pode ser reconectada (FL-04).
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AgendaGoogle, ContaDaRede, YouChannelApi } from '../../src/shared/ipc'
import { SincronizadorDaAgenda } from '../../src/main/conta/sincronizacaoAgenda'
import { EngineHttp } from '../../src/main/engine/http'
import { OAuthError } from '../../src/main/oauth/google'
import { TEXTOS_MAIN } from '../../src/main/textos'
import { AgendaGooglePanel } from '../../src/renderer/src/features/accounts/AgendaGooglePanel'
import { ContasPanel } from '../../src/renderer/src/features/accounts/ContasPanel'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

const CONECTADA: AgendaGoogle = {
  connected: true,
  calendarId: 'agenda',
  name: 'YouChannel',
  sync: 'tudo',
}
const DESCONECTADA: AgendaGoogle = { ...CONECTADA, connected: false, calendarId: null }

const conta = (state: ContaDaRede['state']): ContaDaRede => ({
  id: 1,
  network: 'youtube',
  displayName: 'Canal',
  externalId: 'UC1',
  state,
})

function instalar(api: Partial<Record<keyof YouChannelApi, unknown>>) {
  window.youchannel = {
    statusAgendaGoogle: vi.fn().mockResolvedValue(CONECTADA),
    ...api,
  } as unknown as YouChannelApi
}

const avancar = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const botao = (nome: string) => screen.queryByRole('button', { name: nome })
const botaoDaAgenda = () => botao(TEXTOS.agendaGoogle.conectar)
const botaoDoYoutube = () => botao(TEXTOS.contas.conectar)
const agendaConectada = () => screen.queryByText(TEXTOS.agendaGoogle.conectada('YouChannel'))

beforeEach(() => {
  vi.useFakeTimers()
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'youchannel')
})

/** Falha nos primeiros 200 ms, como o motor na abertura do app. */
function motorDemora<T>(valor: T) {
  const inicio = Date.now()
  return vi.fn(async (): Promise<T> => {
    if (Date.now() - inicio < 200) throw new Error('o motor ainda não está pronto')
    return valor
  })
}

describe('R14-03 (a): Google Agenda relê o motor', () => {
  it('test_r14_03_agenda_conectada_aparece_quando_o_motor_fica_pronto', async () => {
    instalar({ statusAgendaGoogle: motorDemora(CONECTADA) })
    render(<AgendaGooglePanel />)
    await avancar(0)
    expect(botaoDaAgenda()).toBeNull()

    await avancar(3_700)

    expect(agendaConectada()).toBeTruthy()
    expect(botaoDaAgenda()).toBeNull()
  })

  it('test_r14_03_agenda_nao_oferece_conectar_antes_da_primeira_leitura', async () => {
    instalar({ statusAgendaGoogle: vi.fn(() => new Promise<AgendaGoogle>(() => {})) })
    render(<AgendaGooglePanel />)
    await avancar(0)

    expect(botaoDaAgenda()).toBeNull()
    expect(screen.getByText(TEXTOS.agendaGoogle.carregando)).toBeTruthy()
  })

  it('test_r14_03_agenda_falha_mantem_o_estado_e_permite_tentar_de_novo', async () => {
    const ler = vi.fn().mockResolvedValue(CONECTADA)
    instalar({ statusAgendaGoogle: ler })
    render(<AgendaGooglePanel />)
    await avancar(0)
    ler.mockRejectedValue(new Error('motor'))
    await avancar(10_000)
    expect(screen.getByRole('alert').textContent).toBe(TEXTOS.agendaGoogle.erroLer)
    expect(agendaConectada()).toBeTruthy()

    ler.mockResolvedValue(DESCONECTADA)
    // O seletor de sincronização já leu, então só o painel oferece "Tentar de novo".
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.tentarDeNovo }))
    await avancar(0)

    expect(botaoDaAgenda()).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('test_r14_03_agenda_muda_sozinha_sem_foco', async () => {
    const ler = vi.fn().mockResolvedValue(DESCONECTADA)
    instalar({ statusAgendaGoogle: ler })
    render(<AgendaGooglePanel />)
    await avancar(0)
    ler.mockResolvedValue(CONECTADA)

    await avancar(10_000)

    expect(agendaConectada()).toBeTruthy()
  })

  it('test_r14_03_agenda_leitura_em_andamento_nao_desfaz_a_conexao', async () => {
    const ler = vi.fn().mockResolvedValue(DESCONECTADA)
    instalar({
      statusAgendaGoogle: ler,
      conectarAgendaGoogle: vi.fn().mockResolvedValue(CONECTADA),
    })
    render(<AgendaGooglePanel />)
    await avancar(0)
    let responder: (valor: AgendaGoogle) => void = () => {}
    ler.mockReturnValueOnce(new Promise((resolve) => (responder = resolve)))
    ler.mockResolvedValue(CONECTADA)
    fireEvent.focus(window)

    fireEvent.click(botaoDaAgenda()!)
    await avancar(0)
    await act(async () => responder(DESCONECTADA))

    expect(agendaConectada()).toBeTruthy()
  })
})

describe('R14-03 (b): Contas relê o motor', () => {
  it('test_r14_03_contas_releem_ao_voltar_o_foco', async () => {
    const ler = vi.fn().mockResolvedValue([conta('conectada')])
    instalar({ listarContas: ler })
    render(<ContasPanel />)
    await avancar(0)
    ler.mockResolvedValue([conta('requer_acao')])

    fireEvent.focus(window)
    await avancar(0)

    expect(screen.getByRole('listitem').textContent).toContain(TEXTOS.contas.precisaDeAcao)
  })

  it('test_r14_03_contas_releem_periodicamente', async () => {
    const ler = vi.fn().mockResolvedValue([conta('conectada')])
    instalar({ listarContas: ler })
    render(<ContasPanel />)
    await avancar(0)
    ler.mockResolvedValue([conta('requer_acao')])

    await avancar(7_000)

    expect(screen.getByRole('listitem').textContent).toContain(TEXTOS.contas.precisaDeAcao)
  })

  it('test_r14_03_contas_nao_oferecem_conectar_antes_da_primeira_leitura', async () => {
    instalar({ listarContas: motorDemora([conta('conectada')]) })
    render(<ContasPanel />)
    expect(screen.getByText(TEXTOS.contas.carregando)).toBeTruthy()
    await avancar(0)
    expect(botaoDoYoutube()).toBeNull()

    await avancar(3_700)

    expect(screen.getByRole('listitem').textContent).toContain('Canal')
    expect(botaoDoYoutube()).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('test_r14_03_contas_falha_mantem_a_lista_e_permite_tentar_de_novo', async () => {
    const ler = vi.fn().mockResolvedValue([conta('conectada')])
    instalar({ listarContas: ler })
    render(<ContasPanel />)
    await avancar(0)
    ler.mockRejectedValue(new Error('motor'))
    await avancar(10_000)
    expect(screen.getByRole('alert').textContent).toBe(TEXTOS.contas.erroLista)
    expect(screen.getByRole('listitem').textContent).toContain('Canal')

    ler.mockResolvedValue([])
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.tentarDeNovo }))
    await avancar(0)

    expect(screen.getByText(TEXTOS.contas.nenhuma)).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('test_r14_03_contas_leitura_em_andamento_nao_traz_de_volta_a_desconectada', async () => {
    const ler = vi.fn().mockResolvedValue([conta('conectada')])
    instalar({ listarContas: ler, desconectarConta: vi.fn().mockResolvedValue(undefined) })
    render(<ContasPanel />)
    await avancar(0)
    let responder: (valor: ContaDaRede[]) => void = () => {}
    ler.mockReturnValueOnce(new Promise((resolve) => (responder = resolve)))
    ler.mockResolvedValue([])
    fireEvent.focus(window)

    fireEvent.click(screen.getByRole('button', { name: TEXTOS.contas.desconectar }))
    await avancar(0)
    await act(async () => responder([conta('conectada')]))

    expect(screen.queryByRole('listitem')).toBeNull()
  })
})

describe('R14-03 (c): agenda com token revogado', () => {
  it('test_r14_03_painel_oferece_reconectar_e_volta_a_conectada', async () => {
    const conectar = vi.fn().mockResolvedValue(CONECTADA)
    const ler = vi.fn().mockResolvedValue({ ...CONECTADA, requiresAction: true })
    instalar({ statusAgendaGoogle: ler, conectarAgendaGoogle: conectar })
    render(<AgendaGooglePanel />)
    await avancar(0)
    expect(screen.getByText(TEXTOS.agendaGoogle.requerAcao)).toBeTruthy()
    expect(agendaConectada()).toBeNull()

    ler.mockResolvedValue(CONECTADA)
    fireEvent.click(screen.getByRole('button', { name: TEXTOS.agendaGoogle.reconectar }))
    await avancar(0)

    expect(conectar).toHaveBeenCalledTimes(1)
    expect(agendaConectada()).toBeTruthy()
    expect(botao(TEXTOS.agendaGoogle.reconectar)).toBeNull()
  })

  function sincronizador(erro: Error) {
    const marcar = vi.fn(async () => undefined)
    const notificar = vi.fn()
    const sincronizar = new SincronizadorDaAgenda({
      oauth: { getAccessToken: () => Promise.reject(erro) },
      motor: () => ({
        statusAgendaGoogle: async () => CONECTADA,
        sincronizarAgendaGoogle: vi.fn(),
        marcarAgendaRequerAcao: marcar,
      }),
      registrar: vi.fn(),
      notificar,
    })
    return { sincronizar, marcar, notificar }
  }

  it('test_r14_03_token_revogado_marca_requer_acao_e_aponta_o_botao', async () => {
    const { sincronizar, marcar, notificar } = sincronizador(new OAuthError('revogado', 'expirado'))

    await sincronizar.ciclo()

    expect(marcar).toHaveBeenCalledTimes(1)
    expect(notificar).toHaveBeenCalledWith({
      titulo: TEXTOS_MAIN.agendaGoogle.tituloTokenPerdido,
      mensagem: TEXTOS_MAIN.agendaGoogle.mensagemTokenPerdido,
    })
    expect(TEXTOS_MAIN.agendaGoogle.mensagemTokenPerdido).toContain(TEXTOS.agendaGoogle.reconectar)
  })

  it('test_r14_03_falha_passageira_nao_marca_requer_acao', async () => {
    const { sincronizar, marcar } = sincronizador(new OAuthError('rede', 'troca_falhou'))

    await sincronizar.ciclo()

    expect(marcar).not.toHaveBeenCalled()
  })

  it('test_r14_03_cliente_do_motor_marca_e_le_requer_acao', async () => {
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        connected: true,
        calendar_id: 'agenda',
        name: 'YouChannel',
        sync: 'tudo',
        requires_action: true,
      }),
    })
    const motor = new EngineHttp({ baseUrl: 'http://127.0.0.1:1', token: 'token', fetch })

    await motor.marcarAgendaRequerAcao()
    const agenda = await motor.statusAgendaGoogle()

    expect(String(fetch.mock.calls[0]![0])).toContain('/api/v1/calendario/requer-acao')
    expect(agenda.requiresAction).toBe(true)
  })
})
