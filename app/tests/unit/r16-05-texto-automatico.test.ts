import { describe, expect, it } from 'vitest'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

describe('texto do modo automático (RF-11, R16-05)', () => {
  it('rf11_r16_05_ajuda_cita_a_media_dos_proximos_picos', () => {
    const ajuda = TEXTOS.configuracoes.modoAjuda
    expect(ajuda).toContain('média dos próximos horários de pico')
    expect(ajuda).not.toContain('agendado na próxima hora cheia')
  })
})
