import type { PublicacaoResumo } from '../../shared/ipc'
import { TEXTOS_MAIN } from '../textos'

/** Eventos de publicação que geram aviso do sistema (RF-16). */
export type TipoDeAviso = 'concluida' | 'falha' | 'atrasada' | 'requer_acao'

export interface AvisoDePublicacao {
  tipo: TipoDeAviso
  publicacaoId: number
  itemName: string
  network: string
  /** `requer_acao` por token revogado ou expirado, não por desconexão na tela (R6-4). */
  conexaoPerdida?: boolean
}

// Estado da publicação no motor -> aviso. Só transições para estes estados avisam.
const AVISO_POR_ESTADO: Readonly<Record<string, TipoDeAviso>> = {
  publicado: 'concluida',
  falhou: 'falha',
  atrasado: 'atrasada',
  requer_acao: 'requer_acao',
}

/**
 * Compara a lista atual com os estados já vistos. Publicação vista pela primeira vez só entra
 * na referência, sem aviso: abrir o app não repete avisos antigos. Exceção: `atrasado` e `requer_acao` avisam
 * mesmo na primeira leitura, pois o motor o marca logo que sobe (RN-07, PC desligado; `requer_acao`, conta desconectada, D4-1).
 */
export function avisosDasMudancas(
  vistos: ReadonlyMap<number, string>,
  atuais: readonly PublicacaoResumo[],
): { avisos: AvisoDePublicacao[]; estados: Map<number, string> } {
  const estados = new Map<number, string>()
  const avisos: AvisoDePublicacao[] = []
  for (const publicacao of atuais) {
    estados.set(publicacao.id, publicacao.state)
    const anterior = vistos.get(publicacao.id)
    if (anterior === publicacao.state) continue
    if (
      anterior === undefined &&
      publicacao.state !== 'atrasado' &&
      publicacao.state !== 'requer_acao'
    )
      continue
    const tipo = AVISO_POR_ESTADO[publicacao.state]
    if (tipo === undefined) continue
    avisos.push({
      tipo,
      publicacaoId: publicacao.id,
      itemName: publicacao.itemName,
      network: publicacao.network,
    })
  }
  return { avisos, estados }
}

export function mensagemDoAviso(aviso: AvisoDePublicacao): { title: string; body: string } {
  const textos = TEXTOS_MAIN.publicacoes
  const rede = textos.redes[aviso.network] ?? aviso.network
  const item = aviso.itemName || `Publicação ${aviso.publicacaoId}`
  const bloco = textos[aviso.tipo]
  let mensagem = aviso.conexaoPerdida ? textos.requer_acao.mensagemConexaoPerdida : bloco.mensagem
  if (aviso.tipo === 'concluida' && aviso.network === 'tiktok') {
    mensagem = textos.concluida.mensagemTikTok
  }
  return { title: bloco.titulo, body: mensagem(item, rede) }
}
