import { describe, expect, it } from 'vitest'
import {
  contadoresDaRede,
  edicaoDoFormulario,
} from '../../src/renderer/src/features/review/revisaoLogica'

const LIMITES = {
  titleMax: null,
  descriptionMax: null,
  tagsTotalMax: null,
  tagMax: null,
  forbiddenChars: '<>',
  hashtagsMax: 30,
  mentionsMax: 20,
  descriptionUtf16: false,
}

const QUARENTA = Array.from({ length: 40 }, (_, i) => `#a${i}`)

function contar(hashtags: string[], description = '') {
  return contadoresDaRede({ title: 't', description, hashtags, tags: [] }, LIMITES).hashtags
}

describe('R15-05: a tela separa e conta as hashtags como o motor (RN-04)', () => {
  it('test_r15_05_hashtags_separadas_por_espaco_contam_uma_a_uma', () => {
    expect(contar([QUARENTA.join(' ')])).toEqual({ usado: 40, maximo: 30, excedido: true })
  })

  it('test_r15_05_o_campo_aceita_virgula_e_espaco_como_separadores', () => {
    const edicao = edicaoDoFormulario('t', 'd', ' #a #b,#c,  #d ', 'duas palavras, outra')
    expect(edicao.hashtags).toEqual(['#a', '#b', '#c', '#d'])
    expect(edicao.tags).toEqual(['duas palavras', 'outra'])
  })

  it('test_r15_05_item_so_de_caracteres_proibidos_nao_conta', () => {
    expect(contar(['#a<b>', '<>', '#c']).usado).toBe(2)
    expect(contar(['#ab'], 'texto #a<b>').usado).toBe(1)
  })
})
