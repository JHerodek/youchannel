import { describe, expect, it } from 'vitest'
import {
  contador,
  contadoresDaRede,
  horarioParaUtc,
  listaDoTexto,
  motivoDoMotor,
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
      { title: 'Título', description: 'abc', hashtags: [], tags: ['ab', 'cde'] },
      {
        titleMax: 100,
        descriptionMax: 2,
        tagsTotalMax: 4,
        tagMax: 30,
        forbiddenChars: '<>',
        hashtagsMax: null,
        mentionsMax: null,
        descriptionUtf16: false,
      },
    )
    expect(contadores.titulo).toEqual({ usado: 6, maximo: 100, excedido: false })
    expect(contadores.descricao.excedido).toBe(true)
    expect(contadores.tags).toEqual({ usado: 5, maximo: 4, excedido: true })
  })

  it('rn04_sem_limites_conhecidos_os_contadores_nao_marcam_excesso', () => {
    const contadores = contadoresDaRede(
      { title: 'x'.repeat(500), description: '', hashtags: [], tags: [] },
      null,
    )
    expect(contadores.titulo.maximo).toBeNull()
    expect(contadores.titulo.excedido).toBe(false)
  })
})

describe('FC2-T07: contador mede o mesmo que o motor (descrição + hashtags)', () => {
  const limites = {
    titleMax: null,
    descriptionMax: 10,
    tagsTotalMax: null,
    tagMax: null,
    forbiddenChars: '',
    hashtagsMax: 2,
    mentionsMax: null,
    descriptionUtf16: false,
  }

  it('fc2_t07_descricao_conta_as_hashtags_juntas_com_um_espaco', () => {
    // O motor mede a descrição + 1 espaço + hashtags unidas por espaço: 6 + 1 + 6 = 13.
    const { descricao } = contadoresDaRede(
      { title: 't', description: 'abcdef', hashtags: ['#a', '#bc'], tags: [] },
      limites,
    )
    expect(descricao).toEqual({ usado: 13, maximo: 10, excedido: true })
  })

  it('fc2_t07_sem_hashtags_a_descricao_conta_so_o_texto', () => {
    const { descricao } = contadoresDaRede(
      { title: 't', description: 'abcdef', hashtags: [], tags: [] },
      limites,
    )
    expect(descricao.usado).toBe(6)
  })

  it('fc2_t07_conta_a_quantidade_de_hashtags_contra_o_limite_da_rede', () => {
    const { hashtags } = contadoresDaRede(
      { title: 't', description: '', hashtags: ['#a', '#b', '#c'], tags: [] },
      limites,
    )
    expect(hashtags).toEqual({ usado: 3, maximo: 2, excedido: true })
  })

  it('fc2_t07_tiktok_mede_em_unidades_utf16_e_as_demais_em_caracteres', () => {
    const emoji = { title: 't', description: '😀', hashtags: [], tags: [] }
    expect(contadoresDaRede(emoji, limites).descricao.usado).toBe(1)
    expect(contadoresDaRede(emoji, { ...limites, descriptionUtf16: true }).descricao.usado).toBe(2)
  })

  it('fc2_t07_extrai_o_motivo_do_422_da_mensagem_do_erro', () => {
    const erro = new Error(
      "Error invoking remote method 'review:edit-metadata': EngineRequestError: o motor respondeu HTTP 422: hashtags: reduzidas a 30",
    )
    expect(motivoDoMotor(erro)).toBe('hashtags: reduzidas a 30')
    expect(motivoDoMotor(new Error('HTTP 500'))).toBeNull()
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

describe('R5-A4: contador mede hashtags da descrição e menções como o motor', () => {
  const limites = {
    titleMax: null,
    descriptionMax: null,
    tagsTotalMax: null,
    tagMax: null,
    forbiddenChars: '',
    hashtagsMax: 30,
    mentionsMax: 20,
    descriptionUtf16: false,
  }

  it('test_r5_a4_hashtags_da_descricao_somam_as_da_lista_sem_repetir', () => {
    const lista = Array.from({ length: 25 }, (_, i) => `#l${i}`)
    const descricao = `${Array.from({ length: 10 }, (_, i) => `#d${i}`).join(' ')} #L0 texto`
    const { hashtags } = contadoresDaRede(
      { title: 't', description: descricao, hashtags: lista, tags: [] },
      limites,
    )
    expect(hashtags).toEqual({ usado: 35, maximo: 30, excedido: true })
  })

  it('test_r5_a4_mencoes_da_descricao_contam_contra_o_limite', () => {
    const descricao = Array.from({ length: 21 }, (_, i) => `@user${i}`).join(' ')
    const { mencoes } = contadoresDaRede(
      { title: 't', description: descricao, hashtags: [], tags: [] },
      limites,
    )
    expect(mencoes).toEqual({ usado: 21, maximo: 20, excedido: true })
  })

  it('test_r5_a4_arroba_no_meio_de_palavra_nao_e_mencao', () => {
    const { mencoes } = contadoresDaRede(
      { title: 't', description: 'a@b.com @ok', hashtags: [], tags: [] },
      limites,
    )
    expect(mencoes.usado).toBe(1)
  })
})
