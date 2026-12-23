import { describe, expect, it, vi } from 'vitest'
import type { Menu, MenuItemConstructorOptions } from 'electron'
import {
  abreOcultoAoIniciar,
  CicloDeVida,
  ControladorDaBandeja,
  type BandejaLike,
  estadoDaBandeja,
  opcoesDeInicio,
} from '../../src/main/bandeja/bandeja'

const TEXTOS = {
  abrir: 'Abrir YouChannel',
  sair: 'Sair do YouChannel',
  dica: {
    iniciando: 'iniciando',
    pronto: 'pronto',
    falhou: 'falhou',
  },
  resultado: { publicado: 'publicado', falhou: 'falha' },
}

const ICONES = { normal: 'tray.png', publicado: 'ok.png', falhou: 'erro.png' }

function bandejaSimulada() {
  let clique: (() => void) | undefined
  const bandeja = {
    setImage: vi.fn(),
    setToolTip: vi.fn(),
    setContextMenu: vi.fn(),
    on: vi.fn((_evento: 'click', listener: () => void) => {
      clique = listener
      return bandeja
    }),
  }
  const disparar = () => clique?.()
  return { bandeja: bandeja as unknown as BandejaLike & typeof bandeja, mocks: bandeja, disparar }
}

const menuFalso = (modelo: MenuItemConstructorOptions[]) => ({ modelo }) as unknown as Menu

describe('rf15: início oculto e início com o Windows', () => {
  it('rf15_abre_oculto_quando_iniciado_com_argumento', () => {
    expect(abreOcultoAoIniciar(['electron', 'app', '--hidden'])).toBe(true)
    expect(abreOcultoAoIniciar(['electron', 'app'])).toBe(false)
  })

  it('rf15_inicio_com_windows_sempre_passa_hidden', () => {
    expect(opcoesDeInicio(true)).toEqual({ openAtLogin: true, args: ['--hidden'] })
    expect(opcoesDeInicio(false)).toEqual({ openAtLogin: false, args: ['--hidden'] })
  })
})

describe('rf15: ciclo de vida com a janela fechada', () => {
  it('rf15_fechar_janela_esconde_o_app_por_padrao', () => {
    expect(new CicloDeVida().aoFecharJanela()).toBe('ocultar')
  })

  it('rf15_sair_pela_bandeja_encerra_de_verdade', () => {
    const ciclo = new CicloDeVida()
    ciclo.sinalizarSaida()
    expect(ciclo.aoFecharJanela()).toBe('encerrar')
  })
})

describe('rf15: bandeja', () => {
  it('rf15_estado_do_motor_vira_estado_da_bandeja', () => {
    expect(estadoDaBandeja('ready')).toBe('pronto')
    expect(estadoDaBandeja('failed')).toBe('falhou')
    expect(estadoDaBandeja('starting')).toBe('iniciando')
  })

  it('rf15_menu_tem_abrir_e_sair_e_clique_abre_a_janela', () => {
    const { bandeja, mocks, disparar } = bandejaSimulada()
    const abrir = vi.fn()
    const sair = vi.fn()
    const controlador = new ControladorDaBandeja(
      bandeja,
      { abrir, sair },
      TEXTOS,
      menuFalso,
      ICONES,
    )

    controlador.iniciar()
    disparar()

    expect(abrir).toHaveBeenCalledTimes(1)
    const menu = mocks.setContextMenu.mock.calls[0]?.[0] as unknown as {
      modelo: MenuItemConstructorOptions[]
    }
    const itens = menu.modelo.filter((item) => item.label)
    expect(itens.map((item) => item.label)).toEqual(['Abrir YouChannel', 'Sair do YouChannel'])
    itens[1]?.click?.({} as never, undefined as never, {} as never)
    expect(sair).toHaveBeenCalledTimes(1)
  })

  it('rf15_dica_da_bandeja_acompanha_o_estado_do_motor', () => {
    const { bandeja, mocks } = bandejaSimulada()
    const controlador = new ControladorDaBandeja(
      bandeja,
      { abrir: vi.fn(), sair: vi.fn() },
      TEXTOS,
      menuFalso,
      ICONES,
    )

    controlador.iniciar()
    controlador.atualizarEstado('pronto')

    expect(mocks.setToolTip).toHaveBeenLastCalledWith('pronto')
  })
})
