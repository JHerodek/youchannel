import { describe, expect, it } from 'vitest'
import { mudancasAlteradas } from '../../src/renderer/src/features/settings/configuracoesLogica'

describe('RF-22: só o que mudou vai ao motor', () => {
  it('rf22_envia_apenas_as_chaves_alteradas', () => {
    const original = {
      timezone: 'America/Sao_Paulo',
      transcription_model: 'small',
      start_with_windows: 'true',
    }
    const mudancas = mudancasAlteradas(original, {
      timezone: 'Europe/Lisbon',
      transcription_model: 'small',
      start_with_windows: true,
    })
    expect(mudancas).toEqual({ timezone: 'Europe/Lisbon' })
  })

  it('rf22_booleano_da_tela_compara_com_o_texto_do_motor', () => {
    expect(
      mudancasAlteradas({ start_with_windows: 'true' }, { start_with_windows: false }),
    ).toEqual({
      start_with_windows: false,
    })
    expect(
      mudancasAlteradas({ start_with_windows: 'false' }, { start_with_windows: false }),
    ).toEqual({})
  })
})
