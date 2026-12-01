/**
 * The thin HTTP layer the panel talks to: JSON replies, same-origin refusal and
 * one `route()` wrapper that turns BadRequest into 400 and anything else into 500.
 */
import { BadRequest, isRecord, messageOf } from './util.js'

/** A panel request is a small JSON document; anything larger is a mistake. */
const BODY_LIMIT = 1024 * 1024

export function json(response, status, payload) {
  response.writeHead(status, {
    'cache-control': 'no-store',
    'content-type': 'application/json; charset=utf-8',
  })
  response.end(JSON.stringify(payload))
}

/** Answer with the host's own rejection when it has one (browser login / untrusted origin). */
function refuseUnadmitted(ctx, request, response) {
  const connection = ctx.get('connection')
  const gate = connection?.requestRejection
  if (typeof gate !== 'function') return false
  let status
  try {
    status = gate.call(connection, request)
  } catch {
    status = 403
  }
  if (status === undefined) return false
  json(response, status, {
    error: status === 401
      ? 'The DSH session is not signed in; reopen the URL printed when dsh web started.'
      : 'This request came from an untrusted origin and was refused.',
  })
  return true
}

/** Reject a mutating request whose Origin does not match the Host it reached. */
export function sameOrigin(request) {
  const origin = request.headers.origin
  if (origin === undefined) return true
  try {
    return new URL(origin).host === request.headers.host
  } catch {
    return false
  }
}

export async function readBody(request) {
  const chunks = []
  let size = 0
  for await (const chunk of request) {
    const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk)
    size += buffer.length
    if (size > BODY_LIMIT) throw new BadRequest('Request body is too large.')
    chunks.push(buffer)
  }
  if (chunks.length === 0) return {}
  let parsed
  try {
    parsed = JSON.parse(Buffer.concat(chunks).toString('utf8'))
  } catch {
    throw new BadRequest('Request body must be JSON.')
  }
  if (!isRecord(parsed)) throw new BadRequest('Request body must be a JSON object.')
  return parsed
}

export function route(ctx, path, methods, handler) {
  return {
    kind: 'exact',
    path,
    handler: async (request, response) => {
      if (refuseUnadmitted(ctx, request, response)) return
      const method = request.method ?? 'GET'
      if (!methods.includes(method)) {
        response.writeHead(405, { allow: methods.join(', ') })
        response.end()
        return
      }
      try {
        await handler({ method, request, response })
      } catch (error) {
        const status = error instanceof BadRequest ? 400 : 500
        json(response, status, { ok: false, error: messageOf(error) })
      }
    },
  }
}
