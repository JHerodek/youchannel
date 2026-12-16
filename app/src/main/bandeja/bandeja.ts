// Bandeja do sistema e ciclo de vida em segundo plano (RF-15): fechar a janela esconde o app,
// que segue na bandeja com o motor de pé. Sair só pelo menu da bandeja ou pelo sistema.
// Módulo puro: recebe a bandeja e o menu por parâmetro, então roda sem Electron.

import type { Menu, MenuItemConstructorOptions } from 'electron'

/** Argumento que o início com o Windows passa: abre só na bandeja, sem a janela. */
export const ARGUMENTO_OCULTO = '--hidden'

export type EstadoDoMotorNaBandeja = 'iniciando' | 'pronto' | 'falhou'

export interface TextosDaBandeja {
  abrir: string
  sair: string
  dica: Record<EstadoDoMotorNaBandeja, string>
}

export function abreOcultoAoIniciar(argv: readonly string[]): boolean {
  return argv.includes(ARGUMENTO_OCULTO)
}

/** Traduz o estado do motor (EngineStatusStore) para o que a bandeja mostra. */
export function estadoDaBandeja(estadoDoMotor: string): EstadoDoMotorNaBandeja {
  if (estadoDoMotor === 'ready') return 'pronto'
  if (estadoDoMotor === 'failed') return 'falhou'
  return 'iniciando'
}

export interface OpcoesDeInicio {
  openAtLogin: boolean
  args: string[]
}

/** Início com o Windows: sempre com `--hidden`, para o app abrir só na bandeja (RF-15). */
export function opcoesDeInicio(ativo: boolean): OpcoesDeInicio {
  return { openAtLogin: ativo, args: [ARGUMENTO_OCULTO] }
}

export class CicloDeVida {
  private saindo = false

  /** Marca que a saída é intencional (menu "Sair" ou encerramento pelo sistema). */
  sinalizarSaida(): void {
    this.saindo = true
  }

  /** Ao pedido de fechar a janela: esconde, a não ser que o app esteja saindo. */
  aoFecharJanela(): 'ocultar' | 'encerrar' {
    return this.saindo ? 'encerrar' : 'ocultar'
  }
}

/** Subconjunto do `Tray` do Electron usado pelo controlador. */
export interface BandejaLike {
  setToolTip(texto: string): void
  setContextMenu(menu: Menu | null): void
  on(evento: 'click', listener: () => void): unknown
}

export interface AcoesDaBandeja {
  abrir: () => void
  sair: () => void
}

export class ControladorDaBandeja {
  constructor(
    private readonly bandeja: BandejaLike,
    private readonly acoes: AcoesDaBandeja,
    private readonly textos: TextosDaBandeja,
    private readonly construirMenu: (modelo: MenuItemConstructorOptions[]) => Menu,
  ) {}

  /** Clique no ícone abre a janela; o menu tem "Abrir" e "Sair". */
  iniciar(): void {
    this.bandeja.setContextMenu(this.construirMenu(this.modeloDoMenu()))
    this.bandeja.on('click', () => this.acoes.abrir())
    this.atualizarEstado('iniciando')
  }

  atualizarEstado(estado: EstadoDoMotorNaBandeja): void {
    this.bandeja.setToolTip(this.textos.dica[estado])
  }

  modeloDoMenu(): MenuItemConstructorOptions[] {
    return [
      { label: this.textos.abrir, click: () => this.acoes.abrir() },
      { type: 'separator' },
      { label: this.textos.sair, click: () => this.acoes.sair() },
    ]
  }
}
