import { TEXTOS } from './strings'

/** Avisos de um item (RF-01): o motor manda códigos; um código desconhecido aparece como veio. */
export function AvisosDoItem({ avisos, origem }: { avisos?: string[]; origem?: string }) {
  if (!avisos || avisos.length === 0) return null
  const textos: Record<string, string | undefined> = TEXTOS.avisosDoItem
  return (
    <ul className="text-sm font-medium">
      {avisos.map((codigo) => (
        <li key={codigo}>
          {origem && `${origem} — `}
          {textos[codigo] ?? codigo}
        </li>
      ))}
    </ul>
  )
}
