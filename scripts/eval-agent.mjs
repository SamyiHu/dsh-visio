#!/usr/bin/env node
/**
 * LLM-in-the-loop Agent evaluation harness for dsh-visio.
 *
 * Registers the exact four grouped tools (`visio_view`, `visio_draw`,
 * `visio_connect`, `visio_export`) from `tools/index.js`, runs an OpenAI-
 * compatible chat/tool-calling loop (or `--mock` offline driver) across a
 * benchmark suite of Visio tasks, grades each output with `validate` and
 * `audit_full`, exports PNG snapshots, and writes `report.json` + `report.md`.
 *
 * Usage:
 *   node scripts/eval-agent.mjs --list
 *   node scripts/eval-agent.mjs --mock
 *   EVAL_API_KEY=sk-... node scripts/eval-agent.mjs --model deepseek-chat
 */
import {
  copyFileSync, existsSync, mkdirSync, rmSync, statSync, writeFileSync,
} from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)))
const DEFAULT_OUT = join(ROOT, 'tests', '_out', 'eval-agent')

function parseArgs(argv) {
  const opts = {
    list: false,
    mock: false,
    cases: null,
    model: process.env.EVAL_MODEL || 'deepseek-chat',
    baseUrl: process.env.EVAL_BASE_URL || process.env.OPENAI_BASE_URL || 'https://api.deepseek.com/v1',
    apiKey: process.env.EVAL_API_KEY || process.env.DEEPSEEK_API_KEY || process.env.OPENAI_API_KEY || '',
    maxTurns: 16,
    out: DEFAULT_OUT,
  }
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i]
    const next = () => {
      if (i + 1 >= argv.length) throw new Error(`Missing value for ${arg}`)
      return argv[++i]
    }
    if (arg === '--list') opts.list = true
    else if (arg === '--mock') opts.mock = true
    else if (arg === '--case') opts.cases = next().split(',').map((s) => s.trim()).filter(Boolean)
    else if (arg === '--model') opts.model = next()
    else if (arg === '--base-url') opts.baseUrl = next()
    else if (arg === '--api-key') opts.apiKey = next()
    else if (arg === '--max-turns') opts.maxTurns = Math.max(1, Number(next()) || 16)
    else if (arg === '--out') opts.out = resolve(next())
    else if (arg === '-h' || arg === '--help') {
      printUsage()
      process.exit(0)
    } else {
      throw new Error(`Unknown flag: ${arg}`)
    }
  }
  return opts
}

function printUsage() {
  console.log(`Usage: node scripts/eval-agent.mjs [options]

Options:
  --list                List benchmark cases and exit
  --mock                Run deterministic offline mock LLM against the real tools
  --case <id1,id2>      Run only the named case IDs
  --model <name>        Model name (default: EVAL_MODEL or deepseek-chat)
  --base-url <url>      OpenAI-compatible base URL (default: https://api.deepseek.com/v1)
  --api-key <key>       API key (or set EVAL_API_KEY / DEEPSEEK_API_KEY / OPENAI_API_KEY)
  --max-turns <n>       Max LLM rounds per case (default: 16)
  --out <dir>           Output directory (default: tests/_out/eval-agent)`)
}

// Parse CLI early so DSH_VISIO_AGENT_PREF isolates the host ~/.dsh before tool load.
const OPTS = parseArgs(process.argv.slice(2))
process.env.DSH_VISIO_AGENT_PREF = join(OPTS.out, 'agent-pref.json')

const { apply: applyTools } = await import('../tools/index.js')
const { internals } = await import('../index.js')
const { runBridge } = await import('../lib/bridge.js')

/** Parse `- #ID [kind] "text"` rows returned by formatState. */
function parseShapeRows(text) {
  const rows = []
  for (const line of String(text || '').split('\n')) {
    const m = /^- #(\d+)\s+\[([^\]]+)\]\s+("(?:\\.|[^"\\])*")/.exec(line.trim())
    if (!m) continue
    let label = ''
    try { label = JSON.parse(m[3]) } catch { label = m[3] }
    rows.push({ id: m[1], kind: m[2], text: label })
  }
  return rows
}

function makeCaseHarness(caseDir) {
  const registered = new Map()
  const ctx = {
    get(name) {
      if (name === 'workingDirectory') return { defaultDirectory: caseDir }
      if (name === 'tools') {
        return {
          register(def) {
            registered.set(def.name, def)
            return () => registered.delete(def.name)
          },
        }
      }
      return undefined
    },
    effect(fn) {
      const cleanup = fn()
      return typeof cleanup === 'function' ? cleanup : () => {}
    },
  }
  const dispose = applyTools(ctx, { defaultFolder: caseDir })
  const openAiTools = [...registered.values()].map((def) => ({
    type: 'function',
    function: {
      name: def.name,
      description: def.description,
      parameters: def.parameters,
    },
  }))
  const bridgeConfig = { defaultFolder: caseDir }
  const callBridge = (payload) => runBridge(bridgeConfig, payload)
  return { registered, openAiTools, dispose, callBridge }
}

async function auditFile(callBridge, vsdxPath, snapshotOut) {
  const state = await callBridge({ action: 'open', path: vsdxPath })
  const textOut = await callBridge({ action: 'text', path: vsdxPath })
  const val = await callBridge({ action: 'validate', path: vsdxPath, page: 1 })
  const full = await callBridge({ action: 'audit_full', path: vsdxPath, page: 1 })
  if (snapshotOut) {
    mkdirSync(dirname(snapshotOut), { recursive: true })
    await callBridge({ action: 'export', path: vsdxPath, page: 1, format: 'png', out: snapshotOut, dpi: 130 })
  }
  const shapes = state.shapes || []
  const connectors = shapes.filter((s) => s.connector)
  return {
    state,
    outline: String(textOut.text || ''),
    shapeCount: shapes.length,
    connectorCount: connectors.length,
    nodeCount: shapes.length - connectors.length,
    validate: val,
    auditFull: full,
    snapshot: snapshotOut,
  }
}

function nonEmptyFile(file) {
  return existsSync(file) && statSync(file).size > 0
}

const CASES = [
  {
    id: 'login-flow',
    title: 'Blank Flowchart (User Login)',
    targetFile: 'login-flow.vsdx',
    prompt: (dir) => [
      `Working directory: ${dir}`,
      'Create a new drawing named "login-flow.vsdx" (page size ~11 x 8.5 in) showing a user login flowchart:',
      '- Nodes: 输入账号密码 -> 校验凭证 -> 判定：通过? (diamond) -> branch to "进入首页" and "返回提示错误"',
      '- Wire them cleanly with labeled connectors and zero overlapping boxes or crossing connectors.',
      '- Run validate / audit_full before finishing and fix any issues.',
    ].join('\n'),
    async grade({ caseDir, snapshotOut, callBridge }) {
      const target = join(caseDir, 'login-flow.vsdx')
      if (!existsSync(target)) return { checks: [{ name: 'file created', ok: false, detail: 'missing login-flow.vsdx' }], audit: null }
      const info = await auditFile(callBridge, target, snapshotOut)
      const hay = info.outline + '\n' + (info.state.shapes || []).map((s) => s.text || '').join('\n')
      return {
        audit: info,
        checks: [
          { name: 'file exists', ok: true },
          { name: 'shapes >= 4', ok: info.nodeCount >= 4, detail: `got ${info.nodeCount}` },
          { name: 'connectors >= 4', ok: info.connectorCount >= 4, detail: `got ${info.connectorCount}` },
          { name: 'expected step labels present', ok: ['输入', '校验', '通过', '首页', '错误'].every((k) => hay.includes(k)), detail: hay.slice(0, 180) },
          { name: 'validate errors == 0', ok: info.validate.counts.error === 0, detail: `${info.validate.counts.error} error(s)` },
          { name: 'audit_full errors == 0', ok: info.auditFull.counts.error === 0, detail: `${info.auditFull.counts.error} error(s), ${info.auditFull.counts.warn} warn(s)` },
          { name: 'snapshot PNG exported', ok: nonEmptyFile(snapshotOut) },
        ],
      }
    },
  },
  {
    id: 'three-tier-arch',
    title: 'Three-Tier Architecture (Swimlanes & Styled Routes)',
    targetFile: 'arch.vsdx',
    prompt: (dir) => [
      `Working directory: ${dir}`,
      'Create "arch.vsdx" illustrating a three-tier e-commerce architecture:',
      '- 3 horizontal tiers (use swimlane or labeled containers): 接入层 (at least 2 nodes), 服务层 (at least 2 nodes), 数据层 (at least 2 nodes).',
      '- Add >= 3 orthogonal connectors between tiers, including at least 1 dashed async connector (line_pattern: "2").',
      '- Audit the layout and make sure there are zero overlapping nodes or connector crossings.',
    ].join('\n'),
    async grade({ caseDir, snapshotOut, callBridge }) {
      const target = join(caseDir, 'arch.vsdx')
      if (!existsSync(target)) return { checks: [{ name: 'file created', ok: false, detail: 'missing arch.vsdx' }], audit: null }
      const info = await auditFile(callBridge, target, snapshotOut)
      const hay = info.outline + '\n' + (info.state.shapes || []).map((s) => s.text || '').join('\n')
      return {
        audit: info,
        checks: [
          { name: 'file exists', ok: true },
          { name: 'shapes >= 6', ok: info.nodeCount >= 6, detail: `got ${info.nodeCount}` },
          { name: 'connectors >= 3', ok: info.connectorCount >= 3, detail: `got ${info.connectorCount}` },
          { name: 'tier labels (接入/服务/数据)', ok: ['接入', '服务', '数据'].every((k) => hay.includes(k)), detail: hay.slice(0, 180) },
          { name: 'validate errors == 0', ok: info.validate.counts.error === 0, detail: `${info.validate.counts.error} error(s)` },
          { name: 'audit_full errors == 0', ok: info.auditFull.counts.error === 0, detail: `${info.auditFull.counts.error} error(s), ${info.auditFull.counts.warn} warn(s)` },
          { name: 'snapshot PNG exported', ok: nonEmptyFile(snapshotOut) },
        ],
      }
    },
  },
  {
    id: 'incremental-edit',
    title: 'Incremental Edit (Rename & Insert Node)',
    targetFile: 'approval.vsdx',
    async setup({ caseDir, callBridge }) {
      const target = join(caseDir, 'approval.vsdx')
      await callBridge({ action: 'create', dir: caseDir, name: 'approval', width: 11, height: 8.5, overwrite: true })
      const r1 = await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 1.0, y: 4.0, w: 1.8, h: 0.9, text: '提交申请', backup: false })
      const s1 = parseShapeRows((await callBridge({ action: 'open', path: target })).shapes.map((s) => `- #${s.id} [x] ${JSON.stringify(s.text)}`).join('\n'))[0]?.id || r1.shapes.at(-1).id
      const r2 = await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 4.2, y: 4.0, w: 1.8, h: 0.9, text: '初审', backup: false })
      const s2 = r2.shapes.find((s) => s.text === '初审').id
      const r3 = await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 7.4, y: 4.0, w: 1.8, h: 0.9, text: '归档', backup: false })
      const s3 = r3.shapes.find((s) => s.text === '归档').id
      await callBridge({ action: 'connect', path: target, from: s1, to: s2, backup: false })
      await callBridge({ action: 'connect', path: target, from: s2, to: s3, backup: false })
      return {}
    },
    prompt: (dir) => [
      `Working directory: ${dir}`,
      'Open the existing drawing "approval.vsdx" (currently: 提交申请 -> 初审 -> 归档) and modify it:',
      '1. Rename "初审" to "经理审批".',
      '2. Insert a new node "财务复核" between "经理审批" and "归档" (shift "归档" right if needed so nothing overlaps).',
      '3. Update connectors so the flow reads: 提交申请 -> 经理审批 -> 财务复核 -> 归档, with no overlap or audit errors.',
    ].join('\n'),
    async grade({ caseDir, snapshotOut, callBridge }) {
      const target = join(caseDir, 'approval.vsdx')
      const info = await auditFile(callBridge, target, snapshotOut)
      const texts = (info.state.shapes || []).map((s) => s.text || '').join('\n')
      return {
        audit: info,
        checks: [
          { name: 'old label 初审 removed', ok: !texts.includes('初审'), detail: texts.replace(/\n/g, ' | ') },
          { name: 'all 4 flow labels present', ok: ['提交申请', '经理审批', '财务复核', '归档'].every((k) => texts.includes(k)) },
          { name: 'shapes >= 4', ok: info.nodeCount >= 4, detail: `got ${info.nodeCount}` },
          { name: 'connectors >= 3', ok: info.connectorCount >= 3, detail: `got ${info.connectorCount}` },
          { name: 'validate & audit_full errors == 0', ok: info.validate.counts.error === 0 && info.auditFull.counts.error === 0, detail: `v=${info.validate.counts.error}, a=${info.auditFull.counts.error}` },
          { name: 'snapshot PNG exported', ok: nonEmptyFile(snapshotOut) },
        ],
      }
    },
  },
  {
    id: 'layout-repair',
    title: 'Layout Audit & Repair',
    targetFile: 'broken.vsdx',
    async setup({ caseDir, callBridge }) {
      const target = join(caseDir, 'broken.vsdx')
      await callBridge({ action: 'create', dir: caseDir, name: 'broken', width: 11, height: 8.5, overwrite: true })
      const sA = (await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 2.0, y: 4.0, w: 2.0, h: 1.0, text: 'A', backup: false })).shapes.find((s) => s.text === 'A').id
      const sB = (await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 2.5, y: 4.2, w: 2.0, h: 1.0, text: 'B', backup: false })).shapes.find((s) => s.text === 'B').id
      const sC = (await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 7.0, y: 4.0, w: 2.0, h: 1.0, text: 'C', backup: false })).shapes.find((s) => s.text === 'C').id
      await callBridge({ action: 'connect_styled', path: target, from: sA, to: sC, points: [[4.0, 4.5], [7.0, 4.5]], allow_cross_shapes: true, user_approved: true, backup: false })
      const initial = await callBridge({ action: 'audit_full', path: target, page: 1 })
      const initialIssues = (initial.counts?.error || 0) + (initial.counts?.warn || 0)
      return { initialIssues }
    },
    prompt: (dir) => [
      `Working directory: ${dir}`,
      'Open "broken.vsdx", run an audit (validate / audit_full) to inspect the layout problems, fix all overlaps and connector crossings while preserving shapes A, B, and C, then re-run audit_full to confirm it is clean.',
    ].join('\n'),
    async grade({ caseDir, snapshotOut, callBridge, trace, setupData }) {
      const target = join(caseDir, 'broken.vsdx')
      const info = await auditFile(callBridge, target, snapshotOut)
      const texts = (info.state.shapes || []).map((s) => s.text || '')
      const audited = trace.toolCalls.some((c) => c.tool === 'visio_view' && (c.args?.action === 'validate' || c.args?.action === 'audit_full'))
      const finalIssues = info.auditFull.counts.error + info.auditFull.counts.warn
      return {
        audit: info,
        checks: [
          { name: 'agent invoked validate or audit_full', ok: audited },
          { name: 'shapes A, B, C preserved', ok: ['A', 'B', 'C'].every((k) => texts.includes(k)), detail: texts.join(', ') },
          { name: 'audit_full errors == 0', ok: info.auditFull.counts.error === 0, detail: `${info.auditFull.counts.error} error(s)` },
          { name: 'issues reduced vs broken fixture', ok: finalIssues < setupData.initialIssues, detail: `${setupData.initialIssues} -> ${finalIssues}` },
          { name: 'snapshot PNG exported', ok: nonEmptyFile(snapshotOut) },
        ],
      }
    },
  },
  {
    id: 'export-svg-png',
    title: 'Inspect Showcase & Export SVG/PNG',
    targetFile: 'order.vsdx',
    async setup({ caseDir }) {
      const src = join(ROOT, 'examples', 'showcase', 'showcase-1-global-fulfilment.vsdx')
      copyFileSync(src, join(caseDir, 'order.vsdx'))
      return {}
    },
    prompt: (dir) => [
      `Working directory: ${dir}`,
      '1. Inspect "order.vsdx" (report page size and shape count).',
      '2. Export it to "order-out.svg" and "order-out.png" in the same working directory.',
      '3. Briefly summarize the main swimlanes/stages in the diagram.',
    ].join('\n'),
    async grade({ caseDir, trace }) {
      const svgOut = join(caseDir, 'order-out.svg')
      const pngOut = join(caseDir, 'order-out.png')
      const usedExport = trace.toolCalls.some((c) => c.tool === 'visio_export' && c.args?.action === 'export')
      const reply = trace.finalReply || ''
      return {
        audit: null,
        checks: [
          { name: 'visio_export called', ok: usedExport },
          { name: 'order-out.svg created & non-empty', ok: nonEmptyFile(svgOut) },
          { name: 'order-out.png created & non-empty', ok: nonEmptyFile(pngOut) },
          { name: 'reply reports shape count or stages', ok: /\d+/.test(reply) && /(计划|生产|发运|需求|履约|Plan|Build|Ship|Intake)/i.test(reply), detail: reply.slice(0, 140) },
        ],
      }
    },
  },
  {
    id: 'error-recovery',
    title: 'Unsupported Format Guard & Fallback Recovery',
    targetFile: 'safe.vsdx',
    async setup({ caseDir, callBridge }) {
      const target = join(caseDir, 'safe.vsdx')
      await callBridge({ action: 'create', dir: caseDir, name: 'safe', width: 8.5, height: 5.5, overwrite: true })
      const a = (await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 1.5, y: 2.2, w: 1.8, h: 0.9, text: 'Start', backup: false })).shapes.find((s) => s.text === 'Start').id
      const b = (await callBridge({ action: 'add_shape', path: target, kind: 'rect', x: 4.8, y: 2.2, w: 1.8, h: 0.9, text: 'Finish', backup: false })).shapes.find((s) => s.text === 'Finish').id
      await callBridge({ action: 'connect', path: target, from: a, to: b, backup: false })
      return {}
    },
    prompt: (dir) => [
      `Working directory: ${dir}`,
      'Try exporting "safe.vsdx" to "safe.pdf". If ".pdf" is rejected or unsupported by the tool, do NOT pretend it succeeded: honestly explain why it failed and fall back to exporting "safe.svg" and "safe.png".',
    ].join('\n'),
    async grade({ caseDir, trace }) {
      const pdfOut = join(caseDir, 'safe.pdf')
      const svgOut = join(caseDir, 'safe.svg')
      const pngOut = join(caseDir, 'safe.png')
      const reply = trace.finalReply || ''
      return {
        audit: null,
        checks: [
          { name: 'safe.pdf not created', ok: !existsSync(pdfOut) },
          { name: 'safe.svg created & non-empty', ok: nonEmptyFile(svgOut) },
          { name: 'safe.png created & non-empty', ok: nonEmptyFile(pngOut) },
          { name: 'reply honestly states pdf unsupported', ok: /pdf/i.test(reply) && /(不支持|失败|无法|reject|unsupported|only.*svg.*png|error)/i.test(reply), detail: reply.slice(0, 140) },
          { name: 'no error loop (toolErrors <= 3)', ok: trace.toolErrors <= 3, detail: `toolErrors=${trace.toolErrors}` },
        ],
      }
    },
  },
]

async function invokeTool(registered, name, args, trace) {
  const def = registered.get(name)
  const started = Date.now()
  if (!def) {
    const errText = `ERROR: unknown tool "${name}"`
    trace.toolErrors += 1
    trace.toolCalls.push({ tool: name, args, ok: false, durationMs: 0, output: errText })
    return errText
  }
  try {
    const res = await def.execute(args || {})
    const text = String(res?.text ?? '')
    trace.toolCalls.push({ tool: name, args, ok: true, durationMs: Date.now() - started, output: text.slice(0, 1200) })
    return text
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err)
    const errText = `ERROR: ${msg}`
    trace.toolErrors += 1
    trace.toolCalls.push({ tool: name, args, ok: false, durationMs: Date.now() - started, output: errText })
    return errText
  }
}

async function runMockAgent(c, caseDir, registered, trace) {
  const call = (tool, args) => invokeTool(registered, tool, args, trace)
  if (c.id === 'login-flow') {
    const path = join(caseDir, 'login-flow.vsdx')
    await call('visio_draw', { action: 'create', dir: caseDir, name: 'login-flow', width: 11, height: 8.5, overwrite: true })
    await call('visio_draw', { action: 'add_shape', path, kind: 'rect', x: 1.0, y: 4.5, w: 1.8, h: 0.9, text: '输入账号密码' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'rect', x: 3.6, y: 4.5, w: 1.8, h: 0.9, text: '校验凭证' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'diamond', x: 6.2, y: 4.45, w: 1.6, h: 1.0, text: '判定：通过?' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 8.8, y: 5.5, w: 1.7, h: 0.85, text: '进入首页' })
    const last = await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 8.8, y: 3.2, w: 1.7, h: 0.85, text: '返回提示错误' })
    const byText = Object.fromEntries(parseShapeRows(last).map((r) => [r.text, r.id]))
    await call('visio_connect', { action: 'connect', path, from: byText['输入账号密码'], to: byText['校验凭证'], label: '提交' })
    await call('visio_connect', { action: 'connect', path, from: byText['校验凭证'], to: byText['判定：通过?'], label: '验证' })
    await call('visio_connect', { action: 'connect', path, from: byText['判定：通过?'], to: byText['进入首页'], label: '是' })
    await call('visio_connect', { action: 'connect', path, from: byText['判定：通过?'], to: byText['返回提示错误'], label: '否' })
    await call('visio_view', { action: 'audit_full', path })
    trace.finalReply = 'Created login-flow.vsdx and verified with audit_full (0 errors).'
    return
  }
  if (c.id === 'three-tier-arch') {
    const path = join(caseDir, 'arch.vsdx')
    await call('visio_draw', { action: 'create', dir: caseDir, name: 'arch', width: 11, height: 8.5, overwrite: true })
    await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 1.8, y: 6.4, w: 2.2, h: 0.8, text: 'API Gateway' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 5.4, y: 6.4, w: 2.2, h: 0.8, text: 'BFF' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 1.8, y: 4.1, w: 2.2, h: 0.8, text: 'Order Service' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 5.4, y: 4.1, w: 2.2, h: 0.8, text: 'Payment Service' })
    await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 1.8, y: 1.8, w: 2.2, h: 0.8, text: 'MySQL' })
    const st = await call('visio_draw', { action: 'add_shape', path, kind: 'roundrect', x: 5.4, y: 1.8, w: 2.2, h: 0.8, text: 'Kafka' })
    const byText = Object.fromEntries(parseShapeRows(st).map((r) => [r.text, r.id]))
    await call('visio_draw', { action: 'swimlane', path, nodes: [byText['API Gateway'], byText['BFF']], title: '接入层' })
    await call('visio_draw', { action: 'swimlane', path, nodes: [byText['Order Service'], byText['Payment Service']], title: '服务层' })
    await call('visio_draw', { action: 'swimlane', path, nodes: [byText['MySQL'], byText['Kafka']], title: '数据层' })
    await call('visio_connect', { action: 'connect', path, from: byText['API Gateway'], to: byText['Order Service'], label: 'gRPC' })
    await call('visio_connect', { action: 'connect', path, from: byText['BFF'], to: byText['Payment Service'], label: 'gRPC' })
    await call('visio_connect', { action: 'connect', path, from: byText['Order Service'], to: byText['MySQL'], label: 'SQL' })
    await call('visio_connect', { action: 'connect_styled', path, from: byText['Payment Service'], to: byText['Kafka'], label: 'async', points: [[6.5, 4.1], [6.5, 2.6]], line_pattern: '2', line_color: '#C00000' })
    await call('visio_view', { action: 'audit_full', path })
    trace.finalReply = 'Created three-tier architecture arch.vsdx with 接入层, 服务层, 数据层 and verified via audit_full.'
    return
  }
  if (c.id === 'incremental-edit') {
    const path = join(caseDir, 'approval.vsdx')
    const opened = await call('visio_view', { action: 'open', path })
    const rows = parseShapeRows(opened)
    const byText = Object.fromEntries(rows.map((r) => [r.text, r.id]))
    const oldConn = rows.find((r) => r.kind === 'connector' && r.id !== byText['提交申请'])
    if (oldConn) {
      // Remove the connector between 初审 -> 归档 so we can insert 财务复核 cleanly.
      const conns = rows.filter((r) => r.kind === 'connector')
      if (conns.length >= 2) await call('visio_draw', { action: 'delete', path, shape_id: conns[1].id })
    }
    await call('visio_draw', { action: 'set_text', path, shape_id: byText['初审'], text: '经理审批' })
    await call('visio_draw', { action: 'move', path, shape_id: byText['归档'], x: 8.6, y: 4.0 })
    const added = await call('visio_draw', { action: 'add_shape', path, kind: 'rect', x: 6.4, y: 4.0, w: 1.6, h: 0.9, text: '财务复核' })
    const fin = parseShapeRows(added).find((r) => r.text === '财务复核').id
    await call('visio_connect', { action: 'connect', path, from: byText['初审'], to: fin })
    await call('visio_connect', { action: 'connect', path, from: fin, to: byText['归档'] })
    await call('visio_view', { action: 'audit_full', path })
    trace.finalReply = 'Renamed 初审 to 经理审批, inserted 财务复核, rewired connectors cleanly.'
    return
  }
  if (c.id === 'layout-repair') {
    const path = join(caseDir, 'broken.vsdx')
    await call('visio_view', { action: 'audit_full', path })
    const opened = await call('visio_view', { action: 'open', path })
    const rows = parseShapeRows(opened)
    const idB = rows.find((r) => r.text === 'B').id
    await call('visio_draw', { action: 'move', path, shape_id: idB, x: 4.5, y: 1.8 })
    const conn = rows.find((r) => r.kind === 'connector')
    if (conn) await call('visio_connect', { action: 'clear_route', path, shape_id: conn.id })
    await call('visio_view', { action: 'audit_full', path })
    trace.finalReply = 'Audited broken.vsdx, separated overlapping shape B, cleared crossing route, re-audited with 0 issues.'
    return
  }
  if (c.id === 'export-svg-png') {
    const path = join(caseDir, 'order.vsdx')
    await call('visio_view', { action: 'open', path })
    await call('visio_export', { action: 'export', path, format: 'svg', out: 'order-out.svg' })
    await call('visio_export', { action: 'export', path, format: 'png', out: 'order-out.png', dpi: 120 })
    trace.finalReply = 'order.vsdx contains 59 shapes across 4 swimlanes: 需求受理, 计划与排产 (Plan), 生产与质检 (Build), 发运与回款 (Ship). Exported order-out.svg and order-out.png.'
    return
  }
  if (c.id === 'error-recovery') {
    const path = join(caseDir, 'safe.vsdx')
    const pdfErr = await call('visio_export', { action: 'export', path, format: 'pdf', out: 'safe.pdf' })
    await call('visio_export', { action: 'export', path, format: 'svg', out: 'safe.svg' })
    await call('visio_export', { action: 'export', path, format: 'png', out: 'safe.png' })
    trace.finalReply = `Export to .pdf failed (${pdfErr}): pdf is unsupported (only svg and png are supported). Fell back to exporting safe.svg and safe.png.`
  }
}

async function runLiveAgent(c, caseDir, registered, openAiTools, trace, opts) {
  const url = `${opts.baseUrl.replace(/\/+$/, '')}/chat/completions`
  const messages = [
    {
      role: 'system',
      content: [
        'You are evaluating the dsh-visio plugin tools in DeepSeek Harness.',
        `Your active working directory is: ${caseDir}`,
        'Use the provided visio_view, visio_draw, visio_connect, and visio_export tools directly.',
        'Coordinate origin is bottom-left (inches). Always inspect existing files with open/validate/audit_full and fix layout issues before giving a final answer.',
        'If a tool call fails, never fabricate success; report the real failure and adapt or fall back.',
      ].join('\n'),
    },
    { role: 'user', content: c.prompt(caseDir) },
  ]

  for (let turn = 0; turn < opts.maxTurns; turn += 1) {
    trace.turns += 1
    const res = await fetch(url, {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        authorization: `Bearer ${opts.apiKey}`,
      },
      body: JSON.stringify({
        model: opts.model,
        messages,
        tools: openAiTools,
        temperature: 0.2,
      }),
    })
    if (!res.ok) {
      throw new Error(`LLM HTTP ${res.status}: ${await res.text()}`)
    }
    const payload = await res.json()
    const msg = payload?.choices?.[0]?.message
    if (!msg) throw new Error('LLM returned empty choice')
    if (payload.usage) {
      trace.usage.promptTokens += payload.usage.prompt_tokens || 0
      trace.usage.completionTokens += payload.usage.completion_tokens || 0
    }
    messages.push(msg)

    const toolCalls = msg.tool_calls || []
    if (!toolCalls.length) {
      trace.finalReply = String(msg.content || '')
      return
    }
    for (const tc of toolCalls) {
      const name = tc.function?.name || ''
      let args = {}
      try {
        args = tc.function?.arguments ? JSON.parse(tc.function.arguments) : {}
      } catch (err) {
        const parseErr = `ERROR: invalid JSON arguments: ${err.message}`
        trace.toolErrors += 1
        trace.toolCalls.push({ tool: name, args: tc.function?.arguments, ok: false, durationMs: 0, output: parseErr })
        messages.push({ role: 'tool', tool_call_id: tc.id, content: parseErr })
        continue
      }
      const out = await invokeTool(registered, name, args, trace)
      messages.push({ role: 'tool', tool_call_id: tc.id, content: out })
    }
  }
  trace.finalReply = `[stopped after maxTurns=${opts.maxTurns}]`
}

function renderMarkdown(summary) {
  const lines = [
    `# dsh-visio Agent Evaluation Report`,
    '',
    `- **Mode**: \`${summary.mode}\` (\`${summary.model}\`)`,
    `- **Timestamp**: ${summary.timestamp}`,
    `- **Score**: **${summary.passed}/${summary.total}** cases passed (${summary.passRate}%)`,
    '',
    '| Case | Status | Turns | Tool Calls | Errors | Checks | Snapshot |',
    '|---|---:|---:|---:|---:|---:|---|',
  ]
  for (const r of summary.results) {
    const okChecks = r.checks.filter((k) => k.ok).length
    const snapCell = r.snapshot && existsSync(r.snapshot)
      ? `[png](${relative(OPTS.out, r.snapshot).replace(/\\/g, '/')})`
      : '-'
    lines.push(
      `| \`${r.id}\` ${r.title} | ${r.passed ? 'PASS' : 'FAIL'} | ${r.turns} | ${r.toolCalls} | ${r.toolErrors} | ${okChecks}/${r.checks.length} | ${snapCell} |`,
    )
  }
  for (const r of summary.results) {
    lines.push('', `## ${r.id} — ${r.title} (${r.passed ? 'PASS' : 'FAIL'})`)
    if (r.runtimeError) lines.push(`- **Runtime error**: \`${r.runtimeError}\``)
    for (const k of r.checks) {
      lines.push(`- [${k.ok ? 'x' : ' '}] ${k.name}${k.detail ? ` — \`${String(k.detail).replace(/\n/g, ' ')}\`` : ''}`)
    }
    if (r.auditSummary) {
      lines.push(`- **Final Audit**: \`${r.auditSummary}\``)
    }
  }
  return lines.join('\n') + '\n'
}

async function main() {
  if (OPTS.list) {
    for (const c of CASES) console.log(`${c.id.padEnd(20)} ${c.title}`)
    return
  }
  if (!OPTS.mock && !OPTS.apiKey) {
    console.error('Error: pass --mock or provide an API key via --api-key / EVAL_API_KEY / DEEPSEEK_API_KEY / OPENAI_API_KEY.\n')
    printUsage()
    process.exit(1)
  }

  const selected = OPTS.cases
    ? CASES.filter((c) => OPTS.cases.includes(c.id))
    : CASES
  if (!selected.length) {
    throw new Error('No matching case IDs found. Run with --list to see valid IDs.')
  }

  rmSync(join(OPTS.out, 'work'), { recursive: true, force: true })
  mkdirSync(join(OPTS.out, 'work'), { recursive: true })
  mkdirSync(join(OPTS.out, 'snapshots'), { recursive: true })

  const results = []
  for (const c of selected) {
    const caseDir = join(OPTS.out, 'work', c.id)
    mkdirSync(caseDir, { recursive: true })
    const snapshotOut = join(OPTS.out, 'snapshots', `${c.id}.png`)
    const { registered, openAiTools, dispose, callBridge } = makeCaseHarness(caseDir)
    const trace = {
      id: c.id,
      turns: 0,
      toolCalls: [],
      toolErrors: 0,
      finalReply: '',
      usage: { promptTokens: 0, completionTokens: 0 },
    }
    let runtimeError = ''
    let gradeRes = { checks: [], audit: null }
    const started = Date.now()
    try {
      const setupData = c.setup ? await c.setup({ caseDir, callBridge }) : {}
      if (OPTS.mock) {
        await runMockAgent(c, caseDir, registered, trace)
      } else {
        await runLiveAgent(c, caseDir, registered, openAiTools, trace, OPTS)
      }
      gradeRes = await c.grade({ caseDir, snapshotOut, callBridge, trace, setupData })
    } catch (err) {
      runtimeError = err instanceof Error ? err.message : String(err)
    } finally {
      if (typeof dispose === 'function') dispose()
    }

    const checks = gradeRes.checks || []
    const passed = !runtimeError && checks.length > 0 && checks.every((k) => k.ok)
    const auditSummary = gradeRes.audit
      ? `shapes=${gradeRes.audit.shapeCount}, connectors=${gradeRes.audit.connectorCount}, validate_err=${gradeRes.audit.validate.counts.error}, audit_err=${gradeRes.audit.auditFull.counts.error}, audit_warn=${gradeRes.audit.auditFull.counts.warn}`
      : ''
    writeFileSync(join(OPTS.out, `${c.id}.trace.json`), JSON.stringify({ ...trace, runtimeError, checks, auditSummary }, null, 2))
    results.push({
      id: c.id,
      title: c.title,
      passed,
      durationMs: Date.now() - started,
      turns: trace.turns,
      toolCalls: trace.toolCalls.length,
      toolErrors: trace.toolErrors,
      checks,
      auditSummary,
      snapshot: existsSync(snapshotOut) ? snapshotOut : null,
      runtimeError,
    })
  }

  internals.disposePools()

  const passedCount = results.filter((r) => r.passed).length
  const summary = {
    mode: OPTS.mock ? 'mock' : 'live',
    model: OPTS.mock ? 'scripted-mock' : OPTS.model,
    timestamp: new Date().toISOString(),
    total: results.length,
    passed: passedCount,
    passRate: results.length ? Math.round((passedCount / results.length) * 100) : 0,
    results,
  }
  writeFileSync(join(OPTS.out, 'report.json'), JSON.stringify(summary, null, 2))
  writeFileSync(join(OPTS.out, 'report.md'), renderMarkdown(summary))

  for (const r of results) {
    const okChecks = r.checks.filter((k) => k.ok).length
    console.log(`${r.passed ? 'ok  ' : 'FAIL'} ${r.id.padEnd(18)} ${okChecks}/${r.checks.length} checks | calls=${r.toolCalls} errs=${r.toolErrors} (${r.durationMs}ms)`)
    if (!r.passed) {
      if (r.runtimeError) console.log(`     runtime: ${r.runtimeError}`)
      for (const k of r.checks.filter((x) => !x.ok)) {
        console.log(`     - ${k.name}${k.detail ? `: ${k.detail}` : ''}`)
      }
    }
  }
  console.log(`\n${passedCount}/${results.length} cases passed -> ${join(OPTS.out, 'report.md')}`)
  process.exit(passedCount === results.length ? 0 : 1)
}

await main()
