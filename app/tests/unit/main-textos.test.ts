import { describe, expect, it } from 'vitest'
import { TEXTOS_MAIN } from '../../src/main/textos'

describe('RNF-11: textos do processo main em pt-BR', () => {
  it('mensagem de falha do motor cita o prazo de 15 s', () => {
    expect(TEXTOS_MAIN.motorFalhouMensagem).toContain('15 segundos')
  })
})
