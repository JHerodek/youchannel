// Retorno do serviço de callback (RN-15) ao loopback do app. Compartilhado pelas redes que usam o
// Worker (Meta e TikTok). O `state` é `<nonce>.<porta>`; o retorno é lido uma vez e o navegador é
// redirecionado (302) para `/concluido`, sem parâmetros: os tokens saem da barra de endereço.
import type { Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import { TEXTOS_MAIN } from '../textos'

export const ROTA_CALLBACK = '/callback'
export const ROTA_CONCLUIDO = '/concluido'

export type CodigoDeRetorno = 'negado' | 'estado_invalido' | 'troca_falhou' | 'tempo_esgotado'

export class ErroDeRetorno extends Error {
  constructor(
    message: string,
    readonly codigo: CodigoDeRetorno,
  ) {
    super(message)
    this.name = 'ErroDeRetorno'
  }
}

/** Abre o loopback numa porta livre de 127.0.0.1. */
export function ouvir(servidor: Server): Promise<number> {
  return new Promise((resolve, reject) => {
    servidor.once('error', reject)
    servidor.listen(0, '127.0.0.1', () => resolve((servidor.address() as AddressInfo).port))
  })
}

/**
 * Espera o retorno do Worker. Aceita só o caminho de callback e um `state` com o nonce gerado,
 * uma vez. Devolve os parâmetros recebidos (`access_token`, `refresh_token`, …) ou rejeita com
 * `ErroDeRetorno`. Fecha o loopback depois da página final, ou já no timeout.
 */
export function esperarRetornoDoWorker(
  servidor: Server,
  nonce: string,
  timeoutMs: number,
  pausaFinalMs: number,
  criarErro: (mensagem: string, codigo: CodigoDeRetorno) => Error,
): Promise<Record<string, string>> {
  return new Promise((resolve, reject) => {
    let recebido = false
    const fechaDepois = (): void => {
      setTimeout(() => servidor.close(), pausaFinalMs).unref()
    }
    const timer = setTimeout(() => {
      servidor.close()
      reject(criarErro('Tempo esgotado esperando o consentimento.', 'tempo_esgotado'))
    }, timeoutMs)
    servidor.once('close', () => clearTimeout(timer))
    servidor.on('request', (req, res) => {
      const url = new URL(req.url ?? '/', 'http://127.0.0.1')
      if (url.pathname === ROTA_CONCLUIDO) {
        res.writeHead(200, {
          'Content-Type': 'text/plain; charset=utf-8',
          'Cache-Control': 'no-store',
        })
        res.end(TEXTOS_MAIN.oauth.paginaRetorno)
        return
      }
      if (url.pathname !== ROTA_CALLBACK || recebido) {
        res.writeHead(404, { 'Cache-Control': 'no-store' })
        res.end()
        return
      }
      recebido = true
      const dados = Object.fromEntries(url.searchParams)
      res.writeHead(302, {
        Location: ROTA_CONCLUIDO,
        'Cache-Control': 'no-store',
        'Referrer-Policy': 'no-referrer',
      })
      res.end()
      clearTimeout(timer)
      fechaDepois()
      if (typeof dados.state !== 'string' || !dados.state.startsWith(`${nonce}.`)) {
        return reject(criarErro('Retorno inválido.', 'estado_invalido'))
      }
      if (dados.erro) {
        const negado = dados.erro === 'access_denied'
        return reject(
          criarErro('O consentimento não foi concluído.', negado ? 'negado' : 'troca_falhou'),
        )
      }
      resolve(dados)
    })
  })
}
