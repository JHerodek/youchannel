import { describe, expect, it } from 'vitest'
import { contadoresDaRede } from '../../src/renderer/src/features/review/revisaoLogica'

const LIMITES_YOUTUBE = {
  titleMax: 100,
  descriptionMax: 5000,
  tagsTotalMax: 500,
  tagMax: 100,
  hashtagsMax: 60,
  mentionsMax: null,
  descriptionUtf16: false,
  forbiddenChars: '<>',
}

function contadores(title: string, tags: string[]) {
  return contadoresDaRede({ title, description: '', hashtags: [], tags }, LIMITES_YOUTUBE)
}

describe('R12-17: contadores da revisão medem como o motor (RN-04, RF-05)', () => {
  it('r12-17_titulo_com_emoji_conta_caracteres_e_nao_unidades_utf16', () => {
    const { titulo } = contadores('a'.repeat(99) + '🚀', [])
    expect(titulo).toEqual({ usado: 100, maximo: 100, excedido: false })
  })

  it('r12-17_titulo_sem_emoji_continua_igual', () => {
    expect(contadores('Título de vídeo', []).titulo.usado).toBe(15)
    expect(contadores('a'.repeat(101), []).titulo).toEqual({
      usado: 101,
      maximo: 100,
      excedido: true,
    })
  })

  it('r12-17_tags_contam_separadores_e_aspas_como_o_motor', () => {
    const tags = Array.from({ length: 49 }, (_, i) => `palavra ${String(i).padStart(2, '0')}`)
    expect(tags.join('')).toHaveLength(490)
    expect(contadores('', tags).tags).toEqual({ usado: 636, maximo: 500, excedido: true })
  })

  it('r12-17_tag_com_emoji_conta_um_caractere', () => {
    expect(contadores('', ['ab🚀', 'cde🚀']).tags.usado).toBe(8)
  })
})
