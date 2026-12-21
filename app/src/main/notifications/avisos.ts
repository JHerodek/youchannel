import type { PublicacaoResumo } from '../../shared/ipc'
import { TEXTOS_MAIN } from '../textos'

/** Eventos de publicação que geram aviso do sistema (RF-16). */
export type TipoDeAviso = 'concluida' | 'falha' | 'atrasada'

export interface AvisoDePublicacao {
  tipo: TipoDeAviso
  publicacaoId: number
  itemName: string
  network: string
}

// Estado da publicação no motor -> aviso. Só transições para estes estados avisam.
const AVISO_POR_ESTADO: Readonly<Record<string, TipoDeAviso>> = {
  publicado: 'concluida',
  falhou: 'falha',
  atrasado: 'atrasada',
}

/**
 * Compara a lista atual com os estados já vistos. Publicação vista pela primeira vez só entra
 * na referência, sem aviso: abrir o app não repete avisos antigos. Exceção: `atrasado` avisa
 * mesmo na primeira leitura, pois o motor o marca logo que sobe (RN-07, PC desligado).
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
    if (anterior === undefined && publicacao.state !== 'atrasado') continue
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
  return { title: bloco.titulo, body: bloco.mensagem(item, rede) }
}
