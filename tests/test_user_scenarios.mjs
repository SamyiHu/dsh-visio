#!/usr/bin/env node
/**
 * User-scenario QA: the flows a person (or their agent) actually performs, driven
 * through the same HTTP surface the panel uses, against the real Python engine.
 *
 *   node tests/test_user_scenarios.mjs
 *
 * Covers: first run → create → draw → connect → edit → export → undo/redo,
 * the agent tool path, and the awkward things users do (paste junk text,
 * overwrite a drawing, export to a new folder, edit a drawing outside the panel).
 */
import { createServer } from 'node:http'
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { apply } from '../index.js'
import { disposePools } from '../lib/bridge.js'
import { apply as applyTools } from '../tools/index.js'

const HERE = dirname(fileURLToPath(import.meta.url))
const OUT = join(HERE, '_out', 'scenarios')
process.env.DSH_VISIO_AGENT_PREF = join(OUT, 'agent-pref.json')
const ELSEWHERE = join(HERE, '_out', 'scenarios-outside')

rmSync(join(HERE, '_out'), { recursive: true, force: true })
mkdirSync(OUT, { recursive: true })
mkdirSync(ELSEWHERE, { recursive: true })

const results = []
const check = async (name, fn) => {
  try { await fn(); results.push([true, name, '']) }
  catch (error) { results.push([false, name, error instanceof Error ? error.message : String(error)]) }
}
const assert = (cond, message) => { if (!cond) throw new Error(message) }

// ---- host wiring: the same context the desktop app gives the plugin ----------
const routes = new Map()
const toolDefs = []
const toolsService = {
  register(def) { toolDefs.push(def); return () => {} },
  effect(fn) { fn(); return () => {} },
  logger: () => ({ warn: () => {} }),
}
const ctx = {
  effect(fn) { const dispose = fn(); return typeof dispose === 'function' ? dispose : () => {} },
  get(name) {
    if (name === 'workingDirectory') return { defaultDirectory: OUT }
    if (name === 'tools') return toolsService
    return undefined
  },
  inject(deps, callback) {
    if (deps.includes('tools')) callback({ ...toolsService, get: (n) => (n === 'tools' ? toolsService : undefined) })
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
  logger: () => ({ warn: () => {} }),
}
apply(ctx, { defaultFolder: OUT })
applyTools(ctx, {})

const server = createServer((request, response) => {
  const url = new URL(request.url, 'http://127.0.0.1')
  const route = routes.get(url.pathname)
  if (!route) { response.writeHead(404); response.end(); return }
  route.handler(request, response)
})
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
const BASE = 'http://127.0.0.1:' + server.address().port

const getJson = async (path) => {
  const response = await fetch(BASE + path, { headers: { accept: 'application/json' } })
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error('GET ' + path + ' -> ' + response.status + ' ' + (body?.error ?? ''))
  return body
}
const op = async (body) => {
  const response = await fetch(BASE + '/dsh-visio/op', {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  })
  const payload = await response.json().catch(() => null)
  if (!response.ok || payload?.ok === false) {
    const error = new Error(payload?.error ?? ('HTTP ' + response.status))
    error.status = response.status
    throw error
  }
  return payload
}
const tool = (name) => toolDefs.find((def) => def.name === name)

try {
  // ---------------------------------------------------------------- first run
  await check('panel boots: /config answers with a workspace and a live engine', async () => {
    const config = await getJson('/dsh-visio/config')
    assert(config.ok, 'config not ok: ' + JSON.stringify(config))
    assert(config.pythonOk, 'the engine did not answer ping')
    assert(config.defaultFolder === OUT, 'unexpected default folder ' + config.defaultFolder)
  })

  await check('panel: the empty folder lists nothing and grants it for writing', async () => {
    const listed = await op({ action: 'list', dir: OUT, grant: true })
    assert(Array.isArray(listed.files) && listed.files.length === 0, 'expected an empty folder')
  })

  // ------------------------------------------------------- create + draw + wire
  const name = '登录流程'
  await check('user creates a drawing with a Chinese name', async () => {
    const state = await op({ action: 'create', dir: OUT, name, width: 11, height: 8.5, title: '登录流程' })
    assert(state.pageCount === 1, 'expected one page')
    assert(existsSync(state.path), 'the file was not written: ' + state.path)
    assert(state.path.endsWith('.vsdx'), 'bad suffix ' + state.path)
  })

  const path = join(OUT, name + '.vsdx')
  const ids = {}
  await check('user draws three boxes and connects them', async () => {
    for (const [key, x, y, text] of [['in', 1, 6, '输入账号'], ['chk', 4.5, 6, '校验'], ['home', 8, 6, '首页']]) {
      const state = await op({ action: 'add_shape', path, page: 1, kind: 'roundrect', x, y, w: 2, h: 0.9, text })
      const hit = state.shapes.filter((s) => s.text === text).pop()
      assert(hit, 'shape not found after add: ' + text)
      ids[key] = hit.id
    }
    await op({ action: 'connect', path, page: 1, from: ids.in, to: ids.chk, label: '提交' })
    await op({ action: 'connect', path, page: 1, from: ids.chk, to: ids.home, label: '通过' })
    const state = await op({ action: 'open', path, page: 1 })
    assert(state.shapes.filter((s) => s.connector).length === 2, 'expected two connectors')
    assert(state.svg.includes('<svg'), 'the panel got no SVG to paint')
  })

  await check('user edits text, moves a box, and the panel gets fresh state each time', async () => {
    await op({ action: 'set_text', path, page: 1, shape_id: ids.home, text: '登录成功' })
    const moved = await op({ action: 'move', path, page: 1, shape_id: ids.home, x: 8.2, y: 6.1 })
    const home = moved.shapes.find((s) => s.id === ids.home)
    assert(Math.abs(home.bbox.x - 8.2) < 0.001, 'move did not take: ' + home.bbox.x)
    assert(home.text === '登录成功', 'text did not take: ' + home.text)
  })

  await check('user exports PNG and SVG next to the drawing', async () => {
    const png = await op({ action: 'export', path, page: 1, format: 'png' })
    const svg = await op({ action: 'export', path, page: 1, format: 'svg' })
    assert(existsSync(png.out) && statSync(png.out).size > 2000, 'PNG missing or tiny: ' + png.out)
    assert(readFileSync(png.out).subarray(1, 4).toString() === 'PNG', 'PNG header is wrong')
    assert(readFileSync(svg.out, 'utf8').trim().startsWith('<svg'), 'SVG is not SVG')
  })

  await check('user checks the drawing and gets no errors', async () => {
    const report = await op({ action: 'validate', path, page: 1 })
    assert(report.counts.error === 0, 'validate found errors: ' + JSON.stringify(report.issues))
  })

  await check('user undoes and redoes the last edit', async () => {
    const undone = await op({ action: 'undo', path, page: 1 })
    assert(undone.canRedo >= 1, 'undo produced no redo entry')
    const redone = await op({ action: 'redo', path, page: 1 })
    assert(redone.canUndo >= 1, 'redo produced no undo entry')
  })

  await check('every save left a .bak next to the drawing, and none piled up past 20', async () => {
    const backups = readdirSync(OUT).filter((f) => f.includes('.vsdx.bak-'))
    assert(backups.length >= 1, 'no .bak beside the drawing')
    assert(backups.length <= 20, 'too many .bak files: ' + backups.length)
  })

  // --------------------------------------------------------------- agent flow
  await check('agent: "画一张登录流程图" through the real tool rows', async () => {
    const draw = tool('visio_draw')
    const wire = tool('visio_connect')
    const view = tool('visio_view')
    const exported = tool('visio_export')
    assert(draw && wire && view && exported, 'the four tool rows are not registered')

    const created = await draw.execute({ action: 'create', dir: OUT, name: 'agent-flow', title: 'Agent 流程' })
    const agentPath = join(OUT, 'agent-flow.vsdx')
    assert(created.text.includes('agent-flow.vsdx'), 'create did not report the file')

    const a = await draw.execute({ action: 'add_shape', path: agentPath, kind: 'terminator', x: 1, y: 5, w: 2, h: 0.8, text: '开始' })
    assert(a.text.includes('已添加形状'), 'add_shape failed: ' + a.text)
    await draw.execute({ action: 'add_shape', path: agentPath, kind: 'diamond', x: 4, y: 5, w: 2.2, h: 1, text: '有账号?' })
    await draw.execute({ action: 'add_shape', path: agentPath, kind: 'rect', x: 7.5, y: 5, w: 2, h: 0.8, text: '登录页' })

    const opened = await view.execute({ action: 'open', path: agentPath })
    const shapes = [...opened.text.matchAll(/#(\d+) \[/g)].map((m) => m[1])
    assert(shapes.length >= 3, 'open did not list the shapes: ' + opened.text.slice(0, 200))

    await wire.execute({ action: 'connect', path: agentPath, from: shapes[0], to: shapes[1], label: '进入' })
    await wire.execute({ action: 'connect', path: agentPath, from: shapes[1], to: shapes[2], label: '是' })

    const audit = await view.execute({ action: 'validate', path: agentPath })
    assert(audit.text.includes('errors 0'), 'validate reported errors: ' + audit.text.slice(0, 200))

    const shot = await exported.execute({ action: 'export', path: agentPath, format: 'png' })
    assert(shot.text.includes('exported'), 'export failed: ' + shot.text)
  })

  await check('agent: a failed edit is a tool error, not cheerful text', async () => {
    const draw = tool('visio_draw')
    let threw = false
    try { await draw.execute({ action: 'set_text', path, shape_id: 'does-not-exist', text: 'x' }) }
    catch (error) { threw = /failed/.test(String(error.message)) }
    assert(threw, 'a missing shape did not fail the tool call')
  })

  // --------------------------------------------- the awkward things users do
  await check('user pastes an emoji and a control character: the drawing still opens', async () => {
    const messy = '😀 登录成功\u0000\r\n第二行'
    await op({ action: 'set_text', path, page: 1, shape_id: ids.chk, text: messy })
    const state = await op({ action: 'open', path, page: 1 })
    const shape = state.shapes.find((s) => s.id === ids.chk)
    assert(shape.text.includes('😀'), 'the emoji was lost: ' + JSON.stringify(shape.text))
    assert(!shape.text.includes('\u0000'), 'a NUL survived into the drawing')
  })

  await check('user overwrites an existing drawing: the old bytes are kept as .bak', async () => {
    const before = readdirSync(OUT).filter((f) => f.includes('.vsdx.bak-')).length
    await op({ action: 'create', dir: OUT, name: 'agent-flow', width: 6, height: 4, overwrite: true })
    const after = readdirSync(OUT).filter((f) => f.includes('.bak-') && f.includes('agent-flow')).length
    assert(after >= 1, 'no backup was made before overwriting (had ' + before + ')')
  })

  await check('user exports to a brand-new folder picked in the dialog', async () => {
    // The panel navigates to the folder first (grant), then exports into it.
    await op({ action: 'list', dir: ELSEWHERE, grant: true })
    const out = join(ELSEWHERE, 'chart.svg')
    const result = await op({ action: 'export', path, page: 1, format: 'svg', out })
    assert(existsSync(result.out), 'export to a picked folder failed')
  })

  await check('user asks for a snapshot into a relative folder', async () => {
    const result = await op({ action: 'snapshot', path, page: 1, out: 'preview' })
    assert(result.files.length >= 1 && existsSync(result.files[0]), 'snapshot wrote nothing')
    assert(result.files[0].includes('preview'), 'snapshot ignored the relative folder: ' + result.files[0])
  })

  await check('a bad cell value is a clean 400, not a broken shape', async () => {
    let status = 0
    let message = ''
    try { await op({ action: 'set_cells', path, page: 1, shape_id: ids.home, cells: { Width: 'abc' } }) }
    catch (error) { status = error.status; message = String(error.message) }
    assert(status === 400, 'expected HTTP 400, got ' + status)
    assert(/must be a number/.test(message), 'unhelpful message: ' + message)
    const state = await op({ action: 'open', path, page: 1 })
    const home = state.shapes.find((s) => s.id === ids.home)
    assert(home.bbox.w > 0, 'the shape collapsed anyway')
  })

  await check('the guard refuses writes outside the folders the panel opened', async () => {
    const privateDir = join(HERE, '_out', 'private')
    mkdirSync(privateDir, { recursive: true })
    copyFileSync(path, join(privateDir, 'secret.vsdx'))    // a real drawing nobody opened here

    let createRefused = false
    try { await op({ action: 'create', dir: privateDir, name: 'x' }) }
    catch (error) { createRefused = /refusing to write outside/.test(String(error.message)) }
    assert(createRefused, 'create outside the granted folders was allowed')

    let editRefused = false
    try { await op({ action: 'set_text', path: join(privateDir, 'secret.vsdx'), text: 'hacked' }) }
    catch (error) { editRefused = /refusing to write outside/.test(String(error.message)) }
    assert(editRefused, 'editing a drawing outside the granted folders was allowed')
  })

  await check('a 200-inch page at 400 dpi fails with a readable message', async () => {
    const huge = join(OUT, 'huge.vsdx')
    await op({ action: 'create', dir: OUT, name: 'huge', width: 200, height: 200 })
    let message = ''
    try { await op({ action: 'export', path: huge, format: 'png', dpi: 400 }) }
    catch (error) { message = String(error.message) }
    assert(/too large to rasterise/.test(message), 'expected a readable size error, got: ' + message)
  })

  await check('a fresh engine process still opens everything that was written', async () => {
    // A new pool = new Python child, i.e. the same thing a DSH restart does.
    const { disposePools } = await import('../lib/bridge.js')
    disposePools()
    const state = await op({ action: 'open', path, page: 1 })
    assert(state.pageCount === 1 && state.shapes.length >= 4, 'the drawing did not survive a reload')
  })
} finally {
  disposePools()
  server.close()
}

let bad = 0
for (const [ok, name, message] of results) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : '  <- ' + message))
  // Surface the failure as a GitHub annotation: the step log is not readable from
  // outside CI, the check-run annotations are.
  if (!ok && process.env.GITHUB_ACTIONS) {
    console.log('::error title=user scenario::' + name + ' <- ' + String(message).replace(/\r?\n/g, ' '))
  }
  bad += ok ? 0 : 1
}
if (process.env.GITHUB_ACTIONS) {
  console.log('::notice::user scenarios: ' + (results.length - bad) + '/' + results.length + ' ok on ' + process.platform)
}
console.log('')
console.log(results.length - bad + '/' + results.length + ' scenarios ok')
process.exit(bad ? 1 : 0)
