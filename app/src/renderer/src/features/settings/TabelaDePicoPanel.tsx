import { useEffect, useState } from 'react'
import {
  janelaDePicoValida,
  MAXIMO_DE_JANELAS_DE_PICO,
  type JanelaDePico,
  type TabelaDePico,
} from '../../../../shared/ipc'
import { INTERVALO_RETENTATIVA_MS } from '../../hooks/useLeituraPeriodica'
import { TEXTOS } from '../../lib/strings'
import { EVENTO_PICOS_MUDARAM } from './eventoDePicos'

/** Janela em edição: as horas ficam como texto até salvar. */
interface Rascunho {
  dia: number
  inicio: string
  fim: string
}

interface Linha {
  tabela: TabelaDePico
  rascunho: Rascunho[]
}

function paraLinha(tabela: TabelaDePico): Linha {
  return {
    tabela,
    rascunho: tabela.janelas.map((j) => ({
      dia: j.dia,
      inicio: String(j.inicio),
      fim: String(j.fim),
    })),
  }
}

function paraJanela({ dia, inicio, fim }: Rascunho): JanelaDePico {
  const hora = (texto: string): number => (texto.trim() === '' ? Number.NaN : Number(texto))
  return { dia, inicio: hora(inicio), fim: hora(fim) }
}

/** Tabela de horários de pico por rede nas Configurações (RF-11, RN-16). */
export function TabelaDePicoPanel() {
  const textos = TEXTOS.tabelaPico
  const [linhas, setLinhas] = useState<Linha[] | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [mensagem, setMensagem] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    let timer: ReturnType<typeof setTimeout> | undefined
    // Só substitui o rascunho da rede cuja tabela mudou no motor: as outras podem estar em edição.
    const carregar = async (): Promise<void> => {
      clearTimeout(timer)
      try {
        const tabelas = await window.youchannel.lerTabelaDePicos()
        if (!ativo) return
        setLinhas((atual) =>
          tabelas.map((tabela) => {
            const anterior = atual?.find((linha) => linha.tabela.rede === tabela.rede)
            const igual =
              JSON.stringify(anterior?.tabela.janelas) === JSON.stringify(tabela.janelas)
            return anterior && igual ? anterior : paraLinha(tabela)
          }),
        )
        setErro(null)
      } catch {
        if (!ativo) return
        setErro(textos.erroCarregar)
        timer = setTimeout(() => void carregar(), INTERVALO_RETENTATIVA_MS)
      }
    }
    const reler = (): void => void carregar()
    window.addEventListener(EVENTO_PICOS_MUDARAM, reler)
    void carregar()
    return () => {
      ativo = false
      clearTimeout(timer)
      window.removeEventListener(EVENTO_PICOS_MUDARAM, reler)
    }
  }, [textos.erroCarregar])

  function editar(rede: string, mudar: (rascunho: Rascunho[]) => Rascunho[]) {
    setLinhas(
      (atual) =>
        atual?.map((linha) =>
          linha.tabela.rede === rede ? { ...linha, rascunho: mudar(linha.rascunho) } : linha,
        ) ?? null,
    )
    setMensagem(null)
  }

  async function trocar(
    pedido: () => Promise<TabelaDePico>,
    sucesso: string,
    falha: string,
  ): Promise<void> {
    setMensagem(null)
    try {
      const tabela = await pedido()
      setLinhas(
        (atual) =>
          atual?.map((linha) => (linha.tabela.rede === tabela.rede ? paraLinha(tabela) : linha)) ??
          null,
      )
      setErro(null)
      setMensagem(sucesso)
      // A Revisão pede de novo o horário sugerido (RF-11).
      window.dispatchEvent(new Event(EVENTO_PICOS_MUDARAM))
    } catch {
      setErro(falha)
    }
  }

  return (
    <section aria-labelledby="titulo-tabela-pico" className="w-full max-w-2xl space-y-3">
      <h2 id="titulo-tabela-pico" className="text-xl font-semibold">
        {textos.titulo}
      </h2>
      <p className="text-sm">{textos.aviso}</p>
      {erro && <p role="alert">{erro}</p>}
      {mensagem && <p role="status">{mensagem}</p>}
      {linhas === null && !erro && <p>{textos.carregando}</p>}
      {linhas?.map(({ tabela, rascunho }) => {
        const { rede, fonte } = tabela
        const nome = textos.nomes[rede] ?? rede
        const janelas = rascunho.map(paraJanela)
        const validas = janelas.every(janelaDePicoValida)
        const mudarJanela = (indice: number, parte: Partial<Rascunho>) =>
          editar(rede, (atual) => atual.map((j, i) => (i === indice ? { ...j, ...parte } : j)))
        return (
          <fieldset key={rede} className="space-y-2 rounded-lg border border-neutral-400 p-3">
            <legend className="font-semibold">{nome}</legend>
            <p className="text-sm">{textos.fonte(fonte.titulo, fonte.periodo)}</p>
            <p className="select-text break-all text-sm">{textos.link(fonte.url)}</p>
            {rascunho.length === 0 && <p className="text-sm">{textos.semJanelas}</p>}
            {rascunho.map((janela, indice) => (
              <div key={indice} className="flex flex-wrap items-end gap-2 text-sm">
                <label className="flex flex-col">
                  {textos.dia}
                  <select
                    className="rounded border border-neutral-400 p-1"
                    value={janela.dia}
                    onChange={(e) => mudarJanela(indice, { dia: Number(e.target.value) })}
                  >
                    {textos.dias.map((dia, numero) => (
                      <option key={dia} value={numero}>
                        {dia}
                      </option>
                    ))}
                  </select>
                </label>
                {(
                  [
                    ['inicio', textos.inicio, 0, 23],
                    ['fim', textos.fim, 1, 24],
                  ] as const
                ).map(([campo, rotulo, minimo, maximo]) => (
                  <label key={campo} className="flex flex-col">
                    {rotulo}
                    <input
                      type="number"
                      min={minimo}
                      max={maximo}
                      step={1}
                      className="w-24 rounded border border-neutral-400 p-1"
                      value={janela[campo]}
                      onChange={(e) => mudarJanela(indice, { [campo]: e.target.value })}
                    />
                  </label>
                ))}
                <button
                  type="button"
                  className="rounded border border-neutral-400 px-3 py-1"
                  onClick={() => editar(rede, (atual) => atual.filter((_, i) => i !== indice))}
                >
                  {textos.remover}
                </button>
              </div>
            ))}
            {!validas && <p className="text-sm">{textos.janelaInvalida}</p>}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="rounded border border-neutral-400 px-3 py-1 text-sm disabled:opacity-50"
                disabled={rascunho.length >= MAXIMO_DE_JANELAS_DE_PICO}
                onClick={() =>
                  editar(rede, (atual) => [...atual, { dia: 0, inicio: '12', fim: '13' }])
                }
              >
                {textos.adicionar}
              </button>
              <button
                type="button"
                className="rounded border border-neutral-400 px-3 py-1 text-sm disabled:opacity-50"
                disabled={!validas}
                onClick={() =>
                  void trocar(
                    () => window.youchannel.gravarJanelasDePico(rede, janelas),
                    textos.salva(nome),
                    textos.erroSalvar,
                  )
                }
              >
                {textos.salvar}
              </button>
              <button
                type="button"
                className="rounded border border-neutral-400 px-3 py-1 text-sm"
                onClick={() =>
                  void trocar(
                    () => window.youchannel.restaurarPicoPadrao(rede),
                    textos.restaurada(nome),
                    textos.erroRestaurar,
                  )
                }
              >
                {textos.restaurar}
              </button>
            </div>
          </fieldset>
        )
      })}
    </section>
  )
}
