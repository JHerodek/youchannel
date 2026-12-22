import { useEffect, useState } from 'react'
import type { AcaoDaFila, JobResumo } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { acoesDisponiveis, ordenarJobs, rotuloDoEstado, rotuloDoTipo } from './filaLogica'
import { useMiniaturas } from './useMiniaturas'

/** Intervalo entre consultas da lista. A fila é a fonte da verdade; a tela só reflete o motor. */
export const INTERVALO_FILA_MS = 1000

export function QueuePage() {
  const [jobs, setJobs] = useState<JobResumo[] | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const miniaturas = useMiniaturas(jobs)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const consultar = async (): Promise<void> => {
      try {
        const lista = await window.youchannel.listarJobs()
        if (!ativo) return
        setJobs(ordenarJobs(lista.items))
        setErro(null)
      } catch {
        if (ativo) setErro(TEXTOS.fila.erroLista)
      }
      if (ativo) timer = setTimeout(() => void consultar(), INTERVALO_FILA_MS)
    }
    void consultar()
    return () => {
      ativo = false
      clearTimeout(timer)
    }
  }, [])

  async function agir(job: JobResumo, acao: AcaoDaFila): Promise<void> {
    try {
      const atualizado = await window.youchannel.acaoNoJob(job.id, acao)
      setJobs(
        (atual) => atual?.map((linha) => (linha.id === atualizado.id ? atualizado : linha)) ?? null,
      )
      setErro(null)
    } catch {
      setErro(TEXTOS.fila.erroAcao)
    }
  }

  return (
    <section aria-labelledby="titulo-fila" className="w-full max-w-xl space-y-4">
      <h2 id="titulo-fila" className="text-xl font-semibold">
        {TEXTOS.fila.titulo}
      </h2>
      {erro && <p role="alert">{erro}</p>}
      {jobs !== null && jobs.length === 0 && <p>{TEXTOS.fila.vazia}</p>}
      {jobs !== null && jobs.length > 0 && (
        <ul className="space-y-3">
          {jobs.map((job) => (
            <li key={job.id} className="space-y-1 rounded-lg border border-neutral-400 p-3">
              {job.itemId !== null && miniaturas[job.itemId] && (
                <img
                  src={miniaturas[job.itemId]}
                  alt={TEXTOS.fila.miniatura(job.itemId)}
                  className="h-16 rounded"
                />
              )}
              <p className="font-medium">
                {rotuloDoTipo(job.kind)} · {rotuloDoEstado(job.state)}
              </p>
              <progress
                value={job.progress}
                max={100}
                aria-label={`${rotuloDoTipo(job.kind)} ${job.id}`}
                className="w-full"
              />
              <p className="text-sm">
                {TEXTOS.fila.progresso(job.progress)} · {TEXTOS.fila.tentativas(job.attempts)}
              </p>
              {job.error && <p className="text-sm">{job.error}</p>}
              <div className="flex gap-3">
                {acoesDisponiveis(job.state, job.publicacaoCancelada).map((acao) => (
                  <button
                    key={acao}
                    type="button"
                    aria-label={`${TEXTOS.fila.acoes[acao]} job ${job.id}`}
                    onClick={() => void agir(job, acao)}
                    className="underline"
                  >
                    {TEXTOS.fila.acoes[acao]}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
