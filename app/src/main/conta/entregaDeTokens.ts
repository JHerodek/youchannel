// Entrega dos tokens das redes ao motor (RN-08): o main lê o cofre, renova se preciso e empurra o
// access token de cada conta para a memória do motor, que publica em segundo plano. Nunca vai ao SQLite, a log
// ou a arquivo.
import type { ContaDaRede } from '../../shared/ipc'
import { renovacaoPerdida } from './renovacaoPerdida'

/** Validade informada ao motor: curta, para ele esperar o próximo envio em vez de usar token velho. */
export const VALIDADE_DO_TOKEN_MS = 50_000
export const INTERVALO_DA_ENTREGA_MS = 20_000
/** Teto por etapa de cada conta (renovar e entregar): uma travada não segura as outras. */
export const LIMITE_POR_CONTA_MS = 10_000

export interface FonteDeToken {
  /** Token da conta indicada (não o da rede): cada conta tem o seu (FC2-T10). */
  /** `forcarRenovacao`: a rede recusou o token guardado, mesmo dentro da validade (R17-03). */
  getAccessToken(conta: ContaDaRede, forcarRenovacao?: boolean): Promise<string>
}

export interface MotorDaEntrega {
  listarContas(): Promise<ContaDaRede[]>
  definirTokenDaConta(
    id: number,
    token: string,
    expiraEm: string,
    renovado?: boolean,
  ): Promise<void>
  /** Renovação perdida: a conta passa a `requer_acao` e as publicações pendentes pedem ação (R5-B5). */
  marcarContaRequerAcao?(id: number): Promise<void>
}

export interface OpcoesDaEntrega {
  motor: () => MotorDaEntrega
  fontes: Partial<Record<string, FonteDeToken>>
  registrar: (mensagem: string) => void
  agora?: () => number
  intervaloMs?: number
}

function comLimite<T>(promessa: Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const limite = setTimeout(
      () => reject(new Error(`sem resposta em ${LIMITE_POR_CONTA_MS} ms`)),
      LIMITE_POR_CONTA_MS,
    )
    promessa.then(resolve, reject).finally(() => clearTimeout(limite))
  })
}

export class EntregadorDeTokens {
  private timer: ReturnType<typeof setInterval> | null = null
  private emCurso = false
  /** Renovações que ainda não terminaram, por conta. */
  private readonly renovacoes = new Map<number, Promise<string>>()

  constructor(private readonly opcoes: OpcoesDaEntrega) {}

  /** Um ciclo: empurra o token de cada conta conectada. Falha de uma conta não para as outras. */
  async ciclo(): Promise<number> {
    if (this.emCurso) return 0
    this.emCurso = true
    let entregues = 0
    try {
      const motor = this.opcoes.motor()
      const agora = this.opcoes.agora ?? Date.now
      const contas = await motor.listarContas()
      for (const conta of contas) {
        const fonte = this.opcoes.fontes[conta.network]
        if (!fonte || conta.state !== 'conectada') continue
        try {
          const token = await comLimite(this.renovar(fonte, conta))
          const expiraEm = new Date(agora() + VALIDADE_DO_TOKEN_MS).toISOString()
          if (conta.tokenRecusado) {
            await comLimite(motor.definirTokenDaConta(conta.id, token, expiraEm, true))
          } else {
            await comLimite(motor.definirTokenDaConta(conta.id, token, expiraEm))
          }
          entregues += 1
        } catch (erro) {
          this.opcoes.registrar(`token de ${conta.network} não entregue ao motor: ${String(erro)}`)
          if (renovacaoPerdida(erro)) await this.marcarRequerAcao(motor, conta)
        }
      }
    } catch (erro) {
      this.opcoes.registrar(`falha ao entregar tokens ao motor: ${String(erro)}`)
    } finally {
      this.emCurso = false
    }
    return entregues
  }

  /**
   * Reaproveita a renovação ainda em curso: outra em paralelo gastaria o mesmo refresh token, e a
   * recusa da segunda marcaria a conta como `requer_acao`.
   */
  private renovar(fonte: FonteDeToken, conta: ContaDaRede): Promise<string> {
    let renovacao = this.renovacoes.get(conta.id)
    if (!renovacao) {
      renovacao = (
        conta.tokenRecusado ? fonte.getAccessToken(conta, true) : fonte.getAccessToken(conta)
      ).finally(() => this.renovacoes.delete(conta.id))
      this.renovacoes.set(conta.id, renovacao)
    }
    return renovacao
  }

  private async marcarRequerAcao(motor: MotorDaEntrega, conta: ContaDaRede): Promise<void> {
    try {
      await motor.marcarContaRequerAcao?.(conta.id)
    } catch (erro) {
      this.opcoes.registrar(
        `conta de ${conta.network} não marcada como requer ação: ${String(erro)}`,
      )
    }
  }

  iniciar(): void {
    if (this.timer !== null) return
    void this.ciclo()
    this.timer = setInterval(
      () => void this.ciclo(),
      this.opcoes.intervaloMs ?? INTERVALO_DA_ENTREGA_MS,
    )
  }

  parar(): void {
    if (this.timer === null) return
    clearInterval(this.timer)
    this.timer = null
  }
}
