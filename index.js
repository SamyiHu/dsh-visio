/**
 * DSH Visio — Host half.
 *
 * Wraps the pure-Python .vsdx engine in the two surfaces the panel and the model
 * use, and nothing else: the implementation lives in ./lib.
 *
 *   GET  /dsh-visio/config  → default folder + engine probe
 *   GET  /dsh-visio/agent   → is the agent tool registered?
 *   POST /dsh-visio/agent   → flip that switch (persisted in ~/.dsh)
 *   POST /dsh-visio/op      → one bridge request, e.g. {action:"open", path}
 *
 * lib/bridge.js     Python child pool, engine fingerprint, timeouts
 * lib/paths.js      which folders the plugin may write to
 * lib/http.js       route()/JSON/same-origin helpers
 * lib/schema.js     tool parameters + action help text
 * lib/actions.js    one handler per action (the schema enum comes from here)
 * lib/format.js     bridge state → the text the model reads
 * lib/agent-tool.js tool registration + the on-disk switch
 */
import { readFileSync } from 'node:fs'
import { access } from 'node:fs/promises'
import { dirname, isAbsolute, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { buildHandlers } from './lib/actions.js'
import { readAgentPref, registerAgentTool, writeAgentPref } from './lib/agent-tool.js'
import { disposePools, engineFingerprint, pythonOf, runBridge } from './lib/bridge.js'
import { formatState } from './lib/format.js'
import { json, readBody, route, sameOrigin } from './lib/http.js'
import { defaultFolder, guardRequest, PathStops, rememberPaths, workspaceFolder } from './lib/paths.js'
import { TOOL_PARAMS, toolParameters } from './lib/schema.js'
import { BadRequest, messageOf } from './lib/util.js'

const ROUTE_PREFIX = '/dsh-visio'

const here = dirname(fileURLToPath(import.meta.url))
// Read the manifest once so /config reports the same build as the panel footer.
const pkg = JSON.parse(readFileSync(join(here, 'package.json'), 'utf8'))

export function apply(ctx, config = {}) {
  ctx.effect(() => () => disposePools(), 'dsh-visio: bridge pool')

  // The drawing tool is optional: some people want the panel only.  The switch
  // lives in the panel header; the choice is persisted under ~/.dsh.
  // `linked` = the Host has a tools service and our four tools are registered;
  // without it the panel still edits drawings, the agent just cannot see them.
  const agentState = { enabled: config.agentTool === false ? false : readAgentPref(), dispose: null, linked: false }
  let toolCtxRef = null
  const syncAgentTool = () => {
    if (toolCtxRef === null) return
    if (agentState.enabled) {
      if (agentState.dispose !== null) return
      try {
        const dispose = registerAgentTool(toolCtxRef, config)
        agentState.dispose = typeof dispose === 'function' ? dispose : null
        agentState.linked = agentState.dispose !== null
      } catch (error) {
        try {
          toolCtxRef.logger('dsh-visio').warn(`agent tool not registered: ${messageOf(error)}`)
        } catch {
          /* logging is optional */
        }
      }
    } else if (agentState.dispose !== null) {
      try { agentState.dispose() } catch { /* ignore */ }
      agentState.dispose = null
      agentState.linked = false
    }
  }
  ctx.inject(['tools'], (toolCtx) => {
    toolCtxRef = toolCtx
    toolCtx.effect(() => {
      syncAgentTool()
      return () => {
        if (agentState.dispose !== null) {
          try { agentState.dispose() } catch { /* ignore */ }
        }
        agentState.dispose = null
        agentState.linked = false
        toolCtxRef = null
      }
    }, 'dsh-visio: agent tool')
  })

  ctx.inject(['webServer'], (hostCtx) => {
    const webServer = hostCtx.webServer
    if (typeof webServer?.register !== 'function') return
    const stops = new PathStops()
    stops.add(defaultFolder(ctx, config))
    const routes = [
      route(ctx, `${ROUTE_PREFIX}/config`, ['GET'], async ({ response }) => {
        const folder = defaultFolder(ctx, config)
        let pythonOk = true
        try {
          await runBridge(config, { action: 'ping' })
        } catch {
          pythonOk = false
        }
        let folderOk = true
        try {
          await access(folder)
        } catch {
          folderOk = false
        }
        json(response, 200, {
          ok: true,
          defaultFolder: folder,
          // The agent's own working directory: the panel follows it by default,
          // so a drawing the model just made is one click away without typing a path.
          workspace: workspaceFolder(ctx),
          folderOk,
          python: pythonOf(config),
          pythonOk,
          engine: `visio_bridge/${pkg.version}`,
        })
      }),
      // One route, two methods: the webserver refuses to register the same path
      // twice (a duplicate throws), and that used to abort the rest of apply()
      // so /op never existed — the panel showed "HTTP 405" next to "HTTP 404".
      route(ctx, `${ROUTE_PREFIX}/agent`, ['GET', 'POST'], async ({ method, request, response }) => {
        if (method === 'GET') {
          json(response, 200, { ok: true, enabled: agentState.enabled, linked: agentState.linked })
          return
        }
        if (!sameOrigin(request)) {
          json(response, 403, { ok: false, error: 'Cross-origin request refused.' })
          return
        }
        const body = await readBody(request)
        agentState.enabled = body.enabled !== false
        writeAgentPref(agentState.enabled)
        syncAgentTool()
        json(response, 200, { ok: true, enabled: agentState.enabled, linked: agentState.linked })
      }),
      route(ctx, `${ROUTE_PREFIX}/op`, ['POST'], async ({ request, response }) => {
        if (!sameOrigin(request)) {
          json(response, 403, { ok: false, error: 'Cross-origin request refused.' })
          return
        }
        const body = await readBody(request)
        if (typeof body.action !== 'string' || !body.action) throw new BadRequest('action is required.')
        if (body.path !== undefined && typeof body.path === 'string' && !isAbsolute(body.path)) {
          body.path = resolve(defaultFolder(ctx, config), body.path)
        }
        guardRequest(stops, body, ctx, config)
        const result = await runBridge(config, body)
        rememberPaths(stops, result)
        json(response, 200, result)
      }),
    ]
    for (const entry of routes) {
      hostCtx.effect(() => webServer.register(entry), `dsh-visio: ${entry.path}`)
    }
  })
}

export const internals = {
  engineFingerprint, runBridge, formatState, pythonOf, defaultFolder, disposePools,
  toolParameters, buildHandlers, PathStops, guardRequest, rememberPaths, TOOL_PARAMS,
  registerTool: registerAgentTool }
