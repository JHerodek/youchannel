import { describe, expect, it, vi } from 'vitest'
import { avisosDasMudancas, mensagemDoAviso } from '../../src/main/notifications/avisos'
import { MonitorDePublicacoes } from '../../src/main/notifications/monitor'
import type { PublicacaoResumo } from '../../src/shared/ipc'

function publicacao(id: number, state: string, network = 'youtube'): PublicacaoResumo {
  return {
    id,
    itemId: 1,
    itemName: 'palestra.mp4',
    accountId: 1,
    accountName: 'Conta de teste',
    network,
    state,
    scheduledFor: null,
    externalId: null,
    url: null,
  }
}

describe('rf16_notifica_falha: avisos de publicação', () => {
  it('rf16_notifica_falha: falha definitiva gera aviso com item e rede', () => {
    const vistos = new Map([[7, 'publicando']])

    const { avisos } = avisosDasMudancas(vistos, [publicacao(7, 'falhou', 'instagram')])

    expect(avisos).toEqual([
      { tipo: 'falha', publicacaoId: 7, itemName: 'palestra.mp4', network: 'instagram' },
    ])
    expect(mensagemDoAviso(avisos[0]!)).toEqual({
      title: 'Falha na publicação',
      body: 'palestra.mp4 não foi publicado no Instagram. Abra a Lista de publicações para ver o motivo.',
    })
  })

  it('rf16_notifica_falha: publicação vista pela primeira vez não gera aviso', () => {
    const { avisos, estados } = avisosDasMudancas(new Map(), [publicacao(7, 'falhou')])

    expect(avisos).toEqual([])
    expect(estados.get(7)).toBe('falhou')
  })

  it('rn07_atraso_na_primeira_leitura_avisa: atrasada vista pela primeira vez gera aviso, uma vez só', () => {
    const primeira = avisosDasMudancas(new Map(), [publicacao(9, 'atrasado')])

    expect(primeira.avisos).toEqual([
      { tipo: 'atrasada', publicacaoId: 9, itemName: 'palestra.mp4', network: 'youtube' },
    ])
    const segunda = avisosDasMudancas(primeira.estados, [publicacao(9, 'atrasado')])
    expect(segunda.avisos).toEqual([])
  })

  it('rf16_notifica_falha: concluída e atrasada também avisam; estado sem aviso não avisa', () => {
    const vistos = new Map([
      [1, 'publicando'],
      [2, 'agendado'],
      [3, 'agendado'],
    ])

    const { avisos } = avisosDasMudancas(vistos, [
      publicacao(1, 'publicado'),
      publicacao(2, 'atrasado', 'tiktok'),
      publicacao(3, 'aguardando_quota'),
    ])

    expect(avisos.map((a) => a.tipo)).toEqual(['concluida', 'atrasada'])
    expect(mensagemDoAviso(avisos[1]!).body).toContain('para o TikTok')
  })

  it('rf16_notifica_falha: o mesmo estado nunca avisa duas vezes', () => {
    const vistos = new Map([[7, 'falhou']])

    const { avisos } = avisosDasMudancas(vistos, [publicacao(7, 'falhou')])

    expect(avisos).toEqual([])
  })

  it('rf16_notifica_falha: o monitor avisa uma vez na transição e registra falha da consulta', async () => {
    let estadoDoMotor = 'agendado'
    const listar = vi.fn(async () => {
      if (estadoDoMotor === 'motor') throw new Error('o motor ainda não está pronto')
      return [publicacao(7, estadoDoMotor)]
    })
    const notificar = vi.fn()
    const registrar = vi.fn()
    const monitor = new MonitorDePublicacoes({ listar, notificar, registrar })

    await monitor.verificar()
    estadoDoMotor = 'falhou'
    await monitor.verificar()
    await monitor.verificar()
    estadoDoMotor = 'motor'
    await monitor.verificar()

    expect(notificar).toHaveBeenCalledTimes(1)
    expect(notificar.mock.calls[0]?.[0]).toMatchObject({ tipo: 'falha', publicacaoId: 7 })
    expect(registrar).toHaveBeenCalledWith(
      'Não foi possível consultar as publicações: o motor ainda não está pronto',
    )
  })

  it('rf16_notifica_falha: o monitor não sobrepõe duas consultas', async () => {
    let liberar: () => void = () => {}
    const listar = vi.fn(
      () =>
        new Promise<readonly PublicacaoResumo[]>((resolver) => {
          liberar = () => resolver([])
        }),
    )
    const monitor = new MonitorDePublicacoes({ listar, notificar: vi.fn(), registrar: vi.fn() })

    const primeira = monitor.verificar()
    await monitor.verificar()
    liberar()
    await primeira

    expect(listar).toHaveBeenCalledTimes(1)
  })
})

describe('fc4_t05_requer_acao: conta desconectada (R4-A4, D4-1)', () => {
  it('fc4_t05_requer_acao: a transição para requer_acao avisa para reconectar a conta', () => {
    const { avisos } = avisosDasMudancas(new Map([[4, 'agendado']]), [
      publicacao(4, 'requer_acao', 'tiktok'),
    ])

    expect(avisos).toEqual([
      { tipo: 'requer_acao', publicacaoId: 4, itemName: 'palestra.mp4', network: 'tiktok' },
    ])
    expect(mensagemDoAviso(avisos[0]!)).toEqual({
      title: 'Publicação precisa da sua ação',
      body: 'palestra.mp4 não foi publicado no TikTok porque a conta foi desconectada. Reconecte a conta em Contas e remarque a publicação.',
    })
  })
})

describe('r11-6: TikTok publica como "Só eu"', () => {
  it('r11-6-aviso: a notificação de publicado no TikTok cita "Só eu"', () => {
    const aviso = {
      tipo: 'concluida' as const,
      publicacaoId: 1,
      itemName: 'palestra.mp4',
      network: 'tiktok',
    }

    expect(mensagemDoAviso(aviso).body).toBe(
      "palestra.mp4 foi publicado no TikTok como 'Só eu' (privado).",
    )
    expect(mensagemDoAviso({ ...aviso, network: 'youtube' }).body).toBe(
      'palestra.mp4 foi publicado no YouTube.',
    )
  })
})
