/// <reference types="vite/client" />
import type { YouChannelApi } from '../../shared/ipc'

declare global {
  interface Window {
    youchannel: YouChannelApi
  }
}

export {}
