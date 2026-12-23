import { type DragEvent, useEffect, useState } from 'react'
import type { JobResumo, VideoResumo } from '../../../../shared/ipc'
import { AvisosDoItem } from '../../lib/AvisosDoItem'
import { TEXTOS } from '../../lib/strings'
import { caminhosArrastados, jobEstaConcluido } from './importacao'

/** Intervalo entre consultas ao job enquanto a importação roda. */
export const INTERVALO_CONSULTA_MS = 1000

type Fase =
  | { tipo: 'ociosa' }
  | { tipo: 'importando'; jobId: number; job?: JobResumo }
  | { tipo: 'erro'; mensagem: string }

export function ImportPage() {
  const [fase, setFase] = useState<Fase>({ tipo: 'ociosa' })
  const [arrastando, setArrastando] = useState(false)
  const jobId = fase.tipo === 'importando' ? fase.jobId : undefined

  useEffect(() => {
    if (jobId === undefined) return
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const consultar = async (): Promise<void> => {
      try {
        const job = await window.youchannel.buscarJob(jobId)
        if (!ativo) return
        setFase((atual) =>
          atual.tipo === 'importando' && atual.jobId === jobId ? { ...atual, job } : atual,
        )
        if (!jobEstaConcluido(job))
          timer = setTimeout(() => void consultar(), INTERVALO_CONSULTA_MS)
      } catch {
        if (ativo) setFase({ tipo: 'erro', mensagem: TEXTOS.importar.falhou })
      }
    }
    void consultar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [jobId])

  async function iniciar(caminhos: string[]): Promise<void> {
    if (caminhos.length === 0) return
    try {
      const { jobId: novo } = await window.youchannel.importarCaminhos(caminhos)
      setFase({ tipo: 'importando', jobId: novo })
    } catch {
      setFase({ tipo: 'erro', mensagem: TEXTOS.importar.erroEnvio })
    }
  }

  async function escolher(seletor: () => Promise<string[]>): Promise<void> {
    try {
      await iniciar(await seletor())
    } catch {
      setFase({ tipo: 'erro', mensagem: TEXTOS.importar.erroEnvio })
    }
  }

  function aoSoltar(evento: DragEvent<HTMLDivElement>): void {
    evento.preventDefault()
    setArrastando(false)
    void iniciar(
      caminhosArrastados(evento.dataTransfer.files, (arquivo) =>
        window.youchannel.caminhoDoArquivo(arquivo),
      ),
    )
  }

  return (
    <section aria-labelledby="titulo-importar" className="w-full max-w-xl space-y-4">
      <h2 id="titulo-importar" className="text-xl font-semibold">
        {TEXTOS.importar.titulo}
      </h2>
      <div
        data-testid="zona-de-soltar"
        onDragOver={(evento) => {
          evento.preventDefault()
          setArrastando(true)
        }}
        onDragLeave={() => setArrastando(false)}
        onDrop={aoSoltar}
        className={`rounded-lg border-2 border-dashed p-8 text-center ${arrastando ? 'border-current' : 'border-neutral-400'}`}
      >
        <p>{arrastando ? TEXTOS.importar.soltarAqui : TEXTOS.importar.instrucao}</p>
        <div className="mt-4 flex justify-center gap-6">
          <button
            type="button"
            onClick={() => void escolher(() => window.youchannel.escolherItensParaImportar())}
            className="underline"
          >
            {TEXTOS.importar.escolher}
          </button>
          <button
            type="button"
            onClick={() => void escolher(() => window.youchannel.escolherPastaParaImportar())}
            className="underline"
          >
            {TEXTOS.importar.escolherPasta}
          </button>
        </div>
      </div>
      <Resultado fase={fase} />
    </section>
  )
}

function Resultado({ fase }: { fase: Fase }) {
  if (fase.tipo === 'erro') return <p role="alert">{fase.mensagem}</p>
  if (fase.tipo !== 'importando') return null
  const job = fase.job
  if (!job || !jobEstaConcluido(job)) {
    return (
      <p role="status">
        {TEXTOS.importar.importando} {job ? TEXTOS.importar.progresso(job.progress) : ''}
      </p>
    )
  }
  if (job.state === 'falhou') return <p role="alert">{job.error ?? TEXTOS.importar.falhou}</p>
  if (job.state === 'cancelado') return <p role="status">{TEXTOS.importar.cancelado}</p>
  const ignorados = job.result?.ignored ?? []
  return (
    <div className="space-y-2">
      <p role="status">{TEXTOS.importar.concluido(job.result?.imported ?? 0)}</p>
      <AvisosDosImportados itemIds={job.result?.itemIds ?? []} />
      <h3 className="font-medium">{TEXTOS.importar.ignorados}</h3>
      {ignorados.length === 0 ? (
        <p>{TEXTOS.importar.nenhumIgnorado}</p>
      ) : (
        <ul className="list-disc pl-5">
          {ignorados.map((item) => (
            <li key={item.path}>
              {item.path} — {item.reason}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** O resultado do job só traz os ids: os avisos de cada item vêm da lista de vídeos (RF-01). */
function AvisosDosImportados({ itemIds }: { itemIds: number[] }) {
  const [videos, setVideos] = useState<VideoResumo[]>([])
  const chave = itemIds.join(',')

  useEffect(() => {
    if (chave === '') return
    let ativo = true
    const ids = new Set(chave.split(',').map(Number))
    void window.youchannel
      .listarVideos()
      .then((lista) => {
        if (ativo) setVideos(lista.items.filter((video) => ids.has(video.id)))
      })
      // Sem a lista, o aviso ainda aparece ao abrir o item na Revisão.
      .catch(() => undefined)
    return () => {
      ativo = false
      setVideos([])
    }
  }, [chave])

  return videos.map((video) => (
    <AvisosDoItem key={video.id} avisos={video.warnings} origem={video.sourcePath} />
  ))
}
