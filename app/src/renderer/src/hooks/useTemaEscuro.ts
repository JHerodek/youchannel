import { useEffect, useState } from 'react'

const CONSULTA_TEMA_ESCURO = '(prefers-color-scheme: dark)'

function consultarTemaEscuro(): MediaQueryList | undefined {
  return typeof window.matchMedia === 'function'
    ? window.matchMedia(CONSULTA_TEMA_ESCURO)
    : undefined
}

// Tema atual do sistema operacional. A escolha de tema do usuário chega com F2-4-T04.
export function useTemaEscuro(): boolean {
  const [escuro, setEscuro] = useState(() => consultarTemaEscuro()?.matches ?? false)

  useEffect(() => {
    const consulta = consultarTemaEscuro()
    if (!consulta) return
    const mudou = (evento: MediaQueryListEvent): void => setEscuro(evento.matches)
    consulta.addEventListener('change', mudou)
    return () => consulta.removeEventListener('change', mudou)
  }, [])

  return escuro
}
