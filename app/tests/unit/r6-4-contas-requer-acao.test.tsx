// @vitest-environment jsdom
// R6-4: conta em `requer_acao` aparece na tela Contas e o aviso diz a causa certa.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ContaDaRede, PublicacaoResumo, YouChannelApi } from '../../src/shared/ipc'
import { ContasPanel } from '../../src/renderer/src/features/accounts/ContasPanel'
import { mensagemDoAviso, type AvisoDePublicacao } from '../../src/main/notifications/avisos'
import { MonitorDePublicacoes } from '../../src/main/notifications/monitor'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

const conta = (id: number, state: string, network = 'youtube'): ContaDaRede =>
  ({
    id,
    network,
    displayName: `Conta ${id}`,
    externalId: `x${id}`,
    state,
  }) as ContaDaRede

function instalar(overrides: Partial<YouChannelApi>) {
  window.youchannel = overrides as unknown as YouChannelApi
}

describe('R6-4: tela Contas', () => {
  it('test_r6_4_conta_requer_acao_aparece_com_aviso_e_a_desconectada_nao', async () => {
    instalar({
      listarContas: vi
        .fn()
        .mockResolvedValue([conta(1, 'requer_acao', 'tiktok'), conta(2, 'desconectada')]),
    })
    render(<ContasPanel />)

    const item = await screen.findByRole('listitem')
    expect(item.textContent).toContain('Conta 1')
    expect(item.textContent).toContain('A conexão precisa da sua ação')
    expect(item.textContent).toContain('Conectar TikTok')
    expect(item.textContent).not.toContain('Conectada')
    expect(screen.queryByText('Conta 2')).toBeNull()
    expect(screen.queryByText('Nenhum canal conectado.')).toBeNull()
  })

  it('test_r6_4_reconectar_tira_o_aviso', async () => {
    instalar({
      listarContas: vi.fn().mockResolvedValue([conta(1, 'requer_acao')]),
      conectarContaYoutube: vi.fn().mockResolvedValue(conta(1, 'conectada')),
    })
    render(<ContasPanel />)
    await screen.findByRole('listitem')

    fireEvent.click(screen.getByRole('button', { name: 'Conectar YouTube' }))

    await waitFor(() => expect(screen.queryByText(/precisa da sua ação/)).toBeNull())
    expect(screen.getByRole('listitem').textContent).toContain('Conectada')
  })
})

const publicacao = (accountId: number): PublicacaoResumo => ({
  id: accountId,
  itemId: 1,
  itemName: 'palestra.mp4',
  accountId,
  accountName: 'Conta',
  network: 'tiktok',
  state: 'requer_acao',
  scheduledFor: null,
  externalId: null,
  url: null,
})

async function corpos(listarContas: () => Promise<ContaDaRede[]>): Promise<string[]> {
  const avisos: AvisoDePublicacao[] = []
  const monitor = new MonitorDePublicacoes({
    listar: async () => [publicacao(1), publicacao(2)],
    listarContas,
    notificar: (aviso) => avisos.push(aviso),
    registrar: vi.fn(),
  })
  await monitor.verificar()
  return avisos.map((aviso) => mensagemDoAviso(aviso).body)
}

describe('R6-4: aviso de publicação em requer_acao', () => {
  it('test_r6_4_aviso_distingue_conexao_perdida_de_conta_desconectada', async () => {
    const [perdida, desconectada] = await corpos(async () => [
      conta(1, 'requer_acao'),
      conta(2, 'desconectada'),
    ])

    expect(perdida).toContain('porque a conexão com a conta expirou ou foi revogada')
    expect(perdida).not.toContain('desconectada')
    expect(desconectada).toContain('porque a conta foi desconectada')
  })

  it('test_r6_4_aviso_sai_mesmo_se_as_contas_nao_carregarem', async () => {
    expect(await corpos(() => Promise.reject(new Error('motor fora')))).toHaveLength(2)
  })
})
