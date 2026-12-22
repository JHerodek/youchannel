// Regras puras do Calendário e da Lista de publicações (RF-13): datas no fuso do usuário,
// grade de semana e de mês, agrupamento por dia, filtros e o que cada estado permite.
// Datas chegam do motor em UTC (RN-09); tudo que aparece na tela é convertido para o fuso.
import type { PublicacaoResumo } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'

export type ModoDoCalendario = 'semana' | 'mes' | 'lista'

/** Data civil no formato AAAA-MM-DD, sem fuso. */
export type DataCivil = string

interface PartesLocais {
  ano: number
  mes: number
  dia: number
  hora: number
  minuto: number
}

/** Estados em que a publicação ainda pode mudar (espelha o motor, RF-13). */
const ESTADOS_REAGENDAVEIS = new Set([
  'agendado',
  'atrasado',
  'aguardando_quota',
  'falhou',
  'requer_acao',
])
const ESTADOS_CANCELAVEIS = new Set([
  'agendado',
  'atrasado',
  'aguardando_quota',
  'falhou',
  'requer_acao',
])

export function podeReagendar(estado: string): boolean {
  return ESTADOS_REAGENDAVEIS.has(estado)
}

export function podeCancelar(estado: string): boolean {
  return ESTADOS_CANCELAVEIS.has(estado)
}

export function partesNoFuso(instante: Date, fuso: string): PartesLocais {
  const partes = new Intl.DateTimeFormat('en-US', {
    timeZone: fuso,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(instante)
  const valor = (tipo: Intl.DateTimeFormatPartTypes): number =>
    Number(partes.find((p) => p.type === tipo)?.value)
  return {
    ano: valor('year'),
    mes: valor('month'),
    dia: valor('day'),
    hora: valor('hour'),
    minuto: valor('minute'),
  }
}

/**
 * Instante UTC de uma data e hora civis no fuso (RN-09). Acerta o deslocamento duas vezes, para
 * cobrir a virada de horário de verão.
 */
export function instanteNoFuso(
  ano: number,
  mes: number,
  dia: number,
  hora: number,
  minuto: number,
  fuso: string,
): Date {
  const alvo = Date.UTC(ano, mes - 1, dia, hora, minuto)
  let instante = alvo
  for (let i = 0; i < 2; i += 1) {
    const local = partesNoFuso(new Date(instante), fuso)
    const lido = Date.UTC(local.ano, local.mes - 1, local.dia, local.hora, local.minuto)
    instante = alvo - (lido - instante)
  }
  return new Date(instante)
}

export function chaveDoDia(instante: Date, fuso: string): DataCivil {
  const p = partesNoFuso(instante, fuso)
  return formataData(p.ano, p.mes, p.dia)
}

function formataData(ano: number, mes: number, dia: number): DataCivil {
  return `${String(ano).padStart(4, '0')}-${String(mes).padStart(2, '0')}-${String(dia).padStart(2, '0')}`
}

function lerData(chave: DataCivil): { ano: number; mes: number; dia: number } {
  const [ano, mes, dia] = chave.split('-').map(Number)
  return { ano, mes, dia }
}

/** Soma dias a uma data civil (aritmética sem fuso). */
export function somaDias(chave: DataCivil, dias: number): DataCivil {
  const { ano, mes, dia } = lerData(chave)
  const d = new Date(Date.UTC(ano, mes - 1, dia + dias))
  return formataData(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate())
}

/** Dia da semana com segunda = 0 (como o motor, RF-11). */
export function diaDaSemana(chave: DataCivil): number {
  const { ano, mes, dia } = lerData(chave)
  return (new Date(Date.UTC(ano, mes - 1, dia)).getUTCDay() + 6) % 7
}

/** Segunda-feira da semana que contém a data. */
export function segundaDaSemana(chave: DataCivil): DataCivil {
  return somaDias(chave, -diaDaSemana(chave))
}

/** Dias mostrados: 7 na semana; 42 (6 semanas) no mês, começando na segunda anterior ao dia 1. */
export function gradeDoCalendario(modo: ModoDoCalendario, ancora: DataCivil): DataCivil[] {
  if (modo === 'semana') {
    const inicio = segundaDaSemana(ancora)
    return Array.from({ length: 7 }, (_, i) => somaDias(inicio, i))
  }
  const { ano, mes } = lerData(ancora)
  const primeiro = formataData(ano, mes, 1)
  const inicio = segundaDaSemana(primeiro)
  return Array.from({ length: 42 }, (_, i) => somaDias(inicio, i))
}

/** Move a âncora uma semana ou um mês (sempre no dia 1 para o mês, sem pular meses curtos). */
export function deslocaAncora(
  modo: ModoDoCalendario,
  ancora: DataCivil,
  direcao: 1 | -1,
): DataCivil {
  if (modo === 'semana') return somaDias(ancora, 7 * direcao)
  const { ano, mes } = lerData(ancora)
  const d = new Date(Date.UTC(ano, mes - 1 + direcao, 1))
  return formataData(d.getUTCFullYear(), d.getUTCMonth() + 1, 1)
}

export function agruparPorDia(
  publicacoes: readonly PublicacaoResumo[],
  fuso: string,
): Map<DataCivil, PublicacaoResumo[]> {
  const grupos = new Map<DataCivil, PublicacaoResumo[]>()
  const ordenadas = [...publicacoes].sort((a, b) =>
    (a.scheduledFor ?? '').localeCompare(b.scheduledFor ?? ''),
  )
  for (const publicacao of ordenadas) {
    if (publicacao.scheduledFor === null) continue
    const chave = chaveDoDia(new Date(publicacao.scheduledFor), fuso)
    const lista = grupos.get(chave) ?? []
    lista.push(publicacao)
    grupos.set(chave, lista)
  }
  return grupos
}

/** Horário local "HH:MM" de uma data ISO. */
export function horarioLocal(iso: string, fuso: string): string {
  const p = partesNoFuso(new Date(iso), fuso)
  return `${String(p.hora).padStart(2, '0')}:${String(p.minuto).padStart(2, '0')}`
}

/**
 * Novo horário de uma publicação ao ser levada para outro dia: o mesmo horário local, no dia
 * escolhido. Devolve ISO em UTC (o motor aceita com fuso, RN-09).
 */
export function reagendaParaDia(
  publicacao: Pick<PublicacaoResumo, 'scheduledFor'>,
  dia: DataCivil,
  fuso: string,
): string {
  const atual = publicacao.scheduledFor === null ? new Date() : new Date(publicacao.scheduledFor)
  const p = partesNoFuso(atual, fuso)
  const { ano, mes, dia: diaDoMes } = lerData(dia)
  return instanteNoFuso(ano, mes, diaDoMes, p.hora, p.minuto, fuso).toISOString()
}

export interface FiltrosDaLista {
  rede: string
  estado: string
  /** Período, nas datas civis do fuso do usuário e com as pontas incluídas; vazio: sem limite. */
  dataInicial?: DataCivil
  dataFinal?: DataCivil
}

function dentroDoPeriodo(p: PublicacaoResumo, filtros: FiltrosDaLista, fuso: string): boolean {
  const { dataInicial = '', dataFinal = '' } = filtros
  if (dataInicial === '' && dataFinal === '') return true
  if (p.scheduledFor === null) return false
  const dia = chaveDoDia(new Date(p.scheduledFor), fuso)
  return (dataInicial === '' || dia >= dataInicial) && (dataFinal === '' || dia <= dataFinal)
}

export function filtrar(
  publicacoes: readonly PublicacaoResumo[],
  filtros: FiltrosDaLista,
  fuso = 'UTC',
): PublicacaoResumo[] {
  return publicacoes.filter(
    (p) =>
      (filtros.rede === '' || p.network === filtros.rede) &&
      (filtros.estado === '' || p.state === filtros.estado) &&
      dentroDoPeriodo(p, filtros, fuso),
  )
}

export function rotuloDaRede(rede: string): string {
  return TEXTOS.calendario.redes[rede as keyof typeof TEXTOS.calendario.redes] ?? rede
}

export function rotuloDoEstadoDaPublicacao(estado: string): string {
  return TEXTOS.calendario.estados[estado as keyof typeof TEXTOS.calendario.estados] ?? estado
}
