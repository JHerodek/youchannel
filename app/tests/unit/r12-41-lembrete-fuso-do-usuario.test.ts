import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { LembreteVencido } from '../../src/shared/ipc'
import {
  MonitorDeLembretes,
  type OpcoesDoMonitorDeLembretes,
} from '../../src/main/notifications/lembretes'

// 17:00 UTC = 14:00 em America/Sao_Paulo.
const lembrete: LembreteVencido = {
  id: 7,
  title: 'Gravação do episódio',
  startsAt: '2026-12-16T17:00:00.000Z',
} as LembreteVencido

async function mensagens(lerFuso: OpcoesDoMonitorDeLembretes['lerFuso']): Promise<string[]> {
  const notificar = vi.fn()
  const monitor = new MonitorDeLembretes({
    buscar: async () => [lembrete],
    lerFuso,
    notificar,
    registrar: vi.fn(),
  })
  await monitor.verificar()
  return notificar.mock.calls.map(([aviso]) => aviso.mensagem)
}

describe('R12-41: lembrete no fuso do usuário (RF-30, RN-09)', () => {
  beforeEach(() => vi.stubEnv('TZ', 'UTC'))
  afterEach(() => vi.unstubAllEnvs())

  it('test_rn09_r12_41_usa_o_fuso_configurado_e_nao_o_do_sistema', async () => {
    const [mensagem] = await mensagens(async () => 'America/Sao_Paulo')
    expect(mensagem).toContain('14:00')
  })

  it('test_rn09_r12_41_respeita_outro_fuso_configurado', async () => {
    const [mensagem] = await mensagens(async () => 'Europe/Lisbon')
    expect(mensagem).toContain('17:00')
  })

  it('test_rn09_r12_41_sem_fuso_configurado_usa_o_padrao_do_calendario', async () => {
    const [mensagem] = await mensagens(async () => undefined)
    expect(mensagem).toContain('14:00')
  })

  it('test_rf30_r12_41_falha_ao_ler_o_fuso_nao_perde_o_lembrete', async () => {
    const [mensagem] = await mensagens(async () => {
      throw new Error('motor indisponível')
    })
    expect(mensagem).toContain('14:00')
  })
})
