import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const resource = (caminho: string): string =>
  fileURLToPath(new URL(`../../resources/${caminho}`, import.meta.url))

function icoSizes(caminho: string): number[] {
  const dados = readFileSync(resource(caminho))
  const quantidade = dados.readUInt16LE(4)
  // Largura 0 no cabeçalho do ICO significa 256 px.
  return Array.from({ length: quantidade }, (_, i) => dados[6 + 16 * i] || 256).sort(
    (a, b) => a - b,
  )
}

function pngSize(caminho: string): { largura: number; altura: number } {
  const dados = readFileSync(resource(caminho))
  return { largura: dados.readUInt32BE(16), altura: dados.readUInt32BE(20) }
}

describe('RF-29: identidade visual do app', () => {
  it('o .ico contém 16, 32, 48 e 256 px', () => {
    expect(icoSizes('icon.ico')).toEqual([16, 32, 48, 256])
  })

  it('o PNG da janela tem 256 px e o da bandeja tem 32 px, só com o símbolo', () => {
    expect(pngSize('icon.png')).toEqual({ largura: 256, altura: 256 })
    expect(pngSize('tray.png')).toEqual({ largura: 32, altura: 32 })
  })

  it('os logos completos estão nas duas variantes em app/resources/brand', () => {
    expect(readFileSync(resource('brand/logo-fundo-claro.webp')).length).toBeGreaterThan(0)
    expect(readFileSync(resource('brand/logo-fundo-escuro.webp')).length).toBeGreaterThan(0)
  })
})

describe('RN-17: cores da marca como tokens do tema', () => {
  it('define as quatro cores da marca no tema Tailwind', () => {
    const css = readFileSync(
      fileURLToPath(new URL('../../src/renderer/src/index.css', import.meta.url)),
      'utf-8',
    )
    expect(css).toContain('--color-marca-rosa: #ff3265')
    expect(css).toContain('--color-marca-roxo: #822bff')
    expect(css).toContain('--color-marca-texto: #101b2e')
    expect(css).toContain('--color-marca-fundo-escuro: #0b0f1a')
  })
})
