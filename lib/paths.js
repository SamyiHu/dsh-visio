/**
 * Where the plugin is allowed to read and, more importantly, write.
 *
 * The /op route is same-origin only, but it used to accept any absolute path for
 * reads AND writes, so a script injected into the panel could drop an SVG on top
 * of any file on the machine, or make directories anywhere. Reads stay permissive
 * (the engine still refuses anything that is not .vsdx/.vsdm/.vssx/.vstx); writes
 * are confined to the folders the user actually reached through the panel.
 */
import { dirname, isAbsolute, resolve, sep } from 'node:path'

import { BadRequest, isRecord } from './util.js'

/** The DSH session workspace the agent itself is working in (may be empty). */
export function workspaceFolder(ctx) {
  try {
    const working = ctx.get('workingDirectory')
    if (typeof working?.defaultDirectory === 'string' && working.defaultDirectory) return working.defaultDirectory
  } catch {
    /* optional service */
  }
  return ''
}

/**
 * Where the panel starts: an explicit plugin override, else the agent's
 * workspace, else the Host process directory.
 */
export function defaultFolder(ctx, config) {
  if (typeof config?.defaultFolder === 'string' && config.defaultFolder.trim()) return config.defaultFolder.trim()
  return workspaceFolder(ctx) || process.cwd()
}

/* -------------------------------------------------------------- path guard */

/**
 * Folders the user has actually reached through the panel: the default folder,
 * plus anything they listed, opened or created in.  The /op route is same-origin
 * only, but it used to accept any absolute path for reads AND writes, so a
 * script injected into the panel could drop an SVG on top of any file on the
 * machine, or make directories anywhere.  Reads stay permissive (the engine
 * still refuses anything that is not .vsdx/.vsdm/.vssx/.vstx); writes are
 * confined to these folders and to the matching file extension.
 */
export class PathStops {
  constructor() {
    this.folders = new Set()
  }

  add(target) {
    if (typeof target !== 'string' || !target.trim()) return
    try {
      this.folders.add(resolve(target).toLowerCase())
    } catch {
      /* a path the OS refuses is a path we cannot protect */
    }
  }

  addFile(file) {
    if (typeof file === 'string' && file.trim()) this.add(dirname(resolve(file)))
  }

  covers(target) {
    if (typeof target !== 'string' || !target.trim()) return false
    let full
    try {
      full = resolve(target).toLowerCase()
    } catch {
      return false
    }
    for (const folder of this.folders) {
      if (full === folder) return true
      if (full.startsWith(folder.endsWith(sep) ? folder : folder + sep)) return true
    }
    return false
  }

  get size() {
    return this.folders.size
  }
}

/** Actions whose "out" is a file the engine writes. */
const OUT_IS_FILE = new Set(['export', 'stencil_sheet'])

/**
 * Normalise and police one /op payload before it reaches the engine.
 * Mutates the body (a relative "out" is anchored next to the drawing) and
 * throws BadRequest for anything that would write outside the user's folders.
 */
export function guardRequest(stops, body, ctx, config) {
  const action = body.action
  if (OUT_IS_FILE.has(action) && typeof body.out === 'string' && body.out.trim()
      && !isAbsolute(body.out)) {
    const anchor = typeof body.path === 'string' && body.path
      ? dirname(body.path)
      : defaultFolder(ctx, config)
    body.out = resolve(anchor, body.out)
  }

  if (action === 'export' && typeof body.out === 'string' && body.out.trim()) {
    const want = String(body.format || 'svg').toLowerCase() === 'png' ? '.png' : '.svg'
    if (!body.out.toLowerCase().endsWith(want)) {
      throw new BadRequest('export out must end with ' + want)
    }
  }
  if (action === 'stencil_sheet' && typeof body.out === 'string' && body.out.trim()
      && !body.out.toLowerCase().endsWith('.png')) {
    throw new BadRequest('stencil_sheet out must end with .png')
  }

  const writes = []
  if (action === 'create' && typeof body.dir === 'string' && body.dir.trim()) {
    writes.push(['dir', body.dir])
  }
  if (typeof body.out === 'string' && body.out.trim()) writes.push(['out', body.out])
  for (const pair of writes) {
    if (!stops.covers(pair[1])) {
      throw new BadRequest('refusing to write outside the folders opened in the panel ('
        + pair[0] + '): ' + pair[1])
    }
  }

  return body
}

/** Remember every folder a successful request proved the user can reach. */
export function rememberPaths(stops, result) {
  if (!isRecord(result)) return
  if (typeof result.path === 'string') stops.addFile(result.path)
  if (typeof result.folder === 'string') stops.add(result.folder)
  if (typeof result.dir === 'string') stops.add(result.dir)
  if (typeof result.out === 'string') stops.addFile(result.out)
  if (Array.isArray(result.files)) for (const file of result.files) stops.addFile(file)
}
