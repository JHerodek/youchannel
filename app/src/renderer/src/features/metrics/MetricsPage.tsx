import { useCallback, useState } from 'react'
import type { ListaDeMetricas, MetricaDaPublicacao } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { useLeituraPeriodica } from '../../hooks/useLeituraPeriodica'
import { ErroDeLeitura } from '../shared/ErroDeLeitura'
import { useFusoDasConfiguracoes } from '../../hooks/useFusoDasConfiguracoes'
import { chaveDoDia, horarioLocal } from '../calendar/calendarioLogica'

/** Painel de métricas (RF-26): lê o último resultado coletado pelo motor. Não chama a rede. */
export function MetricsPage() {
  const ler = useCallback(() => window.youchannel.listarMetricas(), [])
  const { dados: lista, falhou, tentarDeNovo } = useLeituraPeriodica<ListaDeMetricas>(ler)
  const [erro, setErro] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [coletando, setColetando] = useState(false)
  const fuso = useFusoDasConfiguracoes()

  async function atualizar(): Promise<void> {
    setColetando(true)
    setAviso(null)
    setErro(null)
    try {
      await window.youchannel.coletarMetricas()
      setAviso(TEXTOS.metricas.coletaEnfileirada)
    } catch {
      setErro(TEXTOS.metricas.erroColeta)
    } finally {
      setColetando(false)
    }
  }

  return (
    <section aria-labelledby="titulo-metricas" className="w-full max-w-xl space-y-4">
      <h2 id="titulo-metricas" className="text-xl font-semibold">
        {TEXTOS.metricas.titulo}
      </h2>
      <button
        type="button"
        onClick={() => void atualizar()}
        disabled={coletando}
        className="rounded border border-neutral-300 px-3 py-1 text-sm"
      >
        {TEXTOS.metricas.atualizar}
      </button>
      {aviso && <p role="status">{aviso}</p>}
      {erro && <p role="alert">{erro}</p>}
      {falhou && (
        <ErroDeLeitura mensagem={TEXTOS.metricas.erroLista} aoTentarDeNovo={tentarDeNovo} />
      )}
      {lista !== null && (
        <p className="text-sm text-neutral-500">
          {lista.ultimaColeta
            ? fuso &&
              TEXTOS.metricas.ultimaColeta(
                `${chaveDoDia(new Date(lista.ultimaColeta), fuso)} ${horarioLocal(lista.ultimaColeta, fuso)}`,
              )
            : TEXTOS.metricas.semColeta}
        </p>
      )}
      {lista !== null && lista.items.length === 0 && <p>{TEXTOS.metricas.vazio}</p>}
      {lista !== null && lista.items.length > 0 && (
        <ul className="space-y-3">
          {lista.items.map((item) => (
            <li
              key={item.publicacaoId}
              className="space-y-1 rounded-lg border border-neutral-400 p-3"
            >
              <p className="font-medium">{item.titulo ?? item.videoId}</p>
              <p className="text-sm text-neutral-500">
                {TEXTOS.metricas.periodo(item.inicio, item.fim)}
              </p>
              <ValoresDaMetrica item={item} />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function ValoresDaMetrica({ item }: { item: MetricaDaPublicacao }) {
  const entradas = Object.entries(item.valores)
  if (entradas.length === 0) return <p className="text-sm">{TEXTOS.metricas.semDados}</p>
  return (
    <dl className="grid grid-cols-2 gap-x-4 text-sm">
      {entradas.map(([nome, valor]) => (
        <div key={nome} className="flex justify-between">
          <dt>{TEXTOS.metricas.nomes[nome] ?? nome}</dt>
          <dd className="font-mono">{valor}</dd>
        </div>
      ))}
    </dl>
  )
}
