import type { EngineStatus } from '../../shared/ipc'

// Guarda o estado do motor no main e avisa as inscrições a cada mudança.
export class EngineStatusStore {
  private status: EngineStatus = { state: 'starting' }
  private readonly listeners = new Set<(status: EngineStatus) => void>()

  get(): EngineStatus {
    return this.status
  }

  set(status: EngineStatus): void {
    this.status = status
    for (const listener of this.listeners) {
      listener(status)
    }
  }

  subscribe(listener: (status: EngineStatus) => void): () => void {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }
}
