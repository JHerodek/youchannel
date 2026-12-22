// Importado antes de tudo no processo main (R6-flake). O `performance` global do Node é criado no
// primeiro acesso e, no Electron, às vezes fica `undefined` de vez (visto sob o Playwright). O
// `fetch` do Node lê `performance.markResourceTiming` ao carregar: sem o global, todo `fetch` do
// main falha e o motor saudável é dado como "não respondeu". Fixar o valor evita o primeiro acesso.
import { performance } from 'node:perf_hooks'

Object.defineProperty(globalThis, 'performance', {
  value: performance,
  configurable: true,
  enumerable: true,
  writable: true,
})
