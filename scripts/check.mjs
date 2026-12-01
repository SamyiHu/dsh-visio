#!/usr/bin/env node
/**
 * Dependency-free structural check: `npm run check`.
 *
 * It answers the questions a reviewer would otherwise ask by eye:
 *   1. does every JS file still parse, and does every engine module compile?
 *   2. do the tool handlers and the Python ACTIONS table agree?
 *   3. does client.js advertise the same build as package.json?
 *   4. is every runtime file the plugin loads actually published (package.json files)?
 *
 * Run it before `npm test`: it fails in a second, the test suite takes a minute.
 */
import { spawnSync } from 'node:child_process'
import { readFileSync, readdirSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)))
const failures = []

function fail(message) {
  failures.push(message)
}

function jsFiles() {
  const out = []
  const walk = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      if (entry.name === 'node_modules' || entry.name === '.git' || entry.name === '_out' || entry.name === 'vendor') continue
      const full = join(dir, entry.name)
      if (entry.isDirectory()) walk(full)
      else if (/\.(m?js)$/.test(entry.name)) out.push(full)
    }
  }
  walk(ROOT)
  return out.sort()
}

// 1a. syntax
for (const file of jsFiles()) {
  const run = spawnSync(process.execPath, ['--check', file], { encoding: 'utf8' })
  if (run.status !== 0) fail('syntax: ' + relative(ROOT, file) + '\n' + (run.stderr || '').trim())
}

// 1b. python compiles
const engineDir = join(ROOT, 'engine')
for (const name of readdirSync(engineDir).filter((n) => n.endsWith('.py'))) {
  const run = spawnSync(process.env.PYTHON || 'python', ['-m', 'py_compile', join(engineDir, name)], { encoding: 'utf8' })
  if (run.status !== 0) fail('py_compile: engine/' + name + '\n' + (run.stderr || '').trim())
}

// 2. every engine action the tool handlers call must exist in the Python registry
//    (the engine also serves the panel-only actions — render/svg/stat/set_cells —
//    so this is a one-way check: no dangling reference, no missing implementation)
const { internals } = await import('../index.js')
const handlers = Object.keys(internals.buildHandlers({ get: () => undefined }, {})).sort()
const bridgeSource = readFileSync(join(engineDir, 'visio_bridge.py'), 'utf8')
const table = bridgeSource.slice(bridgeSource.indexOf('ACTIONS = {'), bridgeSource.indexOf('}', bridgeSource.indexOf('ACTIONS = {')))
const engineActions = [...table.matchAll(/^\s{4}"([a-z_0-9]+)":/gm)].map((m) => m[1]).sort()
const actionsSource = readFileSync(join(ROOT, 'lib', 'actions.js'), 'utf8')
const called = [...new Set([...actionsSource.matchAll(/action: '([a-z_0-9]+)'/g)].map((m) => m[1]))].sort()
for (const action of called) if (!engineActions.includes(action)) fail('handler calls a missing engine action: ' + action)
if (handlers.length < 40) fail('only ' + handlers.length + ' tool actions — the action table lost entries')
// every action belongs to exactly one agent tool group
const { TOOL_GROUPS } = await import('../lib/agent-tool.js')
const claimed = new Map()
for (const group of TOOL_GROUPS) {
  for (const action of group.actions) {
    if (claimed.has(action)) fail('action ' + action + ' is in two tools: ' + claimed.get(action) + ' and ' + group.name)
    claimed.set(action, group.name)
    if (!handlers.includes(action)) fail('tool ' + group.name + ' advertises unknown action ' + action)
  }
}
for (const action of handlers) {
  if (!claimed.has(action)) fail('action ' + action + ' belongs to no agent tool')
}
const expected = [...new Set([...actionsSource.matchAll(/action: '([a-z_0-9]+)'/g)].map((m) => m[1]))]

// 3. client build == package version
const pkg = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8'))
const client = readFileSync(join(ROOT, 'client.js'), 'utf8')
const build = /CLIENT_BUILD = '([^']+)'/.exec(client)?.[1]
if (build !== pkg.version) fail('client build ' + build + ' != package version ' + pkg.version)

// 4. published files cover what the runtime loads
const runtime = ['index.js', 'client.js', 'cordis.patch.yml', ...readdirSync(join(ROOT, 'lib')).map((n) => 'lib/' + n)]
for (const file of runtime) {
  const covered = pkg.files.some((pattern) => pattern === file || (pattern.endsWith('/*.js') && file.startsWith(pattern.slice(0, -5))))
  if (!covered) fail('package.json files[] does not publish ' + file)
}

// 4b. the version about to ship has its own changelog section (the release body
//     is generated from it, so a missing one would publish empty notes)
const changelog = readFileSync(join(ROOT, 'CHANGELOG.md'), 'utf8')
if (!new RegExp('^##\\s+' + pkg.version.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(\\s|$)', 'm').test(changelog)) {
  fail('CHANGELOG.md has no "## ' + pkg.version + '" section')
}

// 5. the tools row keeps its display name (DSH reads <specifier>/locale/<lang>.json)
for (const lang of ['zh', 'en']) {
  const file = join(ROOT, 'tools', 'locale', lang + '.json')
  let meta
  try {
    meta = JSON.parse(readFileSync(file, 'utf8')).meta
  } catch {
    fail('tools/locale/' + lang + '.json is missing — the plugin page would show the raw module id')
  }
  if (meta && (!meta.title || !meta.description)) fail('tools/locale/' + lang + '.json needs meta.title and meta.description')
}
if (!pkg.exports['./tools/locale/*.json']) fail('package.json must export ./tools/locale/*.json for the row metadata')

if (failures.length) {
  console.error('check failed (' + failures.length + '):')
  for (const message of failures) console.error('  - ' + message)
  process.exit(1)
}
console.log('check ok: ' + jsFiles().length + ' js files, ' + handlers.length + ' tool actions, ' + called.length + ' engine calls, build ' + build)
