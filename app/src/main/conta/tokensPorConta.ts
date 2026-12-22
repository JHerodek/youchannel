// Tokens por conta (RN-08, FC2-T10): cada conta tem a sua própria sessão OAuth no cofre, sob a
// chave `conta.<id>.<chave da rede>`, e o token entregue ao motor é sempre o da conta pedida.
// Assim duas contas da mesma rede não trocam de token.
import type { ContaDaRede } from '../../shared/ipc'
import type { VaultLike } from '../vault/vault'

export interface OAuthDeToken {
  getAccessToken(forcarRenovacao?: boolean): Promise<string>
  disconnect(): Promise<void>
}

export interface RedeDeToken {
  /** Chave onde o fluxo de conexão da rede grava os tokens no cofre. */
  chaveDoCofre: string
  /** Mantém a chave da rede após adotar (o Google da agenda a lê); as demais redes a apagam. */
  manterChaveDaRede?: boolean
  /** Cria o OAuth da rede lendo e gravando no cofre dado (o da conta; `undefined` no modo de teste). */
  criar(cofre: VaultLike | undefined): OAuthDeToken
}

export interface OpcoesTokensPorConta {
  /** `undefined` no modo de teste (e2e): sem cofre, nada a mover. */
  cofre: () => VaultLike | undefined
  redes: Record<string, RedeDeToken>
}

export function chaveDaConta(contaId: number, chave: string): string {
  return `conta.${contaId}.${chave}`
}

/** Cofre que só enxerga as chaves de uma conta. */
export function cofreDaConta(cofre: VaultLike, contaId: number): VaultLike {
  return {
    get: (chave) => cofre.get(chaveDaConta(contaId, chave)),
    set: (chave, valor) => cofre.set(chaveDaConta(contaId, chave), valor),
    delete: (chave) => cofre.delete(chaveDaConta(contaId, chave)),
  }
}

/**
 * Reconexão: passa os tokens novos para a conta antes de o motor marcá-la `conectada`. Senão a
 * entrega ainda lê o token antigo nesse intervalo, e a recusa dele derruba a conta (R12-35). Conta
 * nova não tem token antigo, e a desconectada não recebe token antes de o motor aceitar.
 */
export async function adotarAntesDeConectar(
  porConta: TokensPorConta,
  motor: { listarContas(): Promise<ContaDaRede[]> },
  network: ContaDaRede['network'],
  externalId: string,
): Promise<void> {
  const existente = (await motor.listarContas()).find(
    (c) => c.network === network && c.externalId === externalId && c.state !== 'desconectada',
  )
  if (existente) porConta.adotar(existente)
}

export class TokensPorConta {
  private readonly sessoes = new Map<number, OAuthDeToken>()

  constructor(private readonly opcoes: OpcoesTokensPorConta) {}

  /** Depois de conectar: passa os tokens recém-obtidos da chave da rede para a da conta. */
  adotar(conta: ContaDaRede): void {
    const cofre = this.opcoes.cofre()
    const rede = this.opcoes.redes[conta.network]
    if (!cofre || !rede) return
    const tokens = cofre.get(rede.chaveDoCofre)
    if (tokens === undefined) return
    cofre.set(chaveDaConta(conta.id, rede.chaveDoCofre), tokens)
    if (!rede.manterChaveDaRede) cofre.delete(rede.chaveDoCofre)
    this.sessoes.delete(conta.id)
  }

  /** Access token da conta (renova se preciso), lido só do cofre dela. */
  getAccessToken(conta: ContaDaRede, forcarRenovacao?: boolean): Promise<string> {
    return this.sessao(conta).getAccessToken(forcarRenovacao)
  }

  /** Desconecta só esta conta: os tokens das outras contas da rede ficam como estão. */
  async desconectar(conta: ContaDaRede): Promise<void> {
    await this.sessao(conta).disconnect()
    this.sessoes.delete(conta.id)
  }

  private sessao(conta: ContaDaRede): OAuthDeToken {
    let sessao = this.sessoes.get(conta.id)
    if (!sessao) {
      const rede = this.opcoes.redes[conta.network]
      if (!rede) throw new Error(`rede sem token: ${conta.network}`)
      const cofre = this.opcoes.cofre()
      sessao = rede.criar(cofre ? cofreDaConta(cofre, conta.id) : undefined)
      this.sessoes.set(conta.id, sessao)
    }
    return sessao
  }
}
