// Regras puras da tela Fila (RF-02): quais ações cabem em cada estado e como ordenar e rotular.
import type { AcaoDaFila, JobResumo } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'

/** Ações que a tela oferece por estado. Job em execução não tem ação: não é seguro mexer nele. */
const ACOES_POR_ESTADO: Record<string, readonly AcaoDaFila[]> = {
  na_fila: ['pausar', 'cancelar'],
  aguardando_quota: ['pausar', 'cancelar'],
  pausado: ['retomar', 'cancelar'],
  em_execucao: [],
  concluido: [],
  falhou: ['repetir'],
  cancelado: ['repetir'],
}

export function acoesDisponiveis(
  estado: string,
  publicacaoCancelada = false,
): readonly AcaoDaFila[] {
  const acoes = ACOES_POR_ESTADO[estado] ?? []
  // Repetir o envio de uma publicação cancelada não publica nada (R18-02).
  return publicacaoCancelada ? acoes.filter((acao) => acao !== 'repetir') : acoes
}

/** Mais recentes primeiro: o job criado por último aparece no topo. */
export function ordenarJobs(jobs: readonly JobResumo[]): JobResumo[] {
  return [...jobs].sort((a, b) => b.id - a.id)
}

export function rotuloDoEstado(estado: string): string {
  return TEXTOS.fila.estados[estado as keyof typeof TEXTOS.fila.estados] ?? estado
}

export function rotuloDoTipo(tipo: string): string {
  return TEXTOS.fila.tipos[tipo as keyof typeof TEXTOS.fila.tipos] ?? tipo
}
