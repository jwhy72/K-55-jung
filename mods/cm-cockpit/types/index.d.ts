export type AgentRow = {
  id: string
  desc: string
  model: string
  reason: string
  status: 'running' | 'completed' | 'failed' | 'stopped'
}
export type Stats = { edits: number; bash: number; reads: number; web: number; files: string[] }

declare module 'claude-code' {
  interface PluginState {
    'cm-cockpit': { agents: Shaped<AgentRow[]>; stats: Shaped<Stats> }
  }
}
