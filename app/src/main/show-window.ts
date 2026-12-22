// Primeira exibição da janela, criada com `show: false`. O Electron às vezes carrega a página e
// nunca emite `ready-to-show` (R10-11): a janela ficaria invisível para sempre. Por isso o fim do
// carregamento também mostra, e só o primeiro dos dois eventos vale, para não reabrir uma janela
// que o usuário já fechou para a bandeja.

export interface ShowableWindow {
  once(event: 'ready-to-show', listener: () => void): unknown
  webContents: { once(event: 'did-finish-load', listener: () => void): unknown }
  show(): void
}

export function showWhenLoaded(window: ShowableWindow, startHidden: boolean): void {
  if (startHidden) return
  let shown = false
  const showOnce = (): void => {
    if (shown) return
    shown = true
    window.show()
  }
  window.once('ready-to-show', showOnce)
  window.webContents.once('did-finish-load', showOnce)
}
