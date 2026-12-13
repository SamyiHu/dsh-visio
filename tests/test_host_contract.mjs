/**
 * Host contract tests: the tool schema, the action table, the /op path guard and
 * the bridge payloads.  The last check registers the plugin's real routes and
 * does one genuine round trip through the Python bridge (as the master suite did).
 *
 * Run:  node tests/test_host_contract.mjs   (needs Python on PATH for the route check)
 */
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, utimesSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { apply, internals } from '../index.js'
import { apply as applyTools } from '../tools/index.js'

const HERE = dirname(fileURLToPath(import.meta.url))
// Never touch the real ~/.dsh/visio-agent.json: this suite flips the switch.
process.env.DSH_VISIO_AGENT_PREF = join(HERE, '_out', 'agent-pref.json')
rmSync(join(HERE, '_out', 'agent-pref.json'), { force: true })   // start from "enabled"
const ROOT = dirname(HERE)
const results = []

async function check(name, fn) {
  try {
    await fn()
    results.push([true, name, ''])
  } catch (error) {
    results.push([false, name, error instanceof Error ? error.message : String(error)])
  }
}

function assert(condition, message) {
  if (!condition) throw new Error(message)
}

/** Escape a literal path for embedding in a RegExp. */
function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

const ctx = { get: () => undefined }
const config = {}
const handlers = internals.buildHandlers(ctx, config)
const actions = Object.keys(handlers)

/** Collect the bridge actions the engine actually implements. */
function bridgeActions() {
  const source = readFileSync(join(ROOT, 'engine', 'visio_bridge.py'), 'utf8')
  const block = source.slice(source.indexOf('ACTIONS = {'))
  const body = block.slice(0, block.indexOf('\n}'))
  return new Set([...body.matchAll(/^\s*"([a-z_]+)":/gm)].map((m) => m[1]))
}

await check('action table: the schema enum is generated from the handlers', () => {
  const schema = internals.toolParameters(actions)
  const advertised = schema.properties.action.enum
  assert(Array.isArray(advertised) && advertised.length === actions.length,
    'enum length ' + (advertised || []).length + ' != ' + actions.length)
  assert(new Set(advertised).size === advertised.length, 'duplicate action in the enum')
  assert(!advertised.includes('connect_styled') || actions.includes('connect_styled'),
    'schema advertises an action with no handler')
  assert(schema.additionalProperties === false, 'schema must stay strict')
})

await check('action table: every advertised action exists in the engine', () => {
  const available = bridgeActions()
  const alias = {
    set_cell: 'set_cells',
    add_freeform: 'add_shape',
    audit_full: 'audit_full',
  }
  const missing = actions
    .map((action) => alias[action] || action)
    .filter((action) => !available.has(action))
  assert(missing.length === 0, 'advertised but not implemented by the bridge: ' + missing.join(', '))
})

await check('action table: every args.X a handler reads is declared in the schema', () => {
  const source = internals.buildHandlers.toString()
  const used = new Set([...source.matchAll(/args\.([A-Za-z_][A-Za-z0-9_]*)/g)].map((m) => m[1]))
  const declared = new Set(Object.keys(internals.TOOL_PARAMS))
  const undeclared = [...used].filter((name) => !declared.has(name))
  assert(undeclared.length === 0,
    'read by a handler but dropped by additionalProperties:false -> ' + undeclared.join(', '))
  assert(declared.has('fill') && declared.has('line') && declared.has('which') && declared.has('review'),
    'the parameters that used to be missing are still missing')
})

await check('snapshot: review and dpi reach the engine', async () => {
  let sent = null
  await handlers.snapshot({ path: 'C:/x/y.vsdx', page: 1, review: true, dpi: 200 },
    { call: async (payload) => { sent = payload; return { pages: 1, files: ['a.png'], report: { counts: { error: 0, warn: 0, info: 0 }, issues: [] } } } })
  assert(sent, 'no bridge call')
  assert(sent.review === true, 'review was dropped before the engine saw it')
  assert(sent.dpi === 200, 'dpi was dropped')
})

await check('snapshot: the review report is rendered into the tool text', async () => {
  const out = await handlers.snapshot({ path: 'C:/x/y.vsdx', review: true },
    { call: async () => ({ pages: 1, files: ['a.png'], report: { counts: { error: 1, warn: 0, info: 0 }, issues: [{ level: 'error', code: 'overlap', shape: '3', message: 'overlaps #4' }] } }) })
  assert(out.text.includes('review: errors 1'), out.text)
  assert(out.text.includes('overlap'), out.text)
})

await check('add_shape: fill/line/font styling reaches the engine', async () => {
  let sent = null
  await handlers.add_shape({ path: 'C:/x/y.vsdx', kind: 'rect', x: 1, y: 1, w: 2, h: 1,
    fill: '#17365D', line: '#8A3D12', font_color: '#FFFFFF', text_bg: true, bold: true },
  { call: async (payload) => { sent = payload; return { notice: '', pages: [], shapes: [], page: 1, pageCount: 1, pageName: 'p', pageSize: { w: 1, h: 1 }, path: 'C:/x/y.vsdx' } } })
  assert(sent.fill === '#17365D' && sent.line === '#8A3D12', JSON.stringify(sent))
})

await check('errors: a failed edit rejects instead of returning text', async () => {
  let threw = false
  try {
    await handlers.set_text({ path: 'C:/x/y.vsdx', shape_id: '9', text: 'x' },
      { call: async () => { throw new Error('shape 9 not found') } })
  } catch {
    threw = true
  }
  assert(threw, 'a failing bridge call resolved as success')
})

await check('tools: one grouped tool per domain, each advertising only its own actions', async () => {
  const registered = []
  const toolsCtx = {
    get: () => ({ register: (def) => { registered.push(def); return () => {} } }),
    effect: (fn) => fn(),
    logger: () => ({ warn: () => {} }),
  }
  internals.registerTool(toolsCtx, config)
  const handlers = Object.keys(internals.buildHandlers(toolsCtx, config))
  assert(registered.length >= 2, 'the plugin should expose grouped tools, not one omnibus tool')
  const advertised = []
  for (const definition of registered) {
    const actions = definition.parameters.properties.action.enum
    assert(Array.isArray(actions) && actions.length, definition.name + ' advertises no actions')
    for (const action of actions) {
      assert(handlers.includes(action), definition.name + ' advertises unknown action ' + action)
      assert(!advertised.includes(action), action + ' is advertised by two tools')
      advertised.push(action)
    }
    // every tool must reject an action that belongs to another group
    const foreign = handlers.find((action) => !actions.includes(action))
    let threw = false
    try {
      await definition.execute({ action: foreign })
    } catch {
      threw = true
    }
    assert(threw, definition.name + ' accepted an action from another group')
  }
  const missing = handlers.filter((action) => !advertised.includes(action))
  assert(missing.length === 0, 'actions with no tool: ' + missing.join(', '))
  assert(registered.every((definition) => /^visio_/.test(definition.name)),
    'tool names should be prefixed so the plugin page groups them')
})

await check('tools row: the panel switch unregisters and re-registers the four tools', async () => {
  const registered = []
  const toolsCtx = {
    effect(fn) { const dispose = fn(); return typeof dispose === 'function' ? dispose : () => {} },
    get: (name) => (name === 'tools' ? {
      register(def) { registered.push(def); return () => { const i = registered.indexOf(def); if (i >= 0) registered.splice(i, 1) } },
      effect(fn) { fn(); return () => {} },
      logger: () => ({ warn: () => {} }),
    } : undefined),
    logger: () => ({ warn: () => {} }),
  }
  const stop = applyTools(toolsCtx, {})
  assert(registered.length === 4, 'tools row should register four tools, saw ' + registered.length)
  internals.agentLinked && assert(internals.agentLinked() === true, 'linked flag should be true')
  internals.notifyAgentToggle(false)
  assert(registered.length === 0, 'switching the agent off should unregister every tool')
  internals.notifyAgentToggle(true)
  assert(registered.length === 4, 'switching back on should register them again')
  if (typeof stop === 'function') stop()
})

await check('fingerprint: every engine module is watched', () => {
  const files = readdirSync(join(ROOT, 'engine')).filter((n) => n.endsWith('.py') || n.endsWith('.json'))
  const fingerprint = internals.engineFingerprint()
  const missing = files.filter((name) => !fingerprint.includes(name + ':'))
  assert(missing.length === 0, 'not watched, so an edit would keep serving stale code: ' + missing.join(', '))
})

await check('path guard: writes stay inside the folders the user opened', () => {
  const stops = new internals.PathStops()
  const folder = join(ROOT, '_guardwork')
  const outside = join(ROOT, '_guardoutside')
  stops.add(folder)
  assert(stops.covers(join(folder, 'a.vsdx')), 'a file in the opened folder must be allowed')
  assert(stops.covers(join(folder, 'sub', 'a.vsdx')), 'a subfolder must be allowed')
  assert(!stops.covers(join(outside, 'a.vsdx')), 'a sibling folder must not be allowed')
  assert(!stops.covers(join(folder, '..', '_guardoutside', 'a.vsdx')), '.. must not escape the folder')
  assert(!stops.covers(join(outside, 'System32', 'x.svg')), 'an unrelated folder must not be allowed')
})

await check('path guard: export refuses another suffix and an outside folder', () => {
  const stops = new internals.PathStops()
  const folder = join(ROOT, '_guardwork')
  const outside = join(ROOT, '_guardoutside')
  stops.add(folder)
  const bad = [
    { action: 'export', path: join(folder, 'a.vsdx'), format: 'svg', out: join(folder, 'a.txt') },
    { action: 'export', path: join(folder, 'a.vsdx'), format: 'png', out: join(folder, 'a.svg') },
    { action: 'export', path: join(folder, 'a.vsdx'), format: 'svg', out: join(outside, 'x.svg') },
    { action: 'create', dir: join(outside, 'System32'), name: 'x' },
    { action: 'snapshot', path: join(folder, 'a.vsdx'), out: outside },
  ]
  for (const body of bad) {
    let threw = false
    try {
      internals.guardRequest(stops, body, ctx, config)
    } catch {
      threw = true
    }
    assert(threw, 'allowed: ' + JSON.stringify(body))
  }
  const shot = { action: 'snapshot', path: join(folder, 'a.vsdx'), out: 'preview' }
  internals.guardRequest(stops, shot, ctx, config)
  assert(shot.out === join(folder, 'preview'),
    'a relative snapshot folder must be anchored next to the drawing, got ' + shot.out)
  const ok = { action: 'export', path: join(folder, 'a.vsdx'), format: 'svg', out: 'preview.svg' }
  internals.guardRequest(stops, ok, ctx, config)
  assert(new RegExp(escapeRegExp(folder) + '[/\\\\]preview\\.svg$').test(ok.out),
    'a relative out must be anchored next to the drawing, got ' + ok.out)
})

await check('path guard: a listing unlocks writes only when the panel grants it', () => {
  const stops = new internals.PathStops()
  const picked = join(ROOT, '_guardpicked')
  const listBody = { action: 'list', dir: picked }
  internals.guardRequest(stops, listBody, ctx, config)
  let refused = false
  try {
    internals.guardRequest(stops, { action: 'create', dir: picked, name: 'fresh' }, ctx, config)
  } catch {
    refused = true
  }
  assert(refused, 'a bare listing (which reads are allowed to do) unlocked the folder for writes')

  internals.rememberPaths(stops, { dir: picked }, { grant: true })
  internals.guardRequest(stops, { action: 'create', dir: picked, name: 'fresh' }, ctx, config)
  assert(stops.covers(join(picked, 'fresh.vsdx')), 'create was refused after the panel granted the folder')

  const opened = join(ROOT, '_guardopened')
  internals.rememberPaths(stops, { path: join(opened, 'x.vsdx') })
  assert(stops.covers(join(opened, 'x.vsdx')), 'opening a drawing must make its folder writable')

  let mutationRefused = false
  try {
    internals.guardRequest(stops, { action: 'set_text', path: join(ROOT, 'nowhere', 'y.vsdx'), text: 'x' }, ctx, config)
  } catch {
    mutationRefused = true
  }
  assert(mutationRefused, 'editing a drawing outside every opened folder must be refused')
})

await check('bridge: the request right after an engine edit still succeeds', async () => {
  // Editing any engine file changes the fingerprint and makes the pool restart its
  // child. The request that triggered the restart used to fail ("engine exited with
  // code null") because the *old* child's exit handler nulled the pool's new child.
  const sample = join(ROOT, 'engine', 'kinds.py')
  const before = statSync(sample)
  const cold = await internals.runBridge(config, { action: 'ping' })
  assert(cold && cold.engine, 'cold ping failed: ' + JSON.stringify(cold))
  const later = new Date(Date.now() + 2000)
  utimesSync(sample, later, later)
  try {
    const after = await internals.runBridge(config, { action: 'ping' })
    assert(after && after.engine, 'the first request after an engine edit failed: ' + JSON.stringify(after))
  } finally {
    utimesSync(sample, before.atime, before.mtime)
  }
  const again = await internals.runBridge(config, { action: 'ping' })
  assert(again && again.engine, 'the pool did not recover: ' + JSON.stringify(again))
})

// ---- routes + real bridge round trip (carried over from the master suite) --
// The panel talks to the host over these routes; nothing else in this suite
// proves they exist and refuse cross-origin / malformed requests.
await check('routes: config and op register, and op does a real bridge round trip', async () => {
  const routes = []
  const out = join(HERE, '_route_out')
  rmSync(out, { recursive: true, force: true })
  mkdirSync(out, { recursive: true })
  const routeCtx = {
    get(name) {
      if (name === 'tools') return { register: () => () => {} }
      if (name === 'workingDirectory') return { defaultDirectory: out }
      return undefined
    },
    inject(deps, callback) {
      assert(deps.includes('tools') || deps.includes('webServer'), `unexpected inject ${deps}`)
      callback(routeCtx)
    },
    effect(fn) { const dispose = fn(); return typeof dispose === 'function' ? dispose : () => {} },
    logger: () => ({ warn: () => {} }),
    // The real webserver throws on a duplicate (kind, path): two registrations
    // for /agent used to abort apply() and leave /op missing (404 + 405).
    webServer: {
      register: (route) => {
        const key = route.kind + ' ' + route.path
        if (routes.some((existing) => existing.kind + ' ' + existing.path === key)) {
          throw new Error('webserver: duplicate ' + key)
        }
        routes.push(route)
        return () => {}
      },
    },
  }
  apply(routeCtx, {})
  const configRoute = routes.find((route) => route.path === '/dsh-visio/config')
  const opRoute = routes.find((route) => route.path === '/dsh-visio/op')
  assert(configRoute && opRoute, 'both routes must register')
  const agentRoutes = routes.filter((route) => route.path === '/dsh-visio/agent')
  assert(agentRoutes.length === 1, 'GET and POST /agent must share one route, not collide')
  assert(configRoute.kind === 'exact' && opRoute.kind === 'exact', 'routes must be exact-kind')

  const fakeResponse = () => ({
    status: 0, headers: {}, body: '',
    writeHead(status, headers) { this.status = status; Object.assign(this.headers, headers ?? {}) },
    end(body) { this.body = body ?? '' },
  })
  const invoke = async (route, request) => {
    const response = fakeResponse()
    await route.handler(request, response)
    let parsed
    try { parsed = JSON.parse(response.body) } catch { parsed = response.body }
    return { status: response.status, body: parsed, headers: response.headers }
  }
  const post = (body, headers = {}) => ({
    method: 'POST',
    headers: { host: '127.0.0.1:60764', ...headers },
    async *[Symbol.asyncIterator]() { yield Buffer.from(JSON.stringify(body)) },
  })

  const configResult = await invoke(configRoute, { method: 'GET', headers: {} })
  assert(configResult.status === 200, 'config status ' + configResult.status)
  assert(configResult.body.ok === true, 'config must report ok')
  assert(configResult.body.defaultFolder === out, 'config defaultFolder should follow the working directory')
  assert(configResult.body.workspace === out,
    'config workspace should report the agent working directory the panel follows')
  assert(configResult.body.pythonOk === true, 'the bridge ping must succeed')
  assert(/visio_bridge/.test(configResult.body.engine), 'config engine tag missing')

  const drawing = join(out, 'Route contract.vsdx')
  // the engine's create takes dir+name (master's suite used the old dir+title signature)
  const created = await invoke(opRoute, post({ action: 'create', dir: out, name: 'Route contract', width: 11, height: 8.5 }))
  assert(created.status === 200 && created.body.ok === true, 'create via /op failed: ' + JSON.stringify(created.body))
  assert(existsSync(drawing), 'the drawing was not written')

  const opened = await invoke(opRoute, post({ action: 'open', path: drawing }))
  assert(opened.status === 200 && opened.body.ok === true, 'open via /op failed')
  // an empty page has no shape groups yet; add one, then the svg must carry ids
  const added = await invoke(opRoute, post({ action: 'add_shape', path: drawing, kind: 'rect', x: 1, y: 4, w: 2, h: 1, text: 'A' }))
  assert(added.status === 200 && added.body.ok === true, 'add_shape via /op failed: ' + JSON.stringify(added.body))
  assert(typeof added.body.svg === 'string' && added.body.svg.includes('data-shape-id'),
    'open must return the rendered svg with shape ids')

  const crossOrigin = await invoke(opRoute, post({ action: 'open', path: drawing }, { origin: 'http://evil.example' }))
  assert(crossOrigin.status === 403, 'a cross-origin op must be refused')

  const badJson = await invoke(opRoute, {
    method: 'POST',
    headers: { host: '127.0.0.1:60764' },
    async *[Symbol.asyncIterator]() { yield Buffer.from('{ not json') },
  })
  assert(badJson.status === 400, 'malformed JSON must be a 400')

  const missingPath = await invoke(opRoute, post({ action: 'open' }))
  assert(missingPath.status === 400 && /path is required/.test(missingPath.body.error ?? ''),
    'open without a path must fail with "path is required"')

  const wrongMethod = await invoke(configRoute, { method: 'POST', headers: {} })
  assert(wrongMethod.status === 405, 'config must refuse POST')

  const relative = await invoke(opRoute, post({ action: 'open', path: 'Route contract.vsdx' }))
  assert(relative.status === 200 && relative.body.name === 'Route contract.vsdx',
    'a relative path must resolve against the default folder')

  assert(typeof configResult.body.pillowOk === 'boolean', 'config must report pillowOk boolean')
  assert(typeof configResult.body.canAutoInstallPython === 'boolean', 'config must report canAutoInstallPython boolean')
  assert(typeof configResult.body.platform === 'string' && configResult.body.platform.length > 0, 'config must report platform')

  const setupRoute = routes.find((entry) => entry.path === '/dsh-visio/setup-python')
  assert(setupRoute, 'setup-python route must register')
  const setupCross = await invoke(setupRoute, post({}, { origin: 'http://evil.example' }))
  assert(setupCross.status === 403, 'cross-origin setup-python must be refused')

  const explicit = internals.detectPython({ pythonPath: 'C:/custom/python.exe' })
  assert(explicit === 'C:/custom/python.exe', 'explicit pythonPath config must bypass auto-detection')
  internals.resetPythonCache()
  const detected = internals.detectPython({})
  assert(typeof detected === 'string' && detected.length > 0, 'detectPython must resolve a non-empty interpreter')

  rmSync(out, { recursive: true, force: true })
})

let bad = 0
for (const [ok, name, message] of results) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : '  <- ' + message))
  bad += ok ? 0 : 1
}
console.log('\n' + (results.length - bad) + '/' + results.length + ' ok')
process.exit(bad ? 1 : 0)
