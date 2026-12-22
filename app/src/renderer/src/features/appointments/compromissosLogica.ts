import type { Compromisso, TipoDeCompromisso } from '../../../../shared/ipc'
import { chaveDoDia } from '../calendar/calendarioLogica'

/**
 * Instante UTC (ISO) de um dia e hora civis num fuso (RN-09). `dia` é AAAA-MM-DD e `hora` é HH:MM.
 * Acerta o deslocamento do fuso duas vezes, para cobrir a virada de horário de verão.
 */
export function instanteDoFuso(dia: string, hora: string, fuso: string): string {
  const [ano, mes, diaDoMes] = dia.split('-').map(Number)
  const [horas, minutos] = hora.split(':').map(Number)
  const alvo = Date.UTC(ano, mes - 1, diaDoMes, horas, minutos)
  let instante = alvo
  for (let i = 0; i < 2; i += 1) {
    instante = alvo - deslocamentoDoFuso(instante, fuso)
  }
  return new Date(instante).toISOString()
}

function deslocamentoDoFuso(instante: number, fuso: string): number {
  const segundos = Math.floor(instante / 1000) * 1000
  const partes = new Intl.DateTimeFormat('en-US', {
    timeZone: fuso,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).formatToParts(new Date(segundos))
  const valor = Object.fromEntries(partes.map((p) => [p.type, p.value]))
  const local = Date.UTC(
    Number(valor.year),
    Number(valor.month) - 1,
    Number(valor.day),
    Number(valor.hour),
    Number(valor.minute),
    Number(valor.second),
  )
  return local - segundos
}

/** Dia seguinte em AAAA-MM-DD, sem depender do fuso do sistema. */
export function diaSeguinte(dia: string): string {
  const [ano, mes, diaDoMes] = dia.split('-').map(Number)
  return new Date(Date.UTC(ano, mes - 1, diaDoMes + 1)).toISOString().slice(0, 10)
}

/** Primeiro e último dia local (AAAA-MM-DD) do compromisso, como o formulário de edição os mostra. */
export function periodoDoCompromisso(
  compromisso: Compromisso,
  fuso: string,
): { inicio: string; fim: string } {
  // No dia inteiro o fim é a meia-noite seguinte: o último dia é o do instante anterior.
  const fim = Date.parse(compromisso.endsAt) - (compromisso.allDay ? 1 : 0)
  return {
    inicio: chaveDoDia(new Date(compromisso.startsAt), fuso),
    fim: chaveDoDia(new Date(fim), fuso),
  }
}

/** Todos os dias locais em que o compromisso acontece. */
function diasDoCompromisso(compromisso: Compromisso, fuso: string): string[] {
  const inicio = chaveDoDia(new Date(compromisso.startsAt), fuso)
  // O fim é exclusivo: o que termina à meia-noite não ocupa o dia que começa ali.
  const fim = Date.parse(compromisso.endsAt) - 1
  // Sem um fim válido, o compromisso continua visível no dia do início.
  const ultimo = Number.isNaN(fim) ? inicio : chaveDoDia(new Date(fim), fuso)
  const dias = [inicio]
  for (let dia = diaSeguinte(inicio); dia <= ultimo; dia = diaSeguinte(dia)) dias.push(dia)
  return dias
}

/** Compromissos ativos em cada dia local do seu período, em ordem de início. */
export function compromissosDoDia(
  compromissos: readonly Compromisso[],
  fuso: string,
  tipo: TipoDeCompromisso | '',
): Map<string, Compromisso[]> {
  const porDia = new Map<string, Compromisso[]>()
  for (const compromisso of compromissos) {
    if (compromisso.state !== 'ativo') continue
    if (tipo !== '' && compromisso.kind !== tipo) continue
    for (const dia of diasDoCompromisso(compromisso, fuso)) {
      const lista = porDia.get(dia) ?? []
      lista.push(compromisso)
      porDia.set(dia, lista)
    }
  }
  for (const lista of porDia.values()) {
    lista.sort((a, b) => a.startsAt.localeCompare(b.startsAt))
  }
  return porDia
}
