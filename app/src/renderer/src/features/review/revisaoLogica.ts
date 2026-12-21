// Regras puras da tela Revisão (RF-05, RN-03, RN-04): contadores contra os limites da rede,
// conversão de listas digitadas e de horário local para UTC.
import type { EdicaoDeMetadados, LimitesDaRede, MetadadosDaRede } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { instanteNoFuso } from '../calendar/calendarioLogica'

export interface Contador {
  usado: number
  maximo: number | null
  excedido: boolean
}

/** Contador de um campo contra o limite da rede. Sem limite conhecido, nunca fica excedido. */
export function contador(usado: number, maximo: number | null): Contador {
  return { usado, maximo, excedido: maximo !== null && usado > maximo }
}

/** Contadores de um texto de metadados (título, descrição e tags totais) contra RN-04. */
export function contadoresDaRede(
  metadados: Pick<MetadadosDaRede, 'title' | 'description' | 'tags'>,
  limites: LimitesDaRede | null,
): { titulo: Contador; descricao: Contador; tags: Contador } {
  const totalDeTags = metadados.tags.reduce((soma, tag) => soma + tag.length, 0)
  return {
    titulo: contador(metadados.title.length, limites?.titleMax ?? null),
    descricao: contador(metadados.description.length, limites?.descriptionMax ?? null),
    tags: contador(totalDeTags, limites?.tagsTotalMax ?? null),
  }
}

/** Texto digitado com itens separados por vírgula; remove vazios e espaços das pontas. */
export function listaDoTexto(texto: string): string[] {
  return texto
    .split(',')
    .map((item) => item.trim())
    .filter((item) => item !== '')
}

/** Lista de volta para o campo de texto editável. */
export function textoDaLista(itens: readonly string[]): string {
  return itens.join(', ')
}

/**
 * Converte o valor de `datetime-local` (horário civil, sem fuso) para ISO 8601 em UTC, lendo-o
 * no fuso das Configurações (RN-09), não no do sistema; null se vazio ou inválido.
 */
export function horarioParaUtc(valorLocal: string, fuso: string): string | null {
  const partes = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(valorLocal.trim())
  if (!partes) return null
  const [ano, mes, dia, hora, minuto] = partes.slice(1).map(Number)
  const data = instanteNoFuso(ano, mes, dia, hora, minuto, fuso)
  return Number.isNaN(data.getTime()) ? null : data.toISOString()
}

/** Inverso de `horarioParaUtc`: instante UTC como valor de `datetime-local` no fuso dado; null se inválido. */
export function utcParaHorarioLocal(iso: string, fuso: string): string | null {
  const data = new Date(iso)
  if (Number.isNaN(data.getTime())) return null
  try {
    const partes = Object.fromEntries(
      new Intl.DateTimeFormat('en-CA', {
        timeZone: fuso,
        hourCycle: 'h23',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      })
        .formatToParts(data)
        .map((parte) => [parte.type, parte.value]),
    ) as Record<string, string>
    return `${partes.year}-${partes.month}-${partes.day}T${partes.hour}:${partes.minute}`
  } catch {
    return null
  }
}

export function edicaoDoFormulario(
  titulo: string,
  descricao: string,
  hashtags: string,
  tags: string,
): EdicaoDeMetadados {
  return {
    title: titulo.trim(),
    description: descricao,
    hashtags: listaDoTexto(hashtags),
    tags: listaDoTexto(tags),
  }
}

/** Título da rede para a tela; a chave que não está no mapa aparece como veio do motor. */
export function rotuloDaRede(rede: string): string {
  return TEXTOS.revisao.redes[rede as keyof typeof TEXTOS.revisao.redes] ?? rede
}

/** Só pode aprovar com horário preenchido e um item que ainda não foi aprovado nem descartado. */
export function podeAprovar(estado: string, horarioLocal: string, fuso: string): boolean {
  return (
    horarioParaUtc(horarioLocal, fuso) !== null && estado !== 'aprovado' && estado !== 'descartado'
  )
}
