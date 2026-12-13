/**
 * The Python bridge: one long-lived `visio_bridge.py --serve` child per
 * interpreter, plus the one-shot fallback.
 *
 * Requests are serialised per pool because the engine mutates a document in
 * memory and must not be re-entered. Each child is fingerprinted (mtime+size of
 * every engine module) so an edited engine is restarted instead of silently
 * serving the code it imported at spawn time.
 */
import { spawn, spawnSync } from 'node:child_process'
import { existsSync, readdirSync, statSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { BadRequest, isRecord, messageOf } from './util.js'

/** Refuse runaway engine output rather than buffering it into the Host. */
const STDOUT_LIMIT = 32 * 1024 * 1024
/** A single bridge request must answer inside this budget. */
const ENGINE_TIMEOUT_MS = 30000

/** `lib/` lives one level down from the package root. */
const ROOT = dirname(dirname(fileURLToPath(import.meta.url)))
const BRIDGE = join(ROOT, 'engine', 'visio_bridge.py')

// Every engine module, discovered instead of hand-listed: the hand-kept list had
// drifted (svg_raster.py, which decides the PNG output, was missing, while the
// unused vsdx_png.py was in it), so an edited renderer kept serving stale code.
function engineFiles() {
  try {
    return readdirSync(join(ROOT, 'engine'))
      .filter((name) => name.endsWith('.py') || name.endsWith('.json'))
      .sort()
  } catch {
    return []
  }
}


/**
 * mtime+size of every engine module. The bridge pool keeps one Python child
 * alive for speed, so an edited engine would otherwise keep serving the code it
 * imported at spawn time — the panel would silently render with stale logic.
 */
export function engineFingerprint() {
  try {
    return engineFiles().map((name) => {
      const info = statSync(join(ROOT, 'engine', name))
      return name + ':' + Math.round(info.mtimeMs) + ':' + info.size
    }).join('|') || 'empty'
  } catch (error) {
    return 'missing'
  }
}

const PROBE_CODE = [
  'import json, sys',
  'assert sys.version_info >= (3, 9)',
  'try:',
  '    import PIL',
  '    pil = True',
  'except Exception:',
  '    pil = False',
  'print(json.dumps({"exe": sys.executable, "ver": ".".join(map(str, sys.version_info[:3])), "pil": pil}))',
].join('\n')

let cachedPython = null

/** Directory where the optional portable Windows Python lives. */
export function embeddedPythonDir() {
  const override = process.env.DSH_VISIO_EMBED_DIR
  return override && override.trim() ? override.trim() : join(homedir(), '.dsh', 'visio-python')
}

export function embeddedPythonExe() {
  return join(embeddedPythonDir(), process.platform === 'win32' ? 'python.exe' : 'bin/python3')
}

export function resetPythonCache() {
  cachedPython = null
}

function scanVersionedPythonDirs(baseDir) {
  const hits = []
  try {
    const dirs = readdirSync(baseDir)
      .filter((name) => /^Python3\d+$/i.test(name))
      .sort()
      .reverse()
    for (const d of dirs) {
      const exe = join(baseDir, d, 'python.exe')
      if (existsSync(exe)) hits.push([exe])
    }
  } catch { /* folder does not exist */ }
  return hits
}

function candidatePythons() {
  const list = []
  const embed = embeddedPythonExe()
  if (existsSync(embed)) list.push([embed])

  if (process.platform === 'win32') {
    list.push(['python'], ['py', '-3'], ['python3'])
    const localApp = process.env.LOCALAPPDATA || ''
    const home = homedir()
    if (localApp) {
      list.push(...scanVersionedPythonDirs(join(localApp, 'Programs', 'Python')))
      try {
        for (const d of readdirSync(join(localApp, 'uv', 'python')).sort().reverse()) {
          const exe = join(localApp, 'uv', 'python', d, 'python.exe')
          if (existsSync(exe)) list.push([exe])
        }
      } catch { /* no uv python */ }
    }
    list.push(...scanVersionedPythonDirs('C:\\'))
    for (const extra of [
      join(home, 'miniconda3', 'python.exe'),
      join(home, 'anaconda3', 'python.exe'),
      join(home, 'AppData', 'Local', 'miniconda3', 'python.exe'),
    ]) {
      if (existsSync(extra)) list.push([extra])
    }
  } else {
    list.push(['python3'], ['python'])
    for (const extra of ['/opt/homebrew/bin/python3', '/usr/local/bin/python3', '/usr/bin/python3']) {
      if (existsSync(extra)) list.push([extra])
    }
  }
  return list
}

function probeCandidate(argv) {
  const [cmd, ...prefix] = argv
  try {
    const run = spawnSync(cmd, [...prefix, '-c', PROBE_CODE], {
      encoding: 'utf8',
      timeout: 3000,
      windowsHide: true,
    })
    if (run.status !== 0 || !run.stdout) return null
    const info = JSON.parse(run.stdout.trim().split(/\r?\n/).pop() || '{}')
    if (typeof info.exe !== 'string' || !info.exe) return null
    return { exe: info.exe, ver: info.ver || '', pillow: info.pil === true }
  } catch {
    return null
  }
}

/**
 * Auto-detect a real Python 3.9+ executable (skipping the Windows Store stub,
 * checking `py -3` and standard install folders, and preferring an interpreter
 * that also has Pillow installed). Explicit config/env overrides always win.
 */
export function detectPython(config, options = {}) {
  if (typeof config?.pythonPath === 'string' && config.pythonPath.trim()) {
    return config.pythonPath.trim()
  }
  if (typeof process.env.DSH_VISIO_PYTHON === 'string' && process.env.DSH_VISIO_PYTHON.trim()) {
    return process.env.DSH_VISIO_PYTHON.trim()
  }
  if (!options.force && cachedPython) return cachedPython

  let fallback = null
  const seen = new Set()
  for (const argv of candidatePythons()) {
    const key = argv.join('\0').toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    const hit = probeCandidate(argv)
    if (!hit) continue
    if (!fallback) fallback = hit.exe
    if (hit.pillow) {
      cachedPython = hit.exe
      return cachedPython
    }
  }
  cachedPython = fallback || (process.platform === 'win32' ? 'python' : 'python3')
  return cachedPython
}

/** Resolve the Python executable once per request so a config edit takes effect. */
export function pythonOf(config) {
  return detectPython(config)
}

/** Run one bridge request. Rejects with the bridge's own message on ok:false. */
/**
 * One long-lived bridge process per Python interpreter. The engine is a
 * line-oriented daemon (`visio_bridge.py --serve`), so repeated reads cost
 * milliseconds instead of a process start plus a full .vsdx parse. Requests
 * are serialised: the engine mutates a document in memory and must not be
 * re-entered.
 */
const pools = new Map()

class BridgePool {
  constructor(python) {
    this.python = python
    this.child = null
    this.buffer = ''
    this.stderr = ''
    this.queue = []
    this.current = null
  }

  request(payload) {
    return new Promise((resolve, reject) => {
      this.queue.push({ payload, resolve, reject, timer: null })
      this.pump()
    })
  }

  pump() {
    if (this.current || this.queue.length === 0) return
    const job = this.queue.shift()
    this.current = job
    let child
    try {
      child = this.ensure()
    } catch (error) {
      this.current = null
      this.settle(job, error)
      this.pump()
      return
    }
    job.timer = setTimeout(() => {
      // Clear the job *before* killing the child: otherwise the exit handler sees
      // a current job that has already been answered, and the queue stalls because
      // pump() refuses to start anything while `current` is set.
      if (this.current === job) this.current = null
      this.restart()
      this.settle(job, new Error(`Visio engine timed out after ${ENGINE_TIMEOUT_MS / 1000}s.`))
      this.pump()
    }, ENGINE_TIMEOUT_MS)
    try {
      child.stdin.write(JSON.stringify(job.payload) + '\n')
    } catch (error) {
      this.settle(job, new Error(`cannot write to the Visio engine: ${messageOf(error)}`))
    }
  }

  ensure() {
    const fingerprint = engineFingerprint()
    if (this.child && !this.child.killed && this.child.exitCode === null) {
      if (this.fingerprint === fingerprint) return this.child
      this.restart()
    }
    if (this.child && !this.child.killed && this.child.exitCode === null) return this.child
    const child = spawn(this.python, [BRIDGE, '--serve'], {
      cwd: ROOT,
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'pipe'],
    })
    this.fingerprint = fingerprint
    child.stdout.setEncoding('utf8')
    child.stderr.setEncoding('utf8')
    child.stdout.on('data', (chunk) => this.onData(chunk))
    child.stderr.on('data', (chunk) => {
      this.stderr = (this.stderr + chunk).slice(-4000)
    })
    child.on('error', (error) => {
      if (this.child !== child) return
      this.child = null
      this.fail(new Error(
        `cannot start ${this.python}: ${messageOf(error)}. Set pythonPath in the plugin config or DSH_VISIO_PYTHON.`,
      ))
    })
    child.on('exit', (code) => {
      // When restart() swapped in a fresh child, this is the *old* one exiting:
      // nulling this.child here used to orphan the new process and fail the
      // request it was already answering ("engine exited with code null").
      if (this.child !== child) return
      this.child = null
      if (this.current) {
        const detail = this.stderr.trim()
        this.fail(new Error(`Visio engine exited with code ${code}${detail ? `: ${detail}` : ''}`))
      }
    })
    this.child = child
    this.buffer = ''
    return child
  }

  onData(chunk) {
    this.buffer += chunk
    if (this.buffer.length > STDOUT_LIMIT) {
      this.restart()
      this.fail(new Error('Visio engine produced too much output.'))
      return
    }
    let index = this.buffer.indexOf('\n')
    while (index >= 0) {
      const line = this.buffer.slice(0, index).trim()
      this.buffer = this.buffer.slice(index + 1)
      if (line) this.deliver(line)
      index = this.buffer.indexOf('\n')
    }
  }

  deliver(line) {
    const job = this.current
    this.current = null
    if (!job) return
    let parsed
    try {
      parsed = JSON.parse(line)
    } catch {
      this.settle(job, new Error(`Visio engine returned invalid JSON: ${line.slice(0, 300)}`))
      this.pump()
      return
    }
    if (isRecord(parsed) && parsed.ok === false) {
      this.settle(job, new BadRequest(String(parsed.error ?? 'Visio engine failed')))
    } else {
      this.settle(job, null, parsed)
    }
    this.pump()
  }

  fail(error) {
    const job = this.current
    this.current = null
    if (job) this.settle(job, error)
    while (this.queue.length > 0) {
      const queued = this.queue.shift()
      this.settle(queued, new Error(messageOf(error)))
    }
  }

  settle(job, error, value) {
    if (job.timer) clearTimeout(job.timer)
    job.timer = null
    if (error) job.reject(error)
    else job.resolve(value)
  }

  restart() {
    const child = this.child
    this.child = null
    this.buffer = ''
    this.stderr = ''
    if (child) {
      try {
        child.kill()
      } catch {
        /* already gone */
      }
    }
  }

  dispose() {
    this.restart()
    this.fail(new Error('Visio engine disposed'))
  }
}

function poolFor(config) {
  const python = pythonOf(config)
  let pool = pools.get(python)
  if (!pool) {
    pool = new BridgePool(python)
    pools.set(python, pool)
  }
  return pool
}

export function disposePools() {
  for (const pool of pools.values()) pool.dispose()
  pools.clear()
}

export function runBridge(config, payload) {
  return poolFor(config).request(payload)
}

export function runBridgeOnce(config, payload) {
  const python = pythonOf(config)
  return new Promise((resolvePromise, rejectPromise) => {
    let settled = false
    let child
    const finish = (fn, value) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      fn(value)
    }
    const timer = setTimeout(() => {
      try {
        child?.kill()
      } catch {
        /* already gone */
      }
      finish(rejectPromise, new Error(`Visio engine timed out after ${ENGINE_TIMEOUT_MS / 1000}s.`))
    }, ENGINE_TIMEOUT_MS)

    try {
      child = spawn(python, [BRIDGE], {
        cwd: ROOT,
        windowsHide: true,
        stdio: ['pipe', 'pipe', 'pipe'],
      })
    } catch (error) {
      finish(rejectPromise, new Error(`cannot start ${python}: ${messageOf(error)}`))
      return
    }

    let stdout = ''
    let stderr = ''
    child.stdout.setEncoding('utf8')
    child.stderr.setEncoding('utf8')
    child.stdout.on('data', (chunk) => {
      stdout += chunk
      if (stdout.length > STDOUT_LIMIT) {
        try {
          child.kill()
        } catch {
          /* ignore */
        }
        finish(rejectPromise, new Error('Visio engine produced too much output.'))
      }
    })
    child.stderr.on('data', (chunk) => {
      stderr = (stderr + chunk).slice(-4000)
    })
    child.on('error', (error) => {
      finish(rejectPromise, new Error(
        `cannot start ${python}: ${messageOf(error)}. Set pythonPath in the plugin config or DSH_VISIO_PYTHON.`,
      ))
    })
    child.on('close', (code) => {
      if (settled) return
      const body = stdout.trim()
      if (!body) {
        finish(rejectPromise, new Error(
          `Visio engine exited with code ${code}${stderr ? `: ${stderr.trim()}` : ''}`,
        ))
        return
      }
      let parsed
      try {
        parsed = JSON.parse(body)
      } catch {
        finish(rejectPromise, new Error(`Visio engine returned invalid JSON: ${body.slice(0, 300)}`))
        return
      }
      if (isRecord(parsed) && parsed.ok === false) {
        finish(rejectPromise, new BadRequest(String(parsed.error ?? 'Visio engine failed')))
        return
      }
      finish(resolvePromise, parsed)
    })

    try {
      child.stdin.end(JSON.stringify(payload))
    } catch (error) {
      finish(rejectPromise, new Error(`cannot write to the Visio engine: ${messageOf(error)}`))
    }
  })
}
