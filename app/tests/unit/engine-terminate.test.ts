import { describe, expect, it } from 'vitest'
import { stopProcessTree, taskkillArgs } from '../../src/main/engine/terminate'

function fakeClock() {
  let clock = 0
  return {
    now: () => clock,
    sleep: (ms: number) => {
      clock += ms
      return Promise.resolve()
    },
  }
}

describe('FC1-T22 encerramento do motor sem FFmpeg órfão', () => {
  it('fc1_t22_taskkill_usa_lista_de_argumentos_com_arvore_e_forca', () => {
    expect(taskkillArgs(4321)).toEqual(['/PID', '4321', '/T', '/F'])
  })

  it('fc1_t22_pede_saida_gracioso_e_nao_mata_a_arvore_se_o_motor_sai_a_tempo', async () => {
    const clock = fakeClock()
    const calls: string[] = []
    let exited = false
    await stopProcessTree({
      requestExit: () => {
        calls.push('graceful')
        exited = true
      },
      hasExited: () => exited,
      killTree: () => calls.push('killTree'),
      graceMs: 5000,
      pollMs: 100,
      ...clock,
    })
    expect(calls).toEqual(['graceful'])
  })

  it('fc1_t22_mata_a_arvore_como_ultimo_recurso_se_o_motor_nao_sai', async () => {
    const clock = fakeClock()
    const calls: string[] = []
    await stopProcessTree({
      requestExit: () => calls.push('graceful'),
      hasExited: () => false,
      killTree: () => calls.push('killTree'),
      graceMs: 5000,
      pollMs: 100,
      ...clock,
    })
    expect(calls).toEqual(['graceful', 'killTree'])
    expect(clock.now()).toBeGreaterThanOrEqual(5000)
  })
})
