import { useCallback, useState } from 'react'
import type { AnaliseDeComentarios } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { useLeituraPeriodica } from '../../hooks/useLeituraPeriodica'
import { ErroDeLeitura } from '../shared/ErroDeLeitura'
import { useFusoDasConfiguracoes } from '../../hooks/useFusoDasConfiguracoes'
import { chaveDoDia, horarioLocal } from '../calendar/calendarioLogica'

/** Ordem de exibição das categorias de comentário (RF-33). */
const CATEGORIAS = ['critica', 'sugestao', 'pedido_de_tema', 'pergunta', 'elogio', 'outro'] as const

/** Data e hora de um instante do motor no fuso das Configurações (RN-09). */
function dataNoFuso(iso: string, fuso: string): string {
  return `${chaveDoDia(new Date(iso), fuso)} ${horarioLocal(iso, fuso)}`
}

/** Aba Comentários (RF-34): lê a análise do motor por período. Não chama a rede nem o LLM. */
export function ComentariosPage() {
  const [inicio, setInicio] = useState('')
  const [fim, setFim] = useState('')
  // Objeto novo a cada "Aplicar período": relê na hora e descarta a resposta do anterior.
  const [periodo, setPeriodo] = useState<{ i: string | null; f: string | null }>({
    i: null,
    f: null,
  })
  const ler = useCallback(
    () => window.youchannel.lerAnaliseComentarios(periodo.i, periodo.f),
    [periodo],
  )
  const { dados: analise, falhou, tentarDeNovo } = useLeituraPeriodica<AnaliseDeComentarios>(ler)
  const [erro, setErro] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [analisando, setAnalisando] = useState(false)
  const fuso = useFusoDasConfiguracoes()

  function aplicarPeriodo(): void {
    if (inicio && fim && inicio > fim) {
      setErro(TEXTOS.comentarios.erroPeriodo)
      return
    }
    setErro(null)
    setPeriodo({ i: inicio || null, f: fim || null })
  }

  async function analisar(): Promise<void> {
    setAnalisando(true)
    setAviso(null)
    setErro(null)
    try {
      await window.youchannel.analisarComentarios()
      setAviso(TEXTOS.comentarios.analiseEnfileirada)
    } catch {
      setErro(TEXTOS.comentarios.erroAnalise)
    } finally {
      setAnalisando(false)
    }
  }

  const semComentarios = analise !== null && Object.values(analise.categorias).every((n) => n === 0)

  return (
    <section aria-labelledby="titulo-comentarios" className="w-full max-w-2xl space-y-4">
      <h2 id="titulo-comentarios" className="text-xl font-semibold">
        {TEXTOS.comentarios.titulo}
      </h2>

      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col">
          {TEXTOS.comentarios.inicio}
          <input
            type="date"
            value={inicio}
            onChange={(e) => setInicio(e.target.value)}
            className="rounded border border-neutral-300 px-2 py-1"
          />
        </label>
        <label className="flex flex-col">
          {TEXTOS.comentarios.fim}
          <input
            type="date"
            value={fim}
            onChange={(e) => setFim(e.target.value)}
            className="rounded border border-neutral-300 px-2 py-1"
          />
        </label>
        <button
          type="button"
          onClick={aplicarPeriodo}
          className="rounded border border-neutral-300 px-3 py-1"
        >
          {TEXTOS.comentarios.aplicar}
        </button>
        <button
          type="button"
          onClick={() => void analisar()}
          disabled={analisando}
          className="rounded border border-neutral-300 px-3 py-1"
        >
          {TEXTOS.comentarios.analisar}
        </button>
      </div>

      {aviso && <p role="status">{aviso}</p>}
      {erro && <p role="alert">{erro}</p>}
      {falhou && (
        <ErroDeLeitura mensagem={TEXTOS.comentarios.erroLista} aoTentarDeNovo={tentarDeNovo} />
      )}

      {analise !== null && (
        <>
          <p className="text-sm text-neutral-500">
            {analise.ultimaColeta
              ? fuso && TEXTOS.comentarios.ultimaColeta(dataNoFuso(analise.ultimaColeta, fuso))
              : TEXTOS.comentarios.semColeta}
            {' · '}
            {analise.ultimaAnalise
              ? fuso && TEXTOS.comentarios.ultimaAnalise(dataNoFuso(analise.ultimaAnalise, fuso))
              : TEXTOS.comentarios.semAnalise}
          </p>

          {semComentarios && <p className="text-sm">{TEXTOS.comentarios.vazio}</p>}

          <div>
            <h3 className="font-medium">{TEXTOS.comentarios.categorias}</h3>
            <ul className="text-sm">
              {CATEGORIAS.map((cat) => (
                <li key={cat}>
                  {TEXTOS.comentarios.rotulos[cat]}: {analise.categorias[cat] ?? 0}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-medium">{TEXTOS.comentarios.temas}</h3>
            {analise.temas.length === 0 ? (
              <p className="text-sm">{TEXTOS.comentarios.semTemas}</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {analise.temas.map((tema) => (
                  <li key={tema.tema}>
                    <strong>{tema.tema}</strong> — {TEXTOS.comentarios.mencoes(tema.mencoes)}
                    {tema.exemplos.length > 0 && (
                      <ul className="ml-4 list-disc text-neutral-600">
                        {tema.exemplos.map((texto) => (
                          <li key={texto}>{texto}</li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h3 className="font-medium">{TEXTOS.comentarios.porVideo}</h3>
            {analise.videos.length === 0 ? (
              <p className="text-sm">{TEXTOS.comentarios.semVideos}</p>
            ) : (
              <ul className="space-y-3 text-sm">
                {analise.videos.map((video) => (
                  <li key={video.videoId}>
                    <p className="font-mono text-xs">{video.videoId}</p>
                    {CATEGORIAS.filter((cat) => (video.categorias[cat] ?? 0) > 0).map((cat) => (
                      <div key={cat} className="ml-4">
                        {TEXTOS.comentarios.rotulos[cat]}: {video.categorias[cat]}
                        <ul className="ml-4 list-disc text-neutral-600">
                          {(video.exemplos[cat] ?? []).map((texto) => (
                            <li key={texto}>{texto}</li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </section>
  )
}
