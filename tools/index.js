/**
 * dsh-visio — the agent half.
 *
 * A separate bundle row from the panel (see cordis.patch.yml): the plugin page
 * then lists "Visio 图纸" (panel) and "dsh-visio/tools" (the four grouped tools)
 * as two components, so the plugin page shows them separately.
 *
 * The row owns nothing but registration: the tools themselves live in
 * ../lib/agent-tool.js and talk to the same Python bridge as the panel.
 */
import { onAgentToggle, readAgentPref, registerAgentTool } from '../lib/agent-tool.js'

export const inject = ['tools']

export function apply(ctx, config = {}) {
  let dispose = null

  const enabled = () => (config.agentTool === false ? false : readAgentPref())

  const sync = (on) => {
    if (on && dispose === null) {
      const result = registerAgentTool(ctx, config)
      dispose = typeof result === 'function' ? result : null
    } else if (!on && dispose !== null) {
      try { dispose() } catch { /* already gone */ }
      dispose = null
    }
  }

  ctx.effect(() => {
    sync(enabled())
    const off = onAgentToggle(sync)
    return () => {
      off()
      if (dispose !== null) {
        try { dispose() } catch { /* ignore */ }
        dispose = null
      }
    }
  }, 'dsh-visio: agent tools')
}
