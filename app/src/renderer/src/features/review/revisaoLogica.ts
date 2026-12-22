// Regras puras da tela Revisão (RF-05, RN-03, RN-04): contadores contra os limites da rede,
// conversão de listas digitadas e de horário local para UTC.
import type {
  EdicaoDeMetadados,
  ImpressoesDoTexto,
  LimitesDaRede,
  MetadadosDaRede,
} from '../../../../shared/ipc'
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

/** Tamanho como o motor mede: caracteres, ou unidades UTF-16 quando a rede mede assim (TikTok). */
function tamanho(texto: string, utf16: boolean): number {
  return utf16 ? texto.length : [...texto].length
}

/** Custo das tags como o motor (`_fit_tags`): aspas se há espaço e separador a partir da segunda. */
function custoDasTags(tags: readonly string[]): number {
  return tags.reduce(
    (soma, tag, i) => soma + tamanho(tag, false) + (tag.includes(' ') ? 2 : 0) + (i > 0 ? 1 : 0),
    0,
  )
}

// Mesmas regras do motor (`pipeline/metadata/limits.py`): \w do Python é Unicode.
const HASHTAG_NA_DESCRICAO = /(?<![\p{L}\p{N}_])#[\p{L}\p{N}_]+/gu
const MENCAO_NA_DESCRICAO = /(?<![\p{L}\p{N}_])@[\p{L}\p{N}_.]+/gu

function semProibidos(texto: string, proibidos: string): string {
  return [...texto].filter((c) => !proibidos.includes(c)).join('')
}

/** Uma hashtag por item, como o motor (`_split_hashtags`): vírgula e espaço separam. */
function separarHashtags(texto: string): string[] {
  return texto.split(/[,\s]+/).filter((hashtag) => hashtag !== '')
}

/** Hashtags do envio: as da lista mais as da descrição que não estão na lista (sem caixa). */
function totalDeHashtags(descricao: string, lista: readonly string[], proibidos: string): number {
  const hashtags = separarHashtags(semProibidos(lista.join(' '), proibidos))
  const listadas = new Set(hashtags.map((hashtag) => hashtag.toLowerCase()))
  const naDescricao = semProibidos(descricao, proibidos).match(HASHTAG_NA_DESCRICAO) ?? []
  const extras = naDescricao.filter((hashtag) => !listadas.has(hashtag.toLowerCase()))
  return hashtags.length + extras.length
}

/**
 * Contadores de um texto de metadados contra RN-04. A descrição vale com as hashtags, que o motor
 * envia juntas (descrição, um espaço e as hashtags separadas por espaço).
 */
export function contadoresDaRede(
  metadados: Pick<MetadadosDaRede, 'title' | 'description' | 'hashtags' | 'tags'>,
  limites: LimitesDaRede | null,
): {
  titulo: Contador
  descricao: Contador
  hashtags: Contador
  mencoes: Contador
  tags: Contador
} {
  const utf16 = limites?.descriptionUtf16 ?? false
  const textoDasHashtags = metadados.hashtags.join(' ')
  const usadoNaDescricao =
    tamanho(metadados.description, utf16) +
    (metadados.hashtags.length > 0 ? tamanho(textoDasHashtags, utf16) + 1 : 0)
  return {
    titulo: contador(tamanho(metadados.title, false), limites?.titleMax ?? null),
    descricao: contador(usadoNaDescricao, limites?.descriptionMax ?? null),
    hashtags: contador(
      totalDeHashtags(metadados.description, metadados.hashtags, limites?.forbiddenChars ?? ''),
      limites?.hashtagsMax ?? null,
    ),
    mencoes: contador(
      (metadados.description.match(MENCAO_NA_DESCRICAO) ?? []).length,
      limites?.mentionsMax ?? null,
    ),
    tags: contador(custoDasTags(metadados.tags), limites?.tagsTotalMax ?? null),
  }
}

/** Motivo da recusa (HTTP 422) que o main põe na mensagem do erro do IPC; null se não for 422. */
export function motivoDoMotor(erro: unknown): string | null {
  if (!(erro instanceof Error)) return null
  const achado = /HTTP 422: (.+)$/s.exec(erro.message)
  return achado ? achado[1].trim() : null
}

/** O motor recusou pelo estado atual (HTTP 409), como o texto que mudou (R12-48). */
export function foiRecusaPorConflito(erro: unknown): boolean {
  return erro instanceof Error && /HTTP 409\b/.test(erro.message)
}

/** Impressões do texto exibido, por rede; vazio se o motor não as mandou. */
export function impressoesDe(metadados: readonly MetadadosDaRede[]): ImpressoesDoTexto {
  return Object.fromEntries(
    metadados.flatMap((m) => (m.fingerprint ? [[m.network, m.fingerprint]] : [])),
  )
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
    hashtags: separarHashtags(hashtags),
    tags: listaDoTexto(tags),
  }
}

/** Título da rede para a tela; a chave que não está no mapa aparece como veio do motor. */
export function rotuloDaRede(rede: string): string {
  return TEXTOS.revisao.redes[rede as keyof typeof TEXTOS.revisao.redes] ?? rede
}

/** Só pode aprovar com horário preenchido e um item em revisão (`transcrito`), como o motor. */
export function podeAprovar(estado: string, horarioLocal: string, fuso: string): boolean {
  return horarioParaUtc(horarioLocal, fuso) !== null && estado === 'transcrito'
}

/** Item concluído ou descartado não troca mais etapas, como o motor (RF-21). */
export function itemEncerrado(estado: string): boolean {
  return estado === 'concluido' || estado === 'descartado'
}

/** Só se descarta item em revisão (`transcrito`) ou aprovado, como o motor. */
export function podeDescartar(estado: string): boolean {
  return estado === 'transcrito' || estado === 'aprovado'
}
