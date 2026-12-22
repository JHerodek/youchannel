import { useEffect, useRef, useState } from 'react'
import type { JobResumo, MiniaturaDaRevisao } from '../../../../shared/ipc'

function principal(lista: MiniaturaDaRevisao[]): MiniaturaDaRevisao | undefined {
  return lista.find((m) => m.escolhida) ?? lista.find((m) => m.kind === 'capa') ?? lista[0]
}

/**
 * Miniatura (data URL) de cada item da fila, pelo mesmo canal da Revisão. Como a resposta traz as
 * imagens inteiras, só relê um item quando mais um job dele termina.
 */
export function useMiniaturas(jobs: JobResumo[] | null): Record<number, string> {
  const [miniaturas, setMiniaturas] = useState<Record<number, string>>({})
  // Por item: os jobs concluídos quando as miniaturas foram pedidas.
  const pedidosRef = useRef(new Map<number, string>())

  useEffect(() => {
    const concluidos = new Map<number, number[]>()
    for (const job of jobs ?? []) {
      if (job.itemId === null) continue
      const ids = concluidos.get(job.itemId) ?? []
      if (job.state === 'concluido') ids.push(job.id)
      concluidos.set(job.itemId, ids)
    }
    for (const [itemId, ids] of concluidos) {
      const chave = ids.sort((a, b) => a - b).join()
      if (pedidosRef.current.get(itemId) === chave) continue
      pedidosRef.current.set(itemId, chave)
      const ler = async (): Promise<void> => {
        try {
          const lista = await window.youchannel.listarMiniaturas(itemId)
          // Resposta de um pedido ultrapassado é descartada.
          if (pedidosRef.current.get(itemId) !== chave) return
          const imagem = principal(lista.items)?.dataUrl
          if (imagem) setMiniaturas((atual) => ({ ...atual, [itemId]: imagem }))
        } catch {
          // A próxima consulta da fila tenta de novo.
          pedidosRef.current.delete(itemId)
        }
      }
      void ler()
    }
  }, [jobs])

  return miniaturas
}
