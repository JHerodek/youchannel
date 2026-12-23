import logoClaro from '../../../../../resources/brand/logo-fundo-claro.webp'
import logoEscuro from '../../../../../resources/brand/logo-fundo-escuro.webp'
import { useTemaEscuro } from '../../hooks/useTemaEscuro'
import { TEXTOS } from '../../lib/strings'

export function SobrePanel({ versao }: { versao: string | null }) {
  const temaEscuro = useTemaEscuro()
  const textos = TEXTOS.sobre
  return (
    <section aria-labelledby="titulo-sobre" className="flex flex-col items-center gap-2">
      <h2 id="titulo-sobre" className="text-xl font-semibold">
        {textos.titulo}
      </h2>
      <img
        src={temaEscuro ? logoEscuro : logoClaro}
        alt={textos.logoAlt}
        className="w-72 max-w-full"
      />
      <p className="text-sm text-neutral-500">
        {versao === null ? textos.app : textos.appEVersao(versao)}
      </p>
    </section>
  )
}
