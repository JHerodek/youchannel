import { useEffect, useState } from 'react'
import {
  INTERVALO_MAXIMO_ENTRE_REDES_MIN,
  REDES_DE_CROSSPOST,
  type RegraDeCrosspost,
} from '../../../../shared/ipc'
import { INTERVALO_RETENTATIVA_MS } from '../../hooks/useLeituraPeriodica'
import { TEXTOS } from '../../lib/strings'

/** Regra de cross-posting nas Configurações (RF-12, RN-10, RF-22). */
export function RegraDeCrosspostPanel() {
  const textos = TEXTOS.regraCrosspost
  const [redes, setRedes] = useState<string[] | null>(null)
  const [intervalo, setIntervalo] = useState('0')
  const [erro, setErro] = useState<string | null>(null)
  const [mensagem, setMensagem] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    // Lê uma vez (repetindo até o motor responder): reler apagaria o que está sendo editado.
    const carregar = async (): Promise<void> => {
      try {
        const regra = await window.youchannel.lerRegraCrosspost()
        if (!ativo) return
        setRedes(regra.redes)
        setIntervalo(String(regra.intervaloMinutos))
        setErro(null)
      } catch {
        if (!ativo) return
        setErro(textos.erroCarregar)
        timer = setTimeout(() => void carregar(), INTERVALO_RETENTATIVA_MS)
      }
    }
    void carregar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [textos.erroCarregar])

  function alternar(rede: string, marcada: boolean) {
    setRedes((atual) =>
      marcada ? [...(atual ?? []), rede] : (atual ?? []).filter((outra) => outra !== rede),
    )
    setMensagem(null)
  }

  const minutos = Number(intervalo)
  const intervaloValido =
    intervalo.trim() !== '' &&
    Number.isInteger(minutos) &&
    minutos >= 0 &&
    minutos <= INTERVALO_MAXIMO_ENTRE_REDES_MIN

  async function salvar(regra: RegraDeCrosspost): Promise<void> {
    setMensagem(null)
    try {
      const salva = await window.youchannel.gravarRegraCrosspost(regra)
      setRedes(salva.redes)
      setIntervalo(String(salva.intervaloMinutos))
      setErro(null)
      setMensagem(textos.salva)
    } catch {
      setErro(textos.erroSalvar)
    }
  }

  return (
    <section aria-labelledby="titulo-regra-crosspost" className="w-full max-w-2xl space-y-3">
      <h2 id="titulo-regra-crosspost" className="text-xl font-semibold">
        {textos.titulo}
      </h2>
      <p className="text-sm">{textos.aviso}</p>
      {erro && <p role="alert">{erro}</p>}
      {mensagem && <p role="status">{mensagem}</p>}
      {redes === null ? (
        !erro && <p>{textos.carregando}</p>
      ) : (
        <>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">{textos.redes}</legend>
            {REDES_DE_CROSSPOST.map((rede) => (
              <label key={rede} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={redes.includes(rede)}
                  onChange={(e) => alternar(rede, e.target.checked)}
                />
                {textos.nomes[rede]}
              </label>
            ))}
            {redes.length > 1 && (
              <p className="text-sm">
                {textos.ordem(redes.map((rede) => textos.nomes[rede] ?? rede).join(', '))}
              </p>
            )}
            <p className="text-sm">{textos.ajudaOrdem}</p>
          </fieldset>
          <div className="space-y-1">
            <label htmlFor="intervalo-crosspost" className="block font-medium">
              {textos.intervalo}
            </label>
            <p className="text-sm">{textos.ajudaIntervalo(INTERVALO_MAXIMO_ENTRE_REDES_MIN)}</p>
            <input
              id="intervalo-crosspost"
              type="number"
              min={0}
              max={INTERVALO_MAXIMO_ENTRE_REDES_MIN}
              step={1}
              className="w-full rounded border border-neutral-400 p-2"
              value={intervalo}
              onChange={(e) => {
                setIntervalo(e.target.value)
                setMensagem(null)
              }}
            />
          </div>
          <button
            type="button"
            className="rounded border border-neutral-400 px-4 py-2 disabled:opacity-50"
            disabled={redes.length === 0 || !intervaloValido}
            onClick={() => void salvar({ redes, intervaloMinutos: minutos })}
          >
            {textos.salvar}
          </button>
        </>
      )}
    </section>
  )
}
