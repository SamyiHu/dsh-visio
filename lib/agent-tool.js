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

/**
 * Where the panel's Agent switch is remembered. Overridable so a test run cannot
 * flip the switch of the machine it happens to run on (the contract suite used to
 * write "enabled: false" into the real ~/.dsh and silently disabled the tools).
 */
function agentPrefPath() {
  const override = process.env.DSH_VISIO_AGENT_PREF
  return override && override.trim() ? override.trim() : join(homedir(), '.dsh', 'visio-agent.json')
}

/**
 * Cross-plugin state. The panel and the tools are two bundle rows in the plugin
 * page, so they cannot hold a reference to each other; this module is the one
 * instance they share in the Host process.
 */
let linked = false
const listeners = new Set()

/** True when the four tools are currently registered with the Host. */
export function agentLinked() {
  return linked
}

/** Subscribe to the panel's Agent switch. Returns an unsubscribe function. */
export function onAgentToggle(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function notifyAgentToggle(enabled) {
  for (const listener of [...listeners]) {
    try { listener(!!enabled) } catch { /* a listener must not break the switch */ }
  }
}

export function readAgentPref() {
  try {
    const saved = JSON.parse(readFileSync(agentPrefPath(), 'utf8'))
    return saved.enabled !== false
  } catch {
    return true
  }
}

export function writeAgentPref(enabled) {
  try {
    mkdirSync(dirname(agentPrefPath()), { recursive: true })
    writeFileSync(agentPrefPath(), JSON.stringify({ enabled: !!enabled }, null, 2), 'utf8')
  } catch {
    /* preference is best-effort */
  }
}

/**
 * Grouped agent tools — one tool per domain instead of one omnibus tool with
 * 42 actions, so the model's tool list (and the plugin page) shows what the
 * plugin can do at a glance.
 *
 * The action table stays the single source of truth: a group may only list
 * actions that exist, and every action must belong to exactly one group (checked
 * by tests/test_host_contract.mjs and scripts/check.mjs).
 */
export const TOOL_GROUPS = [
  {
    name: 'visio_view',
    summary: 'Inspect a Visio .vsdx: pages, shapes, text, kinds, stencils, validate/audit.',
    actions: ['open', 'text', 'get_shape', 'list', 'kinds', 'capabilities', 'guide',
      'shape_list', 'stencils', 'stencil_info', 'validate', 'audit_full', 'probe'],
  },
  {
    name: 'visio_draw',
    summary: 'Create and edit drawings: shapes (incl. freeform), text, cells, props, move, align, swimlane, undo/redo.',
    actions: ['create', 'set_text', 'set_cell', 'set_prop', 'add_shape', 'add_freeform', 'move',
      'align', 'swimlane', 'duplicate', 'delete', 'normalize', 'shape_save', 'stencil_add', 'set_formula',
      'undo', 'redo'],
  },
  {
    name: 'visio_connect',
    summary: 'Wire shapes: connectors, styled routes, anchors, bends, endpoints and route control.',
    actions: ['connect', 'connect_styled', 'add_anchor', 'route_style', 'set_route', 'bend',
      'clear_route', 'move_endpoint', 'set_end_direction'],
  },
  {
    name: 'visio_export',
    summary: 'Render output: export SVG/PNG, per-page snapshots, stencil contact sheets.',
    actions: ['export', 'snapshot', 'stencil_sheet'],
  },
]

const SHARED_NOTE = ' Coordinates are inches with the origin at the bottom-left of the page;'
  + ' shape bbox = {x,y,w,h}; a failed call is a tool error, never a fake success.'

export function registerAgentTool(ctx, config) {
  const tools = ctx.get('tools') ?? ctx.tools
  if (typeof tools?.register !== 'function') return undefined
  const handlers = buildHandlers(ctx, config)
  const known = new Set(Object.keys(handlers))

  const disposers = []
  for (const group of TOOL_GROUPS) {
    const actions = group.actions.filter((action) => known.has(action))
    if (!actions.length) continue
    const dispose = tools.register({
      name: group.name,
      description: group.summary + SHARED_NOTE,
      parameters: toolParameters(actions, buildHandlers),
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
        if (!actions.includes(action)) {
          throw new Error(group.name + ': unknown action "' + action + '". Available: '
            + actions.join(', '))
        }
        try {
          return await handlers[action](args)
        } catch (error) {
          // A failed drawing edit must fail the tool call: returning "visio failed: ..."
          // as ordinary text made the model believe the edit had been applied.
          throw new Error(group.name + ' ' + action + ' failed: ' + messageOf(error))
        }
      },
    })
    if (typeof dispose === 'function') disposers.push(dispose)
  }
  linked = disposers.length > 0
  return () => {
    for (const dispose of disposers) { try { dispose() } catch { /* ignore */ } }
    linked = false
  }
}
