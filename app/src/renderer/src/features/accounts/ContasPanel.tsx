import { useEffect, useState } from 'react'
import type { ContaDaRede } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'

/** Intervalo entre novas tentativas enquanto o motor não responde. */
export const INTERVALO_CONTAS_MS = 1000

/** Tela Contas (RF-07): conectar e desconectar YouTube e Instagram. O token nunca aparece aqui. */
export function ContasPanel() {
  const textos = TEXTOS.contas
  const [contas, setContas] = useState<ContaDaRede[] | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    // O motor pode ainda não estar pronto na abertura: tenta de novo até carregar.
    const carregar = async (): Promise<void> => {
      try {
        const lista = await window.youchannel.listarContas()
        if (!ativo) return
        setContas(lista)
        setErro(null)
      } catch {
        if (!ativo) return
        setErro(textos.erroLista)
        timer = setTimeout(() => void carregar(), INTERVALO_CONTAS_MS)
      }
    }
    void carregar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [textos.erroLista])

  async function conectarComRede(conectar: () => Promise<ContaDaRede>): Promise<void> {
    try {
      const nova = await conectar()
      setContas((atual) => [...(atual ?? []).filter((c) => c.id !== nova.id), nova])
      setErro(null)
    } catch {
      setErro(textos.erro)
    }
  }

  const conectar = () => conectarComRede(() => window.youchannel.conectarContaYoutube())
  const conectarInstagram = () => conectarComRede(() => window.youchannel.conectarContaInstagram())
  const conectarTikTok = () => conectarComRede(() => window.youchannel.conectarContaTikTok())

  function rotuloDaRede(rede: ContaDaRede['network']): string {
    if (rede === 'instagram') return textos.instagram
    if (rede === 'tiktok') return textos.tiktok
    return textos.youtube
  }

  async function desconectar(conta: ContaDaRede): Promise<void> {
    try {
      await window.youchannel.desconectarConta(conta.id)
      setContas((atual) =>
        (atual ?? []).map((c) => (c.id === conta.id ? { ...c, state: 'desconectada' } : c)),
      )
      setErro(null)
    } catch {
      setErro(textos.erro)
    }
  }

  const conectadas = (contas ?? []).filter((c) => c.state === 'conectada')

  return (
    <section aria-labelledby="titulo-contas" className="w-full max-w-2xl space-y-4">
      <h2 id="titulo-contas" className="text-xl font-semibold">
        {textos.titulo}
      </h2>
      {erro && <p role="alert">{erro}</p>}
      {contas !== null && conectadas.length === 0 && <p>{textos.nenhuma}</p>}
      <ul className="space-y-2">
        {conectadas.map((conta) => (
          <li
            key={conta.id}
            className="flex items-center justify-between gap-3 rounded border border-neutral-400 p-3"
          >
            <span>
              <span className="font-medium">{conta.displayName}</span> ·{' '}
              {rotuloDaRede(conta.network)} · {textos.conectada}
            </span>
            <button type="button" className="underline" onClick={() => void desconectar(conta)}>
              {textos.desconectar}
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="rounded border border-neutral-400 px-3 py-1"
        onClick={() => void conectar()}
      >
        {textos.conectar}
      </button>
      <button
        type="button"
        className="ml-2 rounded border border-neutral-400 px-3 py-1"
        onClick={() => void conectarInstagram()}
      >
        {textos.conectarInstagram}
      </button>
      <button
        type="button"
        className="ml-2 rounded border border-neutral-400 px-3 py-1"
        onClick={() => void conectarTikTok()}
      >
        {textos.conectarTikTok}
      </button>
    </section>
  )
}
