// @vitest-environment node
import { execFileSync } from 'node:child_process'
import { join } from 'node:path'
import { expect, test } from 'vitest'

// R6-flake: no processo main o `performance` global às vezes fica `undefined`, e aí todo `fetch`
// falha (o health check do motor nunca responde). Processo à parte: o `fetch` ainda não foi usado.
test('r6_flake: com o performance global indefinido, o fetch volta a funcionar', () => {
  // Script CommonJS: no modo ESM o Node carrega o `fetch` antes, e a falha não se reproduz.
  const modulo = join(__dirname, '../../src/main/global-performance.ts')
  const roteiro = `
    globalThis.performance = undefined
    require(${JSON.stringify(modulo)})
    const servidor = require('node:http').createServer((_pedido, resposta) => resposta.end('ok'))
    servidor.listen(0, '127.0.0.1', async () => {
      const resposta = await fetch('http://127.0.0.1:' + servidor.address().port)
      console.log(await resposta.text())
      servidor.close()
    })
  `
  const saida = execFileSync(process.execPath, ['--experimental-strip-types', '-e', roteiro], {
    encoding: 'utf8',
    timeout: 20_000,
  })

  expect(saida.trim()).toBe('ok')
})
