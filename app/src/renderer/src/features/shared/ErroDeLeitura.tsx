import { TEXTOS } from '../../lib/strings'

/** Falha de leitura do motor, com ação de tentar de novo; o último dado lido continua na tela. */
export function ErroDeLeitura({
  mensagem,
  aoTentarDeNovo,
}: {
  mensagem: string
  aoTentarDeNovo: () => void
}) {
  return (
    <div className="flex items-center gap-2">
      <p role="alert">{mensagem}</p>
      <button
        type="button"
        onClick={aoTentarDeNovo}
        className="rounded border border-neutral-300 px-3 py-1 text-sm"
      >
        {TEXTOS.tentarDeNovo}
      </button>
    </div>
  )
}
