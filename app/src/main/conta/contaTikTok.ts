// Conta do TikTok (RF-07): OAuth pelo callback, `open_id` como ID externo e registro no motor.
// O token fica no cofre do main; o motor recebe só a conta (RN-08).
import type { MotorDaConta } from './contaYoutube'
import { adotarAntesDeConectar, type TokensPorConta } from './tokensPorConta'

/** Nome exibido: a identidade do TikTok não tem endpoint confirmado na doc lida (pendência em INTEGRACOES.md). */
export const NOME_CONTA_TIKTOK = 'Conta TikTok'

export interface OAuthDoTikTok {
  connect(): Promise<unknown>
  disconnect(): Promise<void>
  getAccessToken(): Promise<string>
  getOpenId(): Promise<string>
}

export class ContaTikTok {
  constructor(
    private readonly deps: {
      oauth: OAuthDoTikTok
      motor: () => MotorDaConta
      porConta?: TokensPorConta
    },
  ) {}

  async conectar() {
    await this.deps.oauth.connect()
    // Garante um token válido antes de registrar a conta.
    await this.deps.oauth.getAccessToken()
    const openId = await this.deps.oauth.getOpenId()
    if (this.deps.porConta) {
      await adotarAntesDeConectar(this.deps.porConta, this.deps.motor(), 'tiktok', openId)
    }
    const conta = await this.deps.motor().conectarConta({
      network: 'tiktok',
      display_name: NOME_CONTA_TIKTOK,
      external_id: openId,
    })
    this.deps.porConta?.adotar(conta)
    return conta
  }

  /** Access token válido para o motor publicar (RN-08); renova se preciso. */
  getAccessToken(): Promise<string> {
    return this.deps.oauth.getAccessToken()
  }

  async desconectar(id: number): Promise<void> {
    const motor = this.deps.motor()
    const conta = (await motor.listarContas()).find((c) => c.id === id)
    if (!conta) throw new Error('conta não encontrada')
    // O motor primeiro: se ele falhar, o token continua no cofre e a conta segue utilizável.
    await motor.desconectarConta(id)
    if (conta.network === 'tiktok') {
      await (this.deps.porConta
        ? this.deps.porConta.desconectar(conta)
        : this.deps.oauth.disconnect())
    }
  }
}
