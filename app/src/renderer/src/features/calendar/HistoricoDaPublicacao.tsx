import { useEffect, useState } from 'react'
import type { DetalheDaPublicacao } from '../../../../shared/ipc'
import { TEXTOS } from '../../lib/strings'
import { rotuloDoEstado } from '../queue/filaLogica'
import { chaveDoDia, horarioLocal } from './calendarioLogica'

/** Histórico de envio de uma publicação: tentativas, erro da rede, ID final e jobs (RF-14). */
export function HistoricoDaPublicacao({
  publicacaoId,
  fuso,
}: {
  publicacaoId: number
  fuso: string
}) {
  const [detalhe, setDetalhe] = useState<DetalheDaPublicacao | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    window.youchannel
      .buscarPublicacao(publicacaoId)
      .then((resultado) => {
        if (ativo) setDetalhe(resultado)
      })
      .catch(() => {
        if (ativo) setErro(TEXTOS.calendario.erroHistorico)
      })
    return () => {
      ativo = false
    }
  }, [publicacaoId])

  if (erro) return <p role="alert">{erro}</p>
  if (detalhe === null) return <p>{TEXTOS.calendario.carregandoHistorico}</p>

  return (
    <div className="space-y-2 text-sm">
      <h3 className="font-medium">{TEXTOS.calendario.historico}</h3>
      {detalhe.attempts.length === 0 ? (
        <p>{TEXTOS.calendario.historicoVazio}</p>
      ) : (
        <ol className="space-y-2">
          {detalhe.attempts.map((tentativa, indice) => (
            <li key={`${indice}-${tentativa.startedAt}`}>
              <p>
                {TEXTOS.calendario.tentativa(indice + 1)} ·{' '}
                {TEXTOS.calendario.resultados[tentativa.result] ?? tentativa.result} ·{' '}
                {chaveDoDia(new Date(tentativa.startedAt), fuso)}{' '}
                {horarioLocal(tentativa.startedAt, fuso)}
              </p>
              {tentativa.errorMessage && <p className="text-red-600">{tentativa.errorMessage}</p>}
            </li>
          ))}
        </ol>
      )}
      {detalhe.externalId && (
        <p>
          {TEXTOS.calendario.idNaRede}: {detalhe.externalId}
        </p>
      )}
      {detalhe.jobs.map((job) => (
        <p key={job.id}>
          {TEXTOS.calendario.job(job.id)} · {rotuloDoEstado(job.state)} ·{' '}
          {TEXTOS.calendario.tentativasDoJob(job.attempts)}
          {job.error ? ` · ${job.error}` : ''}
        </p>
      ))}
    </div>
  )
}
