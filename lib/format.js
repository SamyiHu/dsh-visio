/**
 * Human/model readable rendering of one bridge `state` reply.
 *
 * The tool result is text the model reads: file, page, page list, then one line
 * per shape (id, kind, text, bbox, outgoing connections). Long pages are
 * truncated at 60 shapes with a pointer to get_shape / action=text.
 */

export function formatState(state) {
  const lines = []
  const pages = state.pages ?? []
  lines.push('file: ' + state.path)
  lines.push('page ' + state.page + '/' + state.pageCount + ' "' + state.pageName + '" - '
    + state.pageSize.w.toFixed(2) + ' x ' + state.pageSize.h.toFixed(2) + ' in')
  lines.push('pages: ' + pages.map((p) => p.index + ':' + p.name).join(', '))
  if (Array.isArray(state.masters) && state.masters.length) {
    lines.push('masters: ' + state.masters.map((m) => m.name).filter(Boolean).join(', '))
  }
  const shapes = state.shapes ?? []
  lines.push('shapes on this page: ' + shapes.length)
  for (const shape of shapes.slice(0, 60)) {
    const bb = shape.bbox ?? {}
    const kind = shape.connector ? 'connector' : (shape.master || shape.geometry?.[0] || 'shape')
    lines.push(
      '- #' + shape.id + ' [' + kind + '] ' + JSON.stringify(shape.text ?? '') + ' '
      + 'bbox ' + bb.x + ',' + bb.y + ' ' + bb.w + 'x' + bb.h
      + (shape.connects?.length ? ' -> ' + shape.connects.map((c) => c.to).join(',') : ''),
    )
  }
  if (shapes.length > 60) {
    lines.push('... ' + (shapes.length - 60) + ' more shapes not listed here '
      + '(their bbox/text exist: use action=get_shape, or action=text for the whole outline)')
  }
  if (Array.isArray(state.previewGaps) && state.previewGaps.length) {
    lines.push('', 'preview gaps (approximated, not silently missing): '
      + state.previewGaps.map((gap) => gap.kind + ' x' + gap.count).join(', '))
  }
  if (state.notice) lines.push('', 'notice: ' + state.notice)
  return lines.join('\n')
}
