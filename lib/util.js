/**
 * Small primitives shared by the Host half.
 *
 * BadRequest is the one error type the HTTP layer maps to 400 and the tool layer
 * reports verbatim; everything else becomes a 500 / tool failure with the message.
 */

/** A caller mistake (bad path, bad payload): answered with HTTP 400. */
export class BadRequest extends Error {}

export function messageOf(error) {
  return error instanceof Error ? error.message : String(error)
}

export function isRecord(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}
