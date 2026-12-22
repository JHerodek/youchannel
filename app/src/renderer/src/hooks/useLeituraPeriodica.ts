import { useCallback, useEffect, useRef, useState } from 'react'

/** Intervalo entre novas tentativas enquanto o motor não responde. */
export const INTERVALO_RETENTATIVA_MS = 1000
/** Intervalo entre releituras: o que o motor coleta ou analisa aparece sem recarregar a janela. */
export const INTERVALO_RELEITURA_MS = 5000

interface LeituraPeriodica<T> {
  /** Último resultado lido com sucesso; uma falha posterior não o apaga. */
  dados: T | null
  falhou: boolean
  tentarDeNovo: () => void
  /** Muda o dado na tela e descarta a resposta de uma leitura iniciada antes. */
  alterar: (mudar: (atual: T) => T) => void
}

/**
 * Lê o motor ao montar, repete até conseguir e relê periodicamente. `ler` precisa ser estável
 * (`useCallback`): quando muda, a leitura recomeça e as respostas da anterior são descartadas.
 */
export function useLeituraPeriodica<T>(ler: () => Promise<T>): LeituraPeriodica<T> {
  const [dados, setDados] = useState<T | null>(null)
  const [falhou, setFalhou] = useState(false)
  const [tentativa, setTentativa] = useState(0)
  const versaoLocal = useRef(0)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const consultar = async (): Promise<void> => {
      const versao = versaoLocal.current
      let espera = INTERVALO_RELEITURA_MS
      try {
        const resultado = await ler()
        if (!ativo) return
        if (versao === versaoLocal.current) setDados(() => resultado)
        setFalhou(false)
      } catch {
        if (!ativo) return
        setFalhou(true)
        espera = INTERVALO_RETENTATIVA_MS
      }
      timer = setTimeout(() => void consultar(), espera)
    }
    void consultar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [ler, tentativa])

  const tentarDeNovo = useCallback(() => setTentativa((n) => n + 1), [])

  const alterar = useCallback((mudar: (atual: T) => T) => {
    versaoLocal.current += 1
    setDados((atual) => (atual === null ? null : mudar(atual)))
  }, [])

  return { dados, falhou, tentarDeNovo, alterar }
}
