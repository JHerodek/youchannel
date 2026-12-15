import { useEffect, useState } from 'react'
import { TEXTOS } from './lib/strings'

export function App() {
  const [versao, setVersao] = useState<string | null>(null)
  const [falhou, setFalhou] = useState(false)

  useEffect(() => {
    window.youchannel
      .getVersion()
      .then((resultado) => setVersao(resultado.version))
      .catch(() => setFalhou(true))
  }, [])

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-2 p-8">
      <h1 className="text-2xl font-semibold">{TEXTOS.titulo}</h1>
      {versao !== null && <p className="text-sm text-neutral-500">{TEXTOS.versao(versao)}</p>}
      {falhou && <p className="text-sm text-red-600">{TEXTOS.erroVersao}</p>}
    </main>
  )
}
