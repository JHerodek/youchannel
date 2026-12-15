// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../../src/renderer/src/App'
import { TEXTOS } from '../../src/renderer/src/lib/strings'

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(window, 'youchannel')
})

describe('RNF-11: tela mínima do app com textos centralizados', () => {
  it('mostra o título e a versão vinda do main pelo preload', async () => {
    window.youchannel = { getVersion: vi.fn().mockResolvedValue({ version: '0.1.0' }) }

    render(<App />)

    expect(screen.getByText(TEXTOS.titulo)).toBeTruthy()
    expect(await screen.findByText(TEXTOS.versao('0.1.0'))).toBeTruthy()
  })

  it('mostra erro em português quando o canal falha', async () => {
    window.youchannel = { getVersion: vi.fn().mockRejectedValue(new Error('boom')) }

    render(<App />)

    await waitFor(() => expect(screen.getByText(TEXTOS.erroVersao)).toBeTruthy())
  })
})
