import { EventEmitter } from 'node:events'
import { describe, expect, it, vi } from 'vitest'
import { showWhenLoaded } from '../../src/main/show-window'

function fakeWindow() {
  return Object.assign(new EventEmitter(), {
    webContents: new EventEmitter(),
    show: vi.fn(),
  })
}

describe('showWhenLoaded', () => {
  it('R10-11: mostra a janela quando a página carrega e o ready-to-show não dispara', () => {
    const window = fakeWindow()
    showWhenLoaded(window, false)

    window.webContents.emit('did-finish-load')

    expect(window.show).toHaveBeenCalledTimes(1)
  })

  it('mostra uma vez só, sem reabrir a janela escondida na bandeja', () => {
    const window = fakeWindow()
    showWhenLoaded(window, false)

    window.emit('ready-to-show')
    window.webContents.emit('did-finish-load')
    window.webContents.emit('did-finish-load')

    expect(window.show).toHaveBeenCalledTimes(1)
  })

  it('rf15: início oculto continua só na bandeja', () => {
    const window = fakeWindow()
    showWhenLoaded(window, true)

    window.emit('ready-to-show')
    window.webContents.emit('did-finish-load')

    expect(window.show).not.toHaveBeenCalled()
  })
})
