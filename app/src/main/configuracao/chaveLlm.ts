// Chave do LLM (RF-22, RN-08): testada no motor antes de guardar; guardada no cofre do main;
// entregue ao motor só em memória. Nunca vai ao SQLite, a log ou a arquivo.
export interface CofreDaChave {
  get(chave: string): string | undefined
  set(chave: string, valor: string): void
}

export interface MotorDaChave {
  testarChaveLlm(provedor: string, modelo: string | null, chave: string): Promise<void>
  definirChaveLlm(chave: string, provedor: string): Promise<void>
}

export function chaveNoCofre(provedor: string): string {
  return `llm.${provedor}`
}

/** Testa a chave; só se passar ela é guardada no cofre e entregue ao motor. */
export async function salvarChaveLlm(
  deps: { cofre: CofreDaChave; motor: MotorDaChave },
  provedor: string,
  modelo: string | null,
  chave: string,
): Promise<void> {
  await deps.motor.testarChaveLlm(provedor, modelo, chave)
  deps.cofre.set(chaveNoCofre(provedor), chave)
  await deps.motor.definirChaveLlm(chave, provedor)
}

/** Ao subir o motor, entrega a chave guardada do provedor escolhido. Sem chave, não faz nada. */
export async function entregarChaveSalva(
  deps: { cofre: CofreDaChave; motor: MotorDaChave },
  provedor: string,
): Promise<boolean> {
  const chave = deps.cofre.get(chaveNoCofre(provedor))
  if (!chave) return false
  await deps.motor.definirChaveLlm(chave, provedor)
  return true
}

/** Depois de gravar as Configurações: se o provedor mudou, entrega a chave guardada dele. */
export async function reentregarAoTrocarProvedor(
  deps: { cofre: CofreDaChave; motor: MotorDaChave },
  mudancas: Record<string, unknown>,
): Promise<void> {
  const provedor = mudancas['llm_provider']
  if (typeof provedor === 'string') await entregarChaveSalva(deps, provedor)
}
