import { describe, expect, it } from 'vitest'
import {
  caminhosArrastados,
  jobEstaConcluido,
} from '../../src/renderer/src/features/import/importacao'
import { validaCaminhos, validaJobId, MAX_CAMINHOS_POR_IMPORTACAO } from '../../src/shared/ipc'

describe('importação na tela (RF-01)', () => {
  it('rf01_arrastar_pasta: caminhos reais de arquivos e pastas, sem repetição nem vazios', () => {
    const arquivos = [
      new File(['a'], 'a.mp4'),
      new File(['b'], 'b.mp4'),
      new File(['a'], 'duplicado.mp4'),
      new File([], 'sem-caminho.mp4'),
    ]
    const caminhos = {
      'a.mp4': '/videos/a.mp4',
      'b.mp4': '/videos/b.mp4',
      'duplicado.mp4': '/videos/a.mp4',
      'sem-caminho.mp4': '',
    }
    const resultado = caminhosArrastados(arquivos, (f) => caminhos[f.name as keyof typeof caminhos])
    expect(resultado).toEqual(['/videos/a.mp4', '/videos/b.mp4'])
  })

  it('considera concluído só o estado final do job', () => {
    expect(jobEstaConcluido({ state: 'concluido' })).toBe(true)
    expect(jobEstaConcluido({ state: 'falhou' })).toBe(true)
    expect(jobEstaConcluido({ state: 'em_execucao' })).toBe(false)
  })
})

describe('validação da entrada IPC (main)', () => {
  it('aceita uma lista de caminhos não vazia', () => {
    expect(validaCaminhos([['/videos/a.mp4']])).toEqual(['/videos/a.mp4'])
  })

  it('rejeita lista vazia, item sem texto, tipo errado e excesso', () => {
    expect(() => validaCaminhos([[]])).toThrow('inválida')
    expect(() => validaCaminhos([['  ']])).toThrow('inválida')
    expect(() => validaCaminhos([[1]])).toThrow('inválida')
    expect(() => validaCaminhos(['/x.mp4'])).toThrow('inválida')
    const muitos = Array.from({ length: MAX_CAMINHOS_POR_IMPORTACAO + 1 }, (_, i) => `/v${i}.mp4`)
    expect(() => validaCaminhos([muitos])).toThrow('inválida')
    expect(() => validaCaminhos([])).toThrow('espera uma lista')
  })

  it('aceita só ID de job inteiro positivo', () => {
    expect(validaJobId([7])).toBe(7)
    expect(() => validaJobId([0])).toThrow('inválido')
    expect(() => validaJobId([1.5])).toThrow('inválido')
    expect(() => validaJobId(['7'])).toThrow('inválido')
    expect(() => validaJobId([])).toThrow('espera o ID')
  })
})
