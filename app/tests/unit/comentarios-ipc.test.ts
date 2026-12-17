import { describe, expect, it } from 'vitest'
import { validaPeriodoDeComentarios } from '../../src/shared/ipc'

describe('validaPeriodoDeComentarios (RF-34)', () => {
  it('aceita duas datas AAAA-MM-DD ou nulas', () => {
    expect(validaPeriodoDeComentarios(['2026-12-01', '2026-12-31'])).toEqual({
      inicio: '2026-12-01',
      fim: '2026-12-31',
    })
    expect(validaPeriodoDeComentarios([null, null])).toEqual({ inicio: null, fim: null })
  })

  it('recusa formato inválido e número de argumentos errado', () => {
    expect(() => validaPeriodoDeComentarios(['01/12/2026', null])).toThrow()
    expect(() => validaPeriodoDeComentarios([null, 5])).toThrow()
    expect(() => validaPeriodoDeComentarios([null])).toThrow()
  })
})
