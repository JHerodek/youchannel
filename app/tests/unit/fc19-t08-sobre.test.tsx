// @vitest-environment jsdom
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { YouChannelApi } from '../../src/shared/ipc'
import { App } from '../../src/renderer/src/App'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
  Reflect.deleteProperty(window, 'matchMedia')
})

/** Só a versão responde; as demais consultas dos painéis ficam pendentes. */
function instalarApi(getVersion: YouChannelApi['getVersion']): void {
  const pendente = () => new Promise(() => undefined)
  window.youchannel = new Proxy(
    { getVersion, onEngineStatusChanged: () => () => undefined } as Record<string, unknown>,
    { get: (alvo, nome: string) => alvo[nome] ?? pendente },
  ) as unknown as YouChannelApi
}

function instalarTema(escuro: boolean): void {
  window.matchMedia = vi.fn(() => ({
    matches: escuro,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia
}

describe('RF-29: seção "Sobre" com o logo completo, o nome e a versão', () => {
  it.each([
    ['claro', false, 'logo-fundo-claro'],
    ['escuro', true, 'logo-fundo-escuro'],
  ])('test_rf29 mostra o logo do tema %s e a versão', async (_tema, escuro, arquivo) => {
    instalarTema(escuro)
    instalarApi(vi.fn().mockResolvedValue({ version: '1.2.3' }))

    render(<App />)

    const sobre = within(screen.getByRole('region', { name: TEXTOS.sobre.titulo }))
    expect(sobre.getByAltText(TEXTOS.sobre.logoAlt).getAttribute('src')).toContain(arquivo)
    expect(await sobre.findByText(TEXTOS.sobre.appEVersao('1.2.3'))).toBeTruthy()
  })

  it('test_rf29 mostra o nome do app quando a versão não pode ser lida', async () => {
    instalarApi(vi.fn().mockRejectedValue(new Error('boom')))

    render(<App />)

    await screen.findByText(TEXTOS.erroVersao)
    const sobre = within(screen.getByRole('region', { name: TEXTOS.sobre.titulo }))
    expect(sobre.getByText(TEXTOS.sobre.app)).toBeTruthy()
  })
})
