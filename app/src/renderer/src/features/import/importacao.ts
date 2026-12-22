// Lógica pura da importação na tela (RF-01): sem React, testável sem janela.
import type { JobResumo } from '../../../../shared/ipc'

/** Estados em que o job da importação para de ser consultado. */
export const ESTADOS_FINAIS_DA_IMPORTACAO: readonly string[] = ['concluido', 'falhou', 'cancelado']

export function jobEstaConcluido(job: Pick<JobResumo, 'state'>): boolean {
  return ESTADOS_FINAIS_DA_IMPORTACAO.includes(job.state)
}

/**
 * Caminhos reais dos arquivos e pastas arrastados, sem repetição e sem vazios.
 * `caminhoDe` é o `caminhoDoArquivo` do preload (Electron `webUtils`).
 */
export function caminhosArrastados(
  arquivos: ArrayLike<File>,
  caminhoDe: (arquivo: File) => string,
): string[] {
  const caminhos: string[] = []
  for (const arquivo of Array.from(arquivos)) {
    const caminho = caminhoDe(arquivo)
    if (caminho !== '' && !caminhos.includes(caminho)) caminhos.push(caminho)
  }
  return caminhos
}
