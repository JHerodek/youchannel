import { describe, expect, it } from 'vitest'
import {
  contador,
  contadoresDaRede,
  horarioParaUtc,
  listaDoTexto,
  podeAprovar,
  rotuloDaRede,
  textoDaLista,
} from '../../src/renderer/src/features/review/revisaoLogica'

const FUSO = 'America/Sao_Paulo'

describe('RN-04: contadores da revisão contra os limites da rede', () => {
  it('rn04_contador_marca_excesso_so_acima_do_limite', () => {
    expect(contador(10, 10).excedido).toBe(false)
    expect(contador(11, 10).excedido).toBe(true)
    expect(contador(999, null).excedido).toBe(false)
  })

  it('rn04_contadores_somam_as_tags_contra_o_total_permitido', () => {
    const contadores = contadoresDaRede(
      { title: 'Título', description: 'abc', tags: ['ab', 'cde'] },
      {
        titleMax: 100,
        descriptionMax: 2,
        tagsTotalMax: 4,
        tagMax: 30,
        forbiddenChars: '<>',
      },
    )
    expect(contadores.titulo).toEqual({ usado: 6, maximo: 100, excedido: false })
    expect(contadores.descricao.excedido).toBe(true)
    expect(contadores.tags).toEqual({ usado: 5, maximo: 4, excedido: true })
  })

  it('rn04_sem_limites_conhecidos_os_contadores_nao_marcam_excesso', () => {
    const contadores = contadoresDaRede({ title: 'x'.repeat(500), description: '', tags: [] }, null)
    expect(contadores.titulo.maximo).toBeNull()
    expect(contadores.titulo.excedido).toBe(false)
  })
})

describe('RF-05: entrada da revisão', () => {
  it('rf05_lista_digitada_ignora_vazios_e_espacos', () => {
    expect(listaDoTexto(' a , ,b,  ')).toEqual(['a', 'b'])
    expect(textoDaLista(['a', 'b'])).toBe('a, b')
  })

  it('rf05_rotulo_de_rede_conhecida_e_desconhecida', () => {
    expect(rotuloDaRede('instagram')).toBe('Instagram Reels')
    expect(rotuloDaRede('kwai')).toBe('kwai')
  })
})

describe('RN-03 e RN-09: aprovação com horário em UTC', () => {
  it('rn03_horario_local_vira_utc_e_vazio_vira_nulo', () => {
    expect(horarioParaUtc('', FUSO)).toBeNull()
    expect(horarioParaUtc('nao-e-data', FUSO)).toBeNull()
    const utc = horarioParaUtc('2026-12-20T10:30', FUSO)
    expect(utc).not.toBeNull()
    expect(utc?.endsWith('Z')).toBe(true)
  })

  it('fc1_t13_horario_usa_o_fuso_das_configuracoes_e_nao_o_do_sistema', () => {
    expect(horarioParaUtc('2026-12-20T10:30', 'America/Sao_Paulo')).toBe('2026-12-20T13:30:00.000Z')
    expect(horarioParaUtc('2026-12-20T10:30', 'Asia/Tokyo')).toBe('2026-12-20T01:30:00.000Z')
    expect(horarioParaUtc('', 'Asia/Tokyo')).toBeNull()
  })

  it('rn03_sem_horario_ou_ja_decidido_nao_pode_aprovar', () => {
    expect(podeAprovar('transcrito', '', FUSO)).toBe(false)
    expect(podeAprovar('transcrito', '2026-12-20T10:30', FUSO)).toBe(true)
    expect(podeAprovar('aprovado', '2026-12-20T10:30', FUSO)).toBe(false)
    expect(podeAprovar('descartado', '2026-12-20T10:30', FUSO)).toBe(false)
  })
})
