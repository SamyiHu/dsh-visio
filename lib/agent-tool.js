/**
 * Registration of the `visio` agent tool, plus the on-disk switch that decides
 * whether it is registered at all (`~/.dsh/visio-agent.json`, toggled from the
 * panel header). The switch is remembered across restarts; a failed write is
 * ignored because the preference is best-effort.
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'

import { buildHandlers } from './actions.js'
import { ACTION_HELP, toolParameters } from './schema.js'
import { messageOf } from './util.js'

const AGENT_PREF = join(homedir(), '.dsh', 'visio-agent.json')

export function readAgentPref() {
  try {
    const saved = JSON.parse(readFileSync(AGENT_PREF, 'utf8'))
    return saved.enabled !== false
  } catch {
    return true
  }
}

export function writeAgentPref(enabled) {
  try {
    mkdirSync(dirname(AGENT_PREF), { recursive: true })
    writeFileSync(AGENT_PREF, JSON.stringify({ enabled: !!enabled }, null, 2), 'utf8')
  } catch {
    /* preference is best-effort */
  }
}

export function registerAgentTool(ctx, config) {
  const tools = ctx.get('tools') ?? ctx.tools
  if (typeof tools?.register !== 'function') return undefined
  const handlers = buildHandlers(ctx, config)
  return tools.register({
    name: 'visio',
    description: ACTION_HELP,
    parameters: toolParameters(Object.keys(handlers)),
    output: {
      schema: {
        type: 'object',
        properties: { text: { type: 'string' } },
        required: ['text'],
        additionalProperties: false,
      },
      render: (_args, value) => [{ type: 'text', text: String(value?.text ?? '') }],
    },
    async execute(args) {
      const action = typeof args?.action === 'string' ? args.action : ''
      const handler = handlers[action]
      if (!handler) {
        throw new Error('visio: unknown action "' + action + '". Available: '
          + Object.keys(handlers).join(', '))
      }
      try {
        return await handler(args)
      } catch (error) {
        // A failed drawing edit must fail the tool call: returning "visio failed: ..."
        // as ordinary output made the model believe the edit had been applied.
        throw new Error('visio ' + action + ' failed: ' + messageOf(error))
      }
    },
  })
}
