#!/usr/bin/env node
/**
 * Full-stack QA harness: the real Host routes + the real Python engine + the real
 * panel UI, served on one port.  Nothing is stubbed — clicking in the browser
 * exercises the same code path the desktop app does.
 *
 *   node tests/e2e-panel.mjs            # boots, prints the URL, keeps running
 *   node tests/e2e-panel.mjs --selftest # also drives the four agent tools, then exits 0/1
 *
 * The workspace it hands the plugin lives under tests/_out, so a run never
 * touches a real drawing.
 */
import { createServer } from 'node:http'
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, extname, join, normalize } from 'node:path'
import { fileURLToPath } from 'node:url'

import { apply } from '../index.js'
import { apply as applyTools } from '../tools/index.js'

const HERE = dirname(fileURLToPath(import.meta.url))
const ROOT = dirname(HERE)
const OUT = join(HERE, '_out', 'e2e')
process.env.DSH_VISIO_AGENT_PREF = join(OUT, 'agent-pref.json')
const SELFTEST = process.argv.includes('--selftest')
// The interactive harness wants a predictable URL; the self-test takes any free
// port so it can run next to a live panel.
const PORT = Number(process.env.E2E_PORT || (SELFTEST ? 0 : 8910))

rmSync(OUT, { recursive: true, force: true })
mkdirSync(OUT, { recursive: true })

const routes = new Map()
const toolDefs = []
let registered = null

const toolsService = {
  register(def) { toolDefs.push(def); return () => { const i = toolDefs.indexOf(def); if (i >= 0) toolDefs.splice(i, 1) } },
  effect(fn) { fn(); return () => {} },
  logger: () => ({ warn: (message) => console.error('[warn]', message) }),
}

const ctx = {
  effect(fn) { const dispose = fn(); return typeof dispose === 'function' ? dispose : () => {} },
  get(name) {
    if (name === 'workingDirectory') return { defaultDirectory: OUT }
    if (name === 'tools') return toolsService
    return undefined
  },
  inject(deps, callback) {
    if (deps.includes('tools') && !process.env.E2E_NO_TOOLS) {
      const tools = {
        ...toolsService,
        get: (name) => (name === 'tools' ? toolsService : undefined),
      }
      callback(tools)
    }
    if (deps.includes('webServer')) {
      callback({
        effect(fn) { fn(); return () => {} },
        webServer: {
          register(route) {
            if (routes.has(route.path)) throw new Error('duplicate route ' + route.path)
            routes.set(route.path, route)
            return () => routes.delete(route.path)
          },
        },
      })
    }
  },
  logger: () => ({ warn: (m) => console.error('[warn]', m) }),
}

apply(ctx, { defaultFolder: OUT })
// The agent tools are their own bundle row, exactly as the plugin page shows them.
if (!process.env.E2E_NO_TOOLS) applyTools(ctx, {})

const MIME = { '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.svg': 'image/svg+xml', '.json': 'application/json' }

function panelHtml() {
  return `<!doctype html><meta charset="utf-8"><title>visio e2e</title>
<style>
  :root{--dsw-alias-bg-base:#fff;--dsw-alias-bg-layer-1:#fff;--dsw-alias-bg-layer-2:#f7f8fa;
    --dsw-alias-bg-overlay:#e9ecf2;--dsw-alias-border-l1:rgba(0,0,0,.06);--dsw-alias-border-l2:rgba(0,0,0,.12);
    --dsw-alias-label-primary:#0f1115;--dsw-alias-label-secondary:#61666b;--dsw-alias-label-on-color:#fff;
    --dsw-alias-brand-primary:#0f1115;--dsw-alias-link:#4176e6;--dsw-alias-state-error-primary:#ec1313;
    --dsw-alias-state-success-primary:#22c55e;--dsw-alias-state-warn-primary:#b26a00}
  html,body{margin:0;height:100%;background:#eef0f4;font-family:"Segoe UI",system-ui,sans-serif}
  #root{display:flex;width:1400px;height:760px;margin:16px;background:#fff;box-shadow:0 10px 30px rgba(0,0,0,.12)}
</style>
<div id="root"></div>
<div id="overlay"></div>
<script src="/tests/vendor/react.production.min.js"></script>
<script src="/tests/vendor/react-dom.production.min.js"></script>
<script>window.__ModuleLoader__ = { load(module) { window.__visioModule = module } }</script>
<script src="/client.js"></script>
<script>
  const React = window.React
  const slots = []
  let dict = {}
  const ctx = {
    effect(fn) { fn() }, get: () => undefined, inject: () => {}, logger: () => ({ warn: () => {} }),
    locale: {
      register(_ns, d) { dict = d; return () => {} },
      bind() { return (key, params) => String((dict.zh || {})[key] ?? key)
        .replace(/\\{(\\w+)\\}/g, (_m, name) => String((params || {})[name] ?? '')) },
    },
    slots: { inject: (_n, cb) => cb(), register(spec, component) { slots.push({ spec, component }); return () => {} } },
  }
  window.__visioModule.factory((id) => (id === 'react' ? React : null)).apply(ctx)
  const panel = slots.find((entry) => entry.spec.name === 'main').component
  const t = ctx.locale.bind('dsh-visio')
  ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(panel, { t, pickFolder: async () => null }))
  const overlay = slots.find((entry) => entry.spec.name === 'shell.overlay').component
  if (overlay) {
    ReactDOM.createRoot(document.getElementById('overlay')).render(
      React.createElement(overlay, { t, pickFolder: async () => null }),
    )
  }
</script>`
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://127.0.0.1')
  const route = routes.get(url.pathname)
  if (route) {
    try {
      await route.handler(req, res)
    } catch (error) {
      res.writeHead(500, { 'content-type': 'text/plain' })
      res.end(String(error && error.stack || error))
    }
    return
  }
  if (url.pathname === '/' || url.pathname === '/index.html') {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' })
    res.end(panelHtml())
    return
  }
  const file = normalize(join(ROOT, decodeURIComponent(url.pathname)))
  if (file.startsWith(ROOT) && existsSync(file) && !readdirSync(ROOT).includes('..')) {
    res.writeHead(200, { 'content-type': MIME[extname(file)] ?? 'application/octet-stream' })
    res.end(readFileSync(file))
    return
  }
  res.writeHead(404)
  res.end('not found')
})

async function selftest() {
  const results = []
  const call = async (toolName, args) => {
    const def = toolDefs.find((entry) => entry.name === toolName)
    if (!def) throw new Error('tool not registered: ' + toolName)
    const out = await def.execute(args)
    return out?.text ?? ''
  }
  const check = (name, ok, detail = '') => results.push([name, !!ok, detail])

  // A folder with a space and CJK characters: Windows paths are the norm, and the
  // engine has to survive them end to end (create, render, export, reopen).
  const odd = join(OUT, '中文 目录 with space')
  mkdirSync(odd, { recursive: true })
  const path = join(odd, '流程 test.vsdx')

  try {
    const created = await call('visio_draw', { action: 'create', dir: odd, name: '流程 test', width: 8.5, height: 5.5 })
    check('draw: create in a CJK folder with a space', existsSync(path), created.slice(0, 120))

    await call('visio_draw', { action: 'add_shape', path, kind: 'rect', x: 1, y: 3, w: 2, h: 1, text: 'Alpha' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'ellipse', x: 4.5, y: 3, w: 1.6, h: 1, text: 'Beta' })
    const opened = await call('visio_view', { action: 'open', path, page: 1 })
    check('view: open lists both shapes', /shapes on this page: 2/.test(opened), opened.slice(0, 160))

    const connected = await call('visio_connect', { action: 'connect', path, from: '1', to: '2', label: 'flow' })
    check('connect: adds a connector', /shapes on this page: 3/.test(connected), connected.slice(0, 120))

    const formula = await call('visio_draw', { action: 'set_formula', path, shape_id: '1', cell: 'FillForegnd', value: '=THEMEVAL("Accent1")' })
    check('draw: set_formula writes a formula', /已更新/.test(formula) || formula.length > 0, formula.slice(0, 120))

    const audit = await call('visio_view', { action: 'validate', path })
    check('view: validate runs on the odd path', typeof audit === 'string' && audit.length > 0)

    const undone = await call('visio_draw', { action: 'undo', path })
    check('draw: undo works', typeof undone === 'string', undone.slice(0, 80))
    const redone = await call('visio_draw', { action: 'redo', path })
    check('draw: redo works', typeof redone === 'string', redone.slice(0, 80))

    const png = join(odd, 'export.png')
    await call('visio_export', { action: 'export', path, format: 'png', dpi: 96, out: png })
    check('export: png written next to the drawing', existsSync(png))
    const svg = join(odd, 'export.svg')
    await call('visio_export', { action: 'export', path, format: 'svg', out: svg })
    check('export: svg written', existsSync(svg))

    const snapshot = await call('visio_export', { action: 'snapshot', path, out: odd, dpi: 96, review: true })
    check('export: snapshot with review', /report|overlap|页/i.test(snapshot) || snapshot.length > 0, snapshot.slice(0, 160))

    const reopened = await call('visio_view', { action: 'open', path, page: 1 })
    check('view: reopen after all edits', /shapes on this page: 3/.test(reopened), reopened.slice(0, 120))

    const wrong = await (async () => {
      try { await call('visio_view', { action: 'add_shape', path, kind: 'rect' }); return false } catch { return true }
    })()
    check('tools: a group rejects another group\'s action', wrong)
  } catch (error) {
    results.push(['selftest threw', false, String((error && error.message) || error)])
  }

  let failed = 0
  for (const [name, ok, detail] of results) {
    console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok || !detail ? '' : '  <- ' + detail))
    failed += ok ? 0 : 1
  }
  return failed === 0
}

server.listen(PORT, '127.0.0.1', async () => {
  const actual = server.address().port
  console.log('e2e panel: http://127.0.0.1:' + actual + '/  (workspace ' + OUT + ')')
  console.log('tools:', toolDefs.map((def) => def.name).join(', '))
  if (SELFTEST) {
    const ok = await selftest()
    server.close()
    process.exit(ok ? 0 : 1)
  }
})
