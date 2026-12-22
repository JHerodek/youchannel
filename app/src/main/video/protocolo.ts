// Vídeo da Revisão (EF seção 12): o renderer pede `youchannel-video://item/<id>` e o main repassa
// ao motor com o token da sessão. Nem o token nem o caminho do arquivo chegam ao renderer.
import { PROTOCOLO_DO_VIDEO } from '../../shared/ipc'

const FORMATO = new RegExp(`^${PROTOCOLO_DO_VIDEO}://item/([1-9][0-9]*)$`)

export function urlDoVideo(videoId: number): string {
  return `${PROTOCOLO_DO_VIDEO}://item/${videoId}`
}

interface MotorDoVideo {
  video: (videoId: number, range: string | null, sinal?: AbortSignal) => Promise<Response>
}

export async function repassarVideo(pedido: Request, motor: () => MotorDoVideo): Promise<Response> {
  const videoId = Number(FORMATO.exec(pedido.url)?.[1])
  if (!Number.isSafeInteger(videoId)) return new Response(null, { status: 404 })
  try {
    return await motor().video(videoId, pedido.headers.get('Range'), pedido.signal)
  } catch {
    return new Response(null, { status: 502 })
  }
}
