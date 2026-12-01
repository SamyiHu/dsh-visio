/**
 * One handler per advertised action, keyed by the action name the model passes.
 *
 * The schema enum is generated from these keys, so "advertised but not
 * implemented" and "implemented but not advertised" can no longer drift apart.
 * Every handler receives the raw tool args and returns `{ text }`.
 */
import { runBridge } from './bridge.js'
import { formatState } from './format.js'
import { defaultFolder } from './paths.js'

export function buildHandlers(ctx, config) {
  const withDeps = (fn) => async (args, overrides) => fn(args, Object.assign({
    call: (payload) => runBridge(config, payload),
    ctx,
    config,
  }, overrides || {}))

  const noticeState = (result) => [result?.notice ?? '', formatState(result)].join('\n\n').trim()

  return {
    open: withDeps(async (args, { call }) => {
      const state = await call({ action: 'open', path: args.path, page: args.page })
      const outline = await call({ action: 'text', path: args.path })
      return { text: formatState(state) + '\n\n' + outline.text }
    }),

    text: withDeps(async (args, { call }) => {
      const result = await call({ action: 'text', path: args.path })
      return { text: result.text }
    }),

    get_shape: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'get_shape', path: args.path, page: args.page, shape_id: args.shape_id,
      })
      return { text: JSON.stringify(result.detail, null, 2) }
    }),

    list: withDeps(async (args, { call }) => {
      const result = await call({ action: 'list', dir: args.dir ?? defaultFolder(ctx, config) })
      const files = result.files ?? []
      return {
        text: files.length
          ? files.map((file) => file.name + '\t' + file.size + ' bytes\t' + file.path).join('\n')
          : 'no .vsdx/.vsdm files in ' + result.dir,
      }
    }),

    create: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'create',
        dir: args.dir ?? defaultFolder(ctx, config),
        name: args.name || args.title || 'drawing',
        title: args.title,
        width: args.width,
        height: args.height,
        overwrite: args.overwrite,
      })
      return { text: formatState(result) + '\n\ncreated: ' + result.path }
    }),

    set_text: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'set_text', path: args.path, page: args.page,
        shape_id: args.shape_id, text: args.text,
      })
      return { text: noticeState(state) }
    }),

    set_cell: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'set_cells', path: args.path, page: args.page, shape_id: args.shape_id,
        cells: { [String(args.cell)]: String(args.value ?? '') },
        // A cell that carries a formula is refused unless the model forces it,
        // so a theme-derived colour does not silently lose its inheritance.
        force: args.force === true,
      })
      return { text: noticeState(state) }
    }),

    set_formula: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'set_cells', path: args.path, page: args.page, shape_id: args.shape_id,
        formula: { [String(args.cell)]: String(args.value ?? '') },
      })
      return { text: noticeState(state) }
    }),

    set_prop: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'set_prop', path: args.path, page: args.page, shape_id: args.shape_id,
        name: args.name, value: String(args.value ?? ''),
      })
      return { text: noticeState(state) }
    }),

    delete: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'delete', path: args.path, page: args.page, shape_id: args.shape_id,
      })
      return { text: noticeState(state) }
    }),

    add_shape: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'add_shape', path: args.path, page: args.page,
        kind: args.kind ?? 'rect',
        x: args.x ?? 1, y: args.y ?? 1, w: args.w ?? 1.6, h: args.h ?? 0.8,
        text: args.text ?? '',
        fill: args.fill, line: args.line,
        font_color: args.font_color, font_size: args.font_size, bold: args.bold,
        line_pattern: args.line_pattern, line_width: args.line_width,
        angle: args.angle, text_bg: args.text_bg,
      })
      return { text: noticeState(state) }
    }),

    add_freeform: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'add_shape', path: args.path, page: args.page,
        x: args.x, y: args.y, w: args.w, h: args.h, text: args.text,
        kind: args.kind || 'rect', geometry: args.geometry,
        fill: args.fill, line: args.line, font_color: args.font_color,
        font_size: args.font_size, bold: args.bold, line_pattern: args.line_pattern,
        line_width: args.line_width, angle: args.angle,
      })
      return { text: noticeState(state) }
    }),

    move: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'move', path: args.path, page: args.page, shape_id: args.shape_id,
        x: args.x, y: args.y, w: args.w, h: args.h, angle: args.angle,
      })
      return { text: noticeState(state) }
    }),

    move_endpoint: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'move_endpoint', path: args.path, page: args.page,
        shape_id: args.shape_id, end: args.end, x: args.x, y: args.y,
      })
      return { text: noticeState(state) }
    }),

    set_end_direction: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'set_end_direction', path: args.path, page: args.page,
        shape_id: args.shape_id, end: args.end, direction: args.direction,
      })
      return { text: noticeState(state) }
    }),

    align: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'align', path: args.path, page: args.page,
        shape_ids: args.shape_ids, mode: args.mode,
      })
      return {
        text: 'aligned ' + result.moved.length + ' shape(s) by ' + result.mode + ': '
          + JSON.stringify(result.moved),
      }
    }),

    connect: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'connect', path: args.path, page: args.page, from: args.from, to: args.to,
        label: args.label ?? args.text ?? '',
        from_port: args.from_port, to_port: args.to_port,
      })
      return { text: noticeState(state) }
    }),

    connect_styled: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'connect_styled', path: args.path, page: args.page,
        from: args.from, to: args.to, label: args.label ?? args.text ?? '',
        points: args.points, line_color: args.line_color, line_pattern: args.line_pattern,
        line_width: args.line_width, from_port: args.from_port, to_port: args.to_port,
        orthogonal: args.orthogonal, within: args.within, label_pos: args.label_pos,
        allow_off_midpoint: args.allow_off_midpoint, allow_cross_shapes: args.allow_cross_shapes,
        user_approved: args.user_approved,
      })
      return {
        text: 'connector #' + result.connector + ' (' + result.points + ' waypoints, '
          + result.line_color + (result.dashed ? ', dashed' : '') + ')',
      }
    }),

    probe: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'probe', path: args.path, page: args.page, shape_id: args.shape_id,
        direction: args.direction, gap: args.gap, tol: args.tol, reach: args.reach,
      })
      return { text: JSON.stringify(result, null, 2) }
    }),

    duplicate: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'duplicate', path: args.path, page: args.page, shape_id: args.shape_id,
        direction: args.direction, gap: args.gap, connect: args.connect,
      })
      return { text: noticeState(state) }
    }),

    route_style: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'route_style', path: args.path, page: args.page,
        shape_id: args.shape_id, style: args.style,
      })
      return { text: noticeState(state) }
    }),

    set_route: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'set_route', path: args.path, page: args.page,
        shape_id: args.shape_id, points: args.points,
      })
      return { text: noticeState(state) }
    }),

    bend: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'bend', path: args.path, page: args.page,
        shape_id: args.shape_id, x: args.x, y: args.y,
      })
      return { text: noticeState(state) }
    }),

    clear_route: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'clear_route', path: args.path, page: args.page, shape_id: args.shape_id,
      })
      return { text: noticeState(state) }
    }),

    add_anchor: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'add_anchor', path: args.path, page: args.page,
        shape_id: args.shape_id, side: args.side, gap: args.gap,
      })
      return {
        text: 'anchor #' + result.anchor + ' on #' + result.shape + ' (' + result.side + ') at '
          + result.x.toFixed(3) + ', ' + result.y.toFixed(3),
      }
    }),

    swimlane: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'swimlane', path: args.path, page: args.page, nodes: args.nodes,
        title: args.title, owner: args.owner, fill: args.fill, line: args.line,
        pad_x: args.pad_x, pad_bottom: args.pad_bottom, head: args.head,
      })
      return {
        text: 'lane #' + result.lane + ' ' + JSON.stringify(result.bounds) + ' around '
          + result.nodes.length + ' node(s), pushed behind them',
      }
    }),

    normalize: withDeps(async (args, { call }) => {
      const state = await call({ action: 'normalize', path: args.path, page: args.page })
      return { text: noticeState(state) }
    }),

    validate: withDeps(async (args, { call }) => {
      const result = await call({ action: 'validate', path: args.path, page: args.page })
      const lines = result.issues.map((item) =>
        [item.level.toUpperCase(), item.code, '#' + item.shape, item.message].join(' | '))
      const head = [
        'errors ' + result.counts.error + ', warnings ' + result.counts.warn
          + ', info ' + result.counts.info,
        'shapes ' + result.shapes + ', connectors ' + result.connectors,
      ]
      return { text: head.concat(lines).join('\n') }
    }),

    audit_full: withDeps(async (args, { call }) => {
      const result = await call({ action: 'audit_full', path: args.path, page: args.page })
      const rows = (result.issues || []).map((item) =>
        [item.level.toUpperCase(), item.code, '#' + item.shape, item.message].join(' | '))
      const head = ['errors ' + result.counts.error + ', warnings ' + result.counts.warn,
        'checks: ' + (result.checks || []).join(', ')]
      const body = head.concat(rows).join('\n')
      if (args.strict && (result.counts.error > 0 || result.counts.warn > 0)) {
        throw new Error('strict audit failed\n' + body)
      }
      return { text: body }
    }),

    kinds: withDeps(async (_args, { call }) => {
      const result = await call({ action: 'kinds' })
      return { text: (result.kinds || []).map((k) => String(k)).join('\n') }
    }),

    capabilities: withDeps(async (_args, { call }) => {
      const result = await call({ action: 'capabilities' })
      return {
        text: ['actions: ' + (result.actions || []).join(', '),
          'kinds: ' + (result.kinds || []).join(', ')].join('\n'),
      }
    }),

    guide: withDeps(async (args, { call }) => {
      const guide = await call({ action: 'guide', which: args.which })
      return { text: JSON.stringify(guide, null, 2) }
    }),

    shape_list: withDeps(async (_args, { call }) => {
      const result = await call({ action: 'shape_list' })
      const rows = (result.shapes || []).map((item) => item.name
        + (item.builtin ? ' [builtin]' : ' [user]') + (item.label ? ' - ' + item.label : ''))
      return {
        text: ['shape library: ' + result.count + ' shape(s)',
          'built-in: ' + result.builtin, 'user: ' + result.user, ''].concat(rows).join('\n'),
      }
    }),

    shape_save: withDeps(async (args, { call }) => {
      const result = await call({ action: 'shape_save', name: args.name, shape: args.shape })
      return {
        text: 'cached shape "' + result.name + '" (rendered=' + result.rendered + ') at ' + result.path,
      }
    }),

    stencils: withDeps(async (args, { call }) => {
      const result = await call({ action: 'stencils', file: args.file || args.path })
      return { text: (result.masters || []).map((m) => '#' + m.id + ' ' + m.name).join('\n') }
    }),

    stencil_info: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'stencil_info', file: args.file, master: args.master,
      })
      const rows = (result.masters || []).map((m) => [
        '#' + m.id, m.name, m.prompt || '-',
        (m.width || '?') + 'x' + (m.height || '?') + 'in',
        m.shapes + ' shape(s)', m.text || '',
      ].join(' | '))
      return { text: [result.file, result.count + ' master(s)'].concat(rows).join('\n') }
    }),

    stencil_sheet: withDeps(async (args, { call }) => {
      const result = await call({ action: 'stencil_sheet', file: args.file, out: args.out })
      return { text: 'contact sheet: ' + result.out + ' (' + result.masters + ' masters)' }
    }),

    stencil_add: withDeps(async (args, { call }) => {
      const state = await call({
        action: 'stencil_add', path: args.path, page: args.page,
        stencil: args.stencil, master: args.master, x: args.x ?? 1, y: args.y ?? 1,
      })
      return { text: noticeState(state) }
    }),

    snapshot: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'snapshot', path: args.path, page: args.page,
        all: args.all === true, dpi: args.dpi, out: args.out,
        review: args.review === true,
      })
      const lines = ['rendered ' + result.pages + ' page(s):'].concat(result.files)
      if (result.report) {
        lines.push('', 'review: errors ' + result.report.counts.error
          + ', warnings ' + result.report.counts.warn
          + (result.report.counts.info ? ', info ' + result.report.counts.info : ''))
        for (const item of result.report.issues) {
          lines.push([item.level.toUpperCase(), item.code, '#' + item.shape, item.message].join(' | '))
        }
      }
      return { text: lines.join('\n') }
    }),

    export: withDeps(async (args, { call }) => {
      const result = await call({
        action: 'export', path: args.path, page: args.page,
        format: args.format ?? 'svg', out: args.out, dpi: args.dpi,
      })
      return { text: 'exported: ' + result.out }
    }),

    undo: withDeps(async (args, { call }) => {
      const state = await call({ action: 'undo', path: args.path, page: args.page })
      return { text: noticeState(state) }
    }),

    redo: withDeps(async (args, { call }) => {
      const state = await call({ action: 'redo', path: args.path, page: args.page })
      return { text: noticeState(state) }
    }),
  }
}
