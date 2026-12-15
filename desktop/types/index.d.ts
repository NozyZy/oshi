export type Activity = { tokens: number; added: number; removed: number }

declare module 'claude-code' {
  interface PluginState {
    oshi: { frame: string; activity: Activity }
  }
}
