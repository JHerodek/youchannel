import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it, vi } from 'vitest'
import type { Menu } from 'electron'
import {
  ControladorDaBandeja,
  estadoDoResultado,
  type BandejaLike,
} from '../../src/main/bandeja/bandeja'
import { TEXTOS_MAIN } from '../../src/main/textos'

const ICONES = { normal: 'tray.png', publicado: 'ok.png', falhou: 'erro.png' }

function controladorSimulado() {
  const bandeja = {
    setImage: vi.fn(),
    setToolTip: vi.fn(),
    setContextMenu: vi.fn(),
    on: vi.fn(),
  }
  const controlador = new ControladorDaBandeja(
    bandeja as unknown as BandejaLike,
    { abrir: vi.fn(), sair: vi.fn() },
    TEXTOS_MAIN.bandeja,
    () => ({}) as Menu,
    ICONES,
  )
  controlador.iniciar()
  return { controlador, bandeja }
}

describe('rf15: ícone da bandeja indica o resultado da publicação', () => {
  it('rf15_aviso_de_publicacao_vira_estado_do_icone', () => {
    expect(estadoDoResultado('concluida')).toBe('publicado')
    expect(estadoDoResultado('falha')).toBe('falhou')
    expect(estadoDoResultado('atrasada')).toBeNull()
    expect(estadoDoResultado('requer_acao')).toBe('falhou')
  })

  it.each([
    ['concluida', 'ok.png', TEXTOS_MAIN.bandeja.resultado.publicado],
    ['falha', 'erro.png', TEXTOS_MAIN.bandeja.resultado.falhou],
  ] as const)('rf15_%s_troca_icone_e_dica', (tipo, icone, dica) => {
    const { controlador, bandeja } = controladorSimulado()
    controlador.registrarPublicacao(tipo)
    expect(bandeja.setImage).toHaveBeenLastCalledWith(icone)
    expect(bandeja.setToolTip).toHaveBeenLastCalledWith(dica)
  })

  it('rf15_resultado_fica_ate_a_janela_ser_aberta', () => {
    const { controlador, bandeja } = controladorSimulado()
    controlador.atualizarEstado('pronto')
    controlador.registrarPublicacao('falha')

    controlador.atualizarEstado('iniciando')
    controlador.registrarPublicacao('atrasada')
    expect(bandeja.setImage).toHaveBeenLastCalledWith('erro.png')
    expect(bandeja.setToolTip).toHaveBeenLastCalledWith(TEXTOS_MAIN.bandeja.resultado.falhou)

    controlador.janelaAberta()
    expect(bandeja.setImage).toHaveBeenLastCalledWith('tray.png')
    expect(bandeja.setToolTip).toHaveBeenLastCalledWith(TEXTOS_MAIN.bandeja.dica.iniciando)
  })

  it('rf15_falha_prevalece_sobre_sucesso_ate_a_janela_abrir', () => {
    const { controlador, bandeja } = controladorSimulado()
    controlador.registrarPublicacao('falha')
    controlador.registrarPublicacao('concluida')
    expect(bandeja.setImage).toHaveBeenLastCalledWith('erro.png')
    expect(bandeja.setToolTip).toHaveBeenLastCalledWith(TEXTOS_MAIN.bandeja.resultado.falhou)
  })

  it('rf15_conta_que_requer_acao_marca_falha', () => {
    const { controlador, bandeja } = controladorSimulado()
    controlador.registrarPublicacao('requer_acao')
    expect(bandeja.setImage).toHaveBeenLastCalledWith('erro.png')
  })

  it('rf15_icones_de_resultado_existem_e_diferem_do_normal', () => {
    const ler = (nome: string) => readFileSync(join(__dirname, '../../resources', nome))
    for (const nome of ['tray-publicado.png', 'tray-falhou.png']) {
      expect(existsSync(join(__dirname, '../../resources', nome))).toBe(true)
      expect(ler(nome).equals(ler('tray.png'))).toBe(false)
    }
    expect(ler('tray-publicado.png').equals(ler('tray-falhou.png'))).toBe(false)
  })
})
