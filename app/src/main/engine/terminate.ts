// Encerramento do motor sem processo órfão (FC1-T22): saída graciosa primeiro; a árvore de
// processos (motor e FFmpeg filhos) só é morta à força, como último recurso, depois do prazo.

export interface StopProcessTreeOptions {
  requestExit: () => void
  hasExited: () => boolean
  killTree: () => void
  graceMs: number
  pollMs: number
  now: () => number
  sleep: (ms: number) => Promise<void>
}

export const ENGINE_STOP_GRACE_MS = 8_000
export const ENGINE_STOP_POLL_MS = 100

// `taskkill` do Windows: `/T` inclui os filhos (FFmpeg) e `/F` força. Sempre lista de argumentos.
export function taskkillArgs(pid: number): string[] {
  return ['/PID', String(pid), '/T', '/F']
}

export async function stopProcessTree(options: StopProcessTreeOptions): Promise<void> {
  options.requestExit()
  const deadline = options.now() + options.graceMs
  while (!options.hasExited()) {
    if (options.now() >= deadline) {
      options.killTree()
      return
    }
    await options.sleep(options.pollMs)
  }
}
