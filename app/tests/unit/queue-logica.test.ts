import { describe, expect, it } from 'vitest'
import { type JobResumo, validaAcaoNaFila } from '../../src/shared/ipc'
import {
  acoesDisponiveis,
  ordenarJobs,
  rotuloDoEstado,
  rotuloDoTipo,
} from '../../src/renderer/src/features/queue/filaLogica'

function jobParcial(id: number): JobResumo {
  return {
    id,
    itemId: null,
    kind: 'transcrever',
    state: 'na_fila',
    progress: 0,
    attempts: 0,
    error: null,
    result: null,
  }
}

describe('regras da tela Fila (RF-02)', () => {
  it('rf02_acoes_por_estado: job em execução não tem ação; falho e cancelado só repetem', () => {
    expect(acoesDisponiveis('em_execucao')).toEqual([])
    expect(acoesDisponiveis('na_fila')).toEqual(['pausar', 'cancelar'])
    expect(acoesDisponiveis('pausado')).toEqual(['retomar', 'cancelar'])
    expect(acoesDisponiveis('falhou')).toEqual(['repetir'])
    expect(acoesDisponiveis('cancelado')).toEqual(['repetir'])
    expect(acoesDisponiveis('concluido')).toEqual([])
    expect(acoesDisponiveis('estado_desconhecido')).toEqual([])
  })

  it('ordena do mais recente para o mais antigo sem alterar a lista original', () => {
    const jobs = [1, 3, 2].map((id) => jobParcial(id))
    expect(ordenarJobs(jobs).map((j) => j.id)).toEqual([3, 2, 1])
    expect(jobs.map((j) => j.id)).toEqual([1, 3, 2])
  })

  it('rotula estados e tipos conhecidos e mostra o valor cru quando não conhece', () => {
    expect(rotuloDoEstado('aguardando_quota')).toBe('Aguardando quota')
    expect(rotuloDoEstado('novo_estado')).toBe('novo_estado')
    expect(rotuloDoTipo('transcrever')).toBe('Transcrição')
    expect(rotuloDoTipo('outro')).toBe('outro')
  })
})

describe('validação de jobs:action no main', () => {
  it('aceita ID positivo e ação conhecida', () => {
    expect(validaAcaoNaFila([7, 'pausar'])).toEqual({ jobId: 7, acao: 'pausar' })
  })

  it.each([
    [[7]],
    [[0, 'pausar']],
    [[1.5, 'pausar']],
    [['7', 'pausar']],
    [[7, 'apagar']],
    [[7, 3]],
    [[7, 'pausar', 'extra']],
  ])('recusa argumentos inválidos %j', (args) => {
    expect(() => validaAcaoNaFila(args)).toThrow()
  })
})
