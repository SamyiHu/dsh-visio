/**
 * The `visio` tool's advertised contract.
 *
 * Advertised keys are the single source of truth: anything a handler reads must
 * be declared in TOOL_PARAMS (the schema is additionalProperties:false, so an
 * undeclared name never reaches a handler), and the action enum is generated
 * from the handlers that actually exist.
 */

export const TOOL_PARAMS = {
  path: { type: 'string', description: 'Absolute path to the .vsdx/.vsdm file.' },
  page: { type: 'integer', description: '1-based page number; defaults to 1.' },
  shape_id: { type: 'string', description: 'Shape ID as reported by open/get_shape.' },
  text: { type: 'string', description: 'New shape text for set_text, or the label of a new shape/connector.' },
  cell: { type: 'string', description: 'ShapeSheet cell name for set_cell, e.g. FillForegnd, LineColor, LineWeight, PinX, Width.' },
  name: { type: 'string', description: 'Shape-data property name for set_prop / shape_save; also the file name (without .vsdx) for create.' },
  value: { type: 'string', description: 'Cell or property value for set_cell/set_prop (colors as #RRGGBB).' },
  formula: { type: 'object', description: 'set_cell: ShapeSheet formulas to write instead of literals, e.g. {"FillForegnd": "=THEMEVAL(\"Accent1\")"}. Use this to keep theme inheritance.' },
  force: { type: 'boolean', description: 'set_cell: replace a cell that already carries a formula (erases it). Only use when the user asked for a fixed value.' },
  kind: {
    type: 'string',
    enum: ['rect', 'roundrect', 'terminator', 'ellipse', 'diamond', 'triangle', 'parallelogram',
      'trapezoid', 'hexagon', 'chevron', 'arrow_right', 'arrow_left', 'arrow_up', 'arrow_down',
      'text', 'line'],
    description: 'Shape kind for add_shape (see action=kinds for the full list).',
  },
  stencil: { type: 'string', description: 'Path to a .vssx/.vstx stencil for stencil_add.' },
  master: { type: 'string', description: 'Master name or 0-based index inside the stencil.' },
  direction: { type: 'string', enum: ['right', 'left', 'up', 'down', 'top', 'bottom'],
    description: 'probe / duplicate / add_anchor: which side of the shape to look at or copy onto.' },
  gap: { type: 'number', description: 'duplicate / add_anchor: inches between the source and the copy (default 0.4).' },
  connect: { type: 'boolean', description: 'duplicate: glue a connector to the copy (default true).' },
  style: { type: 'string', enum: ['auto', 'up', 'down', 'left', 'right'],
    description: 'route_style: which way a connector should detour (auto = back to automatic routing).' },
  file: { type: 'string', description: 'Path to a .vssx/.vstx stencil for stencil_info / stencil_sheet / stencils.' },
  all: { type: 'boolean', description: 'snapshot: render every page (default: current page only).' },
  dpi: { type: 'number', description: 'snapshot / export png: pixels per inch (default 110, max 400).' },
  x: { type: 'number', description: 'Left edge in inches (origin bottom-left) for add_shape / move_endpoint / bend.' },
  y: { type: 'number', description: 'Bottom edge in inches for add_shape / move_endpoint / bend.' },
  w: { type: 'number', description: 'Width in inches for add_shape.' },
  h: { type: 'number', description: 'Height in inches for add_shape.' },
  from: { type: 'string', description: 'Source shape id for connect.' },
  to: { type: 'string', description: 'Target shape id for connect.' },
  from_port: { type: 'array', items: { type: 'number' }, description: 'connect / connect_styled: [x,y] in sheet inches that pins the START to an exact point instead of letting the router choose a side.' },
  to_port: { type: 'array', items: { type: 'number' }, description: 'connect / connect_styled: [x,y] in sheet inches that pins the END to an exact point - use it so an arrow lands dead-centre on a border instead of diving inside the shape.' },
  label: { type: 'string', description: 'Optional text on the new connector.' },
  side: { type: 'string', enum: ['top', 'bottom', 'left', 'right'], description: 'add_anchor: which side of the shape to hang the invisible anchor on (default top).' },
  nodes: { type: 'array', items: { type: 'string' }, description: 'swimlane: shape ids that belong to the row. The band is sized from their bounding box, so it can never clip them.' },
  owner: { type: 'string', description: 'swimlane: owner line next to the title.' },
  pad_x: { type: 'number', description: 'swimlane: horizontal padding around the nodes (default 0.45in).' },
  pad_bottom: { type: 'number', description: 'swimlane: space under the nodes (default 0.30in).' },
  head: { type: 'number', description: 'swimlane: header height above the nodes (default 0.42in).' },
  orthogonal: { type: 'boolean', description: 'connect_styled: reject diagonal segments instead of drawing them (default true). Pass false only for a deliberate diagonal.' },
  within: { type: 'array', items: { type: 'number' }, description: 'connect_styled: [x, y, w, h] in inches. Every waypoint must stay inside this box (e.g. a lane) or the call is rejected.' },
  label_pos: { description: 'connect_styled: where the label goes - auto | above | below | left | right | [x, y] in inches.' },
  allow_cross_shapes: { type: 'boolean', description: 'connect_styled: allow a segment to pass through an unrelated shape. Requires user_approved=true - ask the user first.' },
  allow_off_midpoint: { type: 'boolean', description: 'connect_styled: allow an end to sit on a shape border away from the four side midpoints. Requires user_approved=true - ask the user first and quote their approval.' },
  user_approved: { type: 'boolean', description: 'Set only after the user explicitly agreed to bypass the midpoint rule in this conversation.' },
  strict: { type: 'boolean', description: 'audit_full: fail (tool error) when any error or warning remains.' },
  dir: { type: 'string', description: 'Folder to list, or to create the new drawing in.' },
  title: { type: 'string', description: 'Document title for create; also drawn as the heading.' },
  width: { type: 'number', description: 'Page width in inches for create (default 11).' },
  height: { type: 'number', description: 'Page height in inches for create (default 8.5).' },
  overwrite: { type: 'boolean', description: 'create: overwrite an existing file of the same name (default false).' },
  format: { type: 'string', enum: ['svg', 'png'], description: 'Export format for export; default svg.' },
  out: { type: 'string', description: 'Output path for export / stencil_sheet (a folder for snapshot); defaults next to the drawing.' },
  geometry: { type: 'array', description: 'add_shape escape hatch: [[x,y],...] vertices in 0..1 fractions of w/h (or absolute inches >1.5). Overrides kind; use it to compose ANY silhouette when the 16 kinds and shape library are not enough.' },
  fill: { type: 'string', description: 'add_shape / swimlane: #RRGGBB fill colour.' },
  line: { type: 'string', description: 'add_shape / swimlane: #RRGGBB border colour (line_color is the connector equivalent).' },
  font_color: { type: 'string', description: 'add_shape: #RRGGBB text colour. White on a dark fill gives the professional two-line look.' },
  font_size: { type: 'number', description: 'add_shape: font size in points (default 11).' },
  bold: { type: 'boolean', description: 'add_shape: bold first text line (default true).' },
  line_pattern: { type: 'integer', description: 'add_shape: 1 solid, 2 dashed, 0 none.' },
  line_width: { type: 'number', description: 'add_shape / connect_styled: line width in inches. Use ~0.02 on a generated diagram so short arrows stay visible.' },
  line_color: { type: 'string', description: 'connect_styled: #RRGGBB line colour.' },
  points: { type: 'array', description: 'connect_styled / set_route: orthogonal waypoints [[x,y],...] in sheet inches for a deliberate cross-lane route.' },
  text_bg: { type: 'boolean', description: 'add_shape: true = white text background, false = transparent.' },
  angle: { type: 'number', description: 'add_shape/move: rotation in degrees, counter-clockwise.' },
  shape_ids: { type: 'array', description: 'align: list of shape ids to snap together.' },
  mode: { type: 'string', enum: ['edges', 'centres', 'ports'], description: 'align: which reference lines to snap to.' },
  end: { type: 'string', enum: ['start', 'end'], description: 'move_endpoint / set_end_direction: which end of the connector to adjust.' },
  shape: { type: 'object', description: 'shape_save: the shape spec to cache (must contain kind or geometry).' },
  which: { type: 'string', description: 'guide: ask for one topic instead of the whole playbook (e.g. "swimlane", "connectors", "colour").' },
  review: { type: 'boolean', description: 'snapshot: attach a structured overlap/out-of-page/text-overflow/connectivity report. Use review=true as the CHECK STAGE of every drawing task.' },
  tol: { type: 'number', description: 'probe: tolerance in inches for "in the way" (default 0.35).' },
  reach: { type: 'number', description: 'probe: how far to search in inches (default 3.0).' },
}

export const ACTION_HELP =
  'Open, edit, audit, render and export Microsoft Visio .vsdx/.vsdm drawings without Visio installed. '
  + 'Coordinates are inches with the origin at the bottom-left of the page; shape bbox = {x,y,w,h}. '
  + 'open returns pages, page size, shape ids with text and bbox, and a text outline. '
  + 'Edits save in place and keep a bounded .bak-<timestamp> history. '
  + 'The DSH Visio panel in the sidebar edits the same files visually. '
  + 'A failed call is reported as a tool error, never as a successful text result.'

/** Build the tool schema for exactly the actions this build implements. */
/**
 * Which parameters each action actually reads, taken from the handler source.
 *
 * The tool surface is split into several tools (view / draw / connect / export),
 * and every one of them would otherwise carry all 70+ parameters — four copies of
 * a table the model only needs a slice of.  Deriving the slice from the handlers
 * keeps it exact: the source is the same table the enum comes from, so a handler
 * that starts reading args.out cannot forget to declare it here.
 */
let paramsByActionCache = null

export function paramsByAction(buildHandlers) {
  if (paramsByActionCache) return paramsByActionCache
  const map = {}
  try {
    const source = String(buildHandlers)
    const parts = source.split(/\n\s{4}([a-z_0-9]+): withDeps\(/)
    for (let i = 1; i < parts.length; i += 2) {
      const name = parts[i]
      const body = parts[i + 1] || ''
      const used = new Set(['path', 'page'])
      for (const match of body.matchAll(/\bargs\.([a-zA-Z_0-9]+)/g)) used.add(match[1])
      map[name] = used
    }
  } catch {
    /* fall back to the full table below */
  }
  paramsByActionCache = map
  return map
}

export function toolParameters(actions, buildHandlers) {
  const map = buildHandlers ? paramsByAction(buildHandlers) : {}
  const used = new Set()
  for (const action of actions) {
    const set = map[action]
    if (!set) return toolParametersAll(actions)      // unknown shape: stay safe
    for (const name of set) used.add(name)
  }
  const properties = {
    action: {
      type: 'string',
      enum: actions,
      description: 'The operation to run. ' + actions.join(', ') + '.',
    },
  }
  for (const [name, spec] of Object.entries(TOOL_PARAMS)) {
    if (used.has(name)) properties[name] = spec
  }
  return {
    type: 'object',
    properties,
    required: ['action'],
    additionalProperties: false,
  }
}

/** The whole parameter table — used when a group cannot be analysed. */
export function toolParametersAll(actions) {
  return {
    type: 'object',
    properties: Object.assign({
      action: {
        type: 'string',
        enum: actions,
        description: 'The operation to run. ' + actions.join(', ') + '.',
      },
    }, TOOL_PARAMS),
    required: ['action'],
    additionalProperties: false,
  }
}
