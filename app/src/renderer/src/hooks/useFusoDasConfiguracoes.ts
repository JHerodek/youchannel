import { useEffect, useState } from 'react'
import { EVENTO_CONFIGURACOES_SALVAS } from '../features/settings/eventoDeConfiguracoes'

/** Fuso das Configurações que não definem um (igual ao do Calendário e ao do motor). */
const FUSO_PADRAO = 'America/Sao_Paulo'

/** Intervalo entre novas tentativas de ler o fuso enquanto o motor não responde. */
const INTERVALO_LEITURA_MS = 1000

/**
 * Fuso das Configurações (RN-09); null até ser lido. O motor pode ainda não estar pronto: tenta até
 * ler, e relê quando as Configurações são salvas.
 */
export function useFusoDasConfiguracoes(): string | null {
  const [fuso, setFuso] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    let leitura = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    const ler = async (atual: number): Promise<void> => {
      try {
        const configuracoes = await window.youchannel.lerConfiguracoes()
        if (ativo && atual === leitura) setFuso(configuracoes.values.timezone || FUSO_PADRAO)
      } catch {
        if (ativo && atual === leitura) {
          timer = setTimeout(() => void ler(atual), INTERVALO_LEITURA_MS)
        }
      }
    }
    const reler = (): void => {
      clearTimeout(timer)
      setFuso(null)
      void ler(++leitura)
    }
    void ler(leitura)
    window.addEventListener(EVENTO_CONFIGURACOES_SALVAS, reler)
    return () => {
      ativo = false
      clearTimeout(timer)
      window.removeEventListener(EVENTO_CONFIGURACOES_SALVAS, reler)
    }
  }, [])

  return fuso
}
