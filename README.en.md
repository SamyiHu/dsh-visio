# dsh-visio

[![CI](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml/badge.svg)](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml)

A native **Visio (.vsdx) viewer and editor for the DeepSeek Harness (DSH) Web UI**, with a
live preview, shape editing and a `visio` agent tool.  The core engine is Python standard
library, with no Visio install and no Office dependency; PNG export, `snapshot` and stencil
previews additionally need [Pillow](https://pillow.readthedocs.io/) (`engine/svg_raster.py`).

English · [简体中文](README.md)

![status](https://img.shields.io/badge/status-beta-yellow)
![license](https://img.shields.io/badge/license-MIT-blue)
![engine](https://img.shields.io/badge/engine-python--stdlib--%2B--Pillow--for--PNG-green)


## Screenshots

| Panel | Shape selected (editable) |
|---|---|
| ![panel](docs/panel-showcase.png) | ![shape editor](docs/editor-shape.png) |

Select a connector to change its end directions and line style:

![connector editor](docs/editor-connector.png)

## Showcase

| Sample | What it shows | Languages |
|---|---|---|
| [Global order fulfilment](examples/showcase/showcase-1-global-fulfilment.vsdx) | 4 swimlanes / 15 nodes / 3 gates / 3 rework loops | zh · en · ja |
| [Platform architecture](examples/showcase/showcase-2-platform-architecture.vsdx) | Edge / service / data layers plus external systems | zh · en · ru |

![global fulfilment](examples/showcase/showcase-1-global-fulfilment.png)

![platform architecture](examples/showcase/showcase-2-platform-architecture.png)

## Features

- **Live preview** – the panel renders the `.vsdx` page to SVG and repaints after every edit.
- **Edit in place** – move / resize, text, fill, line, per-run text colour, shape data.
- **Shape library** – 16 built-in kinds (process, decision, terminator, …) plus
  `.vssx`/`.vstx` stencil import; built-ins are written as real ShapeSheet geometry rows
  (`RelMoveTo`/`RelLineTo` + `Rounding` cells), not lines painted on a preview layer, so the
  outline is identical when the file is opened in Visio.
- **Connectors** – add, label, delete; connectors keep their own line colour, weight and
  arrow heads, and their labels are read from the 1-D shape text.
- **Relationship audit** – `validate` finds empty links (connectors with no `Connect` rows),
  dangling ids, floating endpoints and zero-size shapes.
- **Multi-page, zoom, pan, grid, undo/redo**, external-change detection.
- **Agent tool** – the same operations are exposed to the model as a `visio` tool, including
  stencil discovery (`stencil_info`, `stencil_sheet`), whole-drawing snapshots (`snapshot`)
  and a self-describing `capabilities` action.

## Five-minute tour

> Illustrated walkthrough (Chinese): [docs/GETTING-STARTED.md](docs/GETTING-STARTED.md).

The first time you open the panel, the empty canvas carries a four-step card; the **?**
button in the header reopens it at any time ("Don't show again" only hides the card).

1. **Pick a folder** — the panel follows the agent's working directory by default, so those `.vsdx` files are already listed (use … to switch). It may only write inside folders you opened — that is the path guard's edge.
2. **Open or create** — open a file, or create a blank drawing. Saves write back in place and
   leave a `<name>.bak-<timestamp>` beside it.
3. **Edit on the canvas** — select a shape to change text, position and fill; drag the dots on
   a shape edge to draw a connector; Space + drag pans, the wheel zooms, Ctrl+Z / Ctrl+D /
   Delete behave as usual.
4. **Let the agent draw** — ask for "a login flow diagram"; the model calls the same `visio`
   tool. The **Agent** switch in the header takes that permission away at any time (panel
   editing is unaffected).

## Install

**From the plugin market (recommended):** open Settings → Plugins in DSH, search `dsh-visio`, install. Or:

```bash
dsh plugin --profile desktop add dsh-visio
```

npm package: <https://www.npmjs.com/package/dsh-visio> (`latest` = 1.24.1).

To see it under **Plugins → Discover**, add the community index source:

```
Settings → Plugins → Discover → Index sources
https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json
```

GitHub source still works as a fallback:

```bash
dsh plugin --profile desktop add github:SamyiHu/dsh-visio
```

**Local development:** add `"dsh-visio": "link:/absolute/path/to/dsh-visio"` to the profile
`package.json`, run `pnpm install`, then reload the app. The bundle patch
`cordis.patch.yml` inserts the plugin automatically.

Requires Python 3.9+ on `PATH` (or set `pythonPath` in the plugin config / `DSH_VISIO_PYTHON`). For PNG export / snapshots / stencil previews, install Pillow for that interpreter: `python -m pip install Pillow`.

## Usage

- Sidebar → **Visio 图纸** opens the panel; the floating orb (bottom right, expands into a
  capsule on hover) puts the same panel in a draggable window.
- **Multiple drawings open like VS Code tabs**: clicking a `.vsdx` in the file list adds a tab
  that can be switched and closed (`×`), remembered across restarts. The sidebar and the
  floating window keep their own tabs, so one can show the agent's drawing while the other
  shows a reference drawing.
- Pick a folder, click a `.vsdx`; the left tree lists pages and shapes, the right pane edits
  the selection.
- From the agent side: ask for a drawing. The 41 actions are split into **four tools**, like the UART plugin's `uart_serial` / `uart_view`: `visio_view` (inspect), `visio_draw` (edit), `visio_connect` (connectors), `visio_export` (rendering). Actions:
  `open`, `text`, `get_shape`, `list`, `create`, `add_shape`, `add_freeform`, `move`, `align`, `swimlane`,
  `set_text`, `set_cell`, `set_prop`, `delete`, `duplicate`, `validate`, `audit_full`,
  `connect`, `connect_styled`, `probe`, `route_style`, `set_route`, `bend`, `clear_route`,
  `move_endpoint`, `set_end_direction`, `add_anchor`, `kinds`, `guide`, `shape_list`, `shape_save`,
  `stencils`, `stencil_info`, `stencil_sheet`, `stencil_add`, `snapshot`, `capabilities`,
  `undo`, `redo`, `normalize`, `export`.
  `examples/basic-shapes.vssx` is a three-master stencil used by the tests.

  The tool schema's `action` enum is generated from the implementation table:
  **an advertised action always has an implementation, and an implemented action is always
  advertised**; the parameter table and the arguments each handler reads are kept aligned by
  the tests (`tests/test_host_contract.mjs`). Any failure is returned as a **tool error**
  instead of success-looking text.

## Configuration

| key | default | meaning |
|---|---|---|
| `pythonPath` | `python` | interpreter used for the engine |
| `defaultFolder` | workspace dir | where the file browser starts |
| `agentTool` | `true` | whether the `visio` tool is registered for the agent; the Agent switch in the panel header toggles it at runtime (remembered in `~/.dsh/visio-agent.json`), `false` starts disabled |

## Compatibility

| component | requirement | notes |
|---|---|---|
| Node.js | **>= 18** | Host half `index.js` uses ESM, `node:` imports and `import.meta.url`; CI runs on Node 20 |
| Python | **>= 3.9** | Engine interpreter: `python` on Windows, `python3` elsewhere; override with `pythonPath` / `DSH_VISIO_PYTHON`. CI runs on 3.12 |
| Pillow | optional | Only PNG export, `snapshot` and stencil previews need it; core read/write and SVG rendering are stdlib |
| DSH host | `>=0.1.7-rc.2` (`dsh.engines.dsh`); **guaranteed on `0.2.2-rc.1`** | desktop profile / Web UI plugin. The build it was first developed against (2026-10-28 first commit) works, but its exact version was not recorded; some earlier builds may work and are not guaranteed. `peerDependencies["@deepseek-ai/dsh"]` lists each prerelease branch explicitly so semver does not silently exclude prereleases |

Machine-readable declarations live in `package.json`: `engines.node`, `dsh.engines.dsh` (informational; pnpm only WARNs by default) and `peerDependencies["@deepseek-ai/dsh"]` (the range npm/pnpm actually validates). Python / Pillow are runtime prerequisites of the plugin itself, see above.

## Architecture

```
index.js            Host entry point: wires routes and the tool (~150 lines)
lib/bridge.js       Python child pool, engine fingerprint, timeouts
lib/paths.js        Write guard: only folders opened in the panel
lib/http.js         route() / JSON / same-origin helpers
lib/schema.js       Tool parameter table + action help text
lib/actions.js      41 action handlers (the schema enum is generated from these)
lib/format.js       bridge state -> the text the model reads
lib/agent-tool.js   `visio` tool registration + the ~/.dsh switch
client.js           Client half: panel, floating window, inspector, i18n
scripts/check.mjs   Dependency-free structural check (syntax, py_compile, action parity, version)
engine/vsdx_core.py Reader/editor/renderer (OPC + XML, stdlib only; PNG paths use Pillow)
engine/visio_bridge.py  JSON line protocol used by the Host
engine/blank_doc.py     Creates a minimal valid .vsdx from scratch
engine/kinds.py         16 built-in shape kinds (ShapeSheet geometry rows + Rounding)
engine/stencil.py       .vssx/.vstx import
tests/                  engine, tool end-to-end, client-render, client-contract, host-contract
```

The Host keeps one engine child process per interpreter and **restarts it when any
`engine/*.py` / `engine/*.json` file changes** (mtime + size fingerprint, file list from a
directory scan instead of a hand-kept list), so edits never run on stale code.

## Development

```bash
npm run check                        # 1s: JS syntax, py_compile, handler<->engine parity, CLIENT_BUILD==version, files[] coverage
npm test                             # everything: 40 engine cases + tool end-to-end + host contract + render + client contract

python tests/test_engine.py          # engine: edits, connectors, undo, export, snapshots, style-injection guards
python tests/test_svg_raster.py      # PNG paints the panel's SVG: element coverage, rotation, dashes, arrows, CJK fonts
node tests/test_tool_integration.mjs # end-to-end: real engine drives build→connect→audit→export→undo
node tests/test_host_contract.mjs    # tool schema ↔ handler table ↔ bridge actions, path guard, fingerprint, real round trip
node tests/test_client_contract.mjs  # zh/en key parity, no hard-coded Chinese, no debug leftovers, CLIENT_BUILD == package version
node tests/test_client_render.mjs    # renders panel/inspector/dialog headlessly
node tests/make_uicheck.mjs          # inspector layout page, measurable in a real browser
```

The published package ships `tests/`, so the suite can run straight from `node_modules`.

## Limitations

- SVG preview approximates Visio typography (line breaking by width estimate).
- **Masters and groups** now render: master instances use the master's own `Geometry`
  (`Rel*` rows, `Ellipse` rows) scaled into the instance box, and group children are drawn
  with their ancestors' rotation composed in (`tests/test_master_geometry.py`,
  `tests/test_group_render.py`). Still incomplete: a master whose part holds several
  sub-shapes only contributes its first shape; resizing a group does not scale its children;
  skew transforms are not supported.
- **PNG export and the panel preview are the same SVG**: `engine/svg_raster.py` interprets
  the output of `to_svg()` (`transform`, `<line>`, `<marker>` arrow heads, dashes,
  `fill-opacity`), paints at 2x and downsamples. `tests/test_svg_raster.py` walks a real
  drawing and fails when the generator emits something the rasterizer cannot paint. The
  only remaining difference is fonts: without `Segoe UI` / Microsoft YaHei the renderer
  falls back to DejaVu and text runs slightly wider. Gradients, filters and pattern fills
  are not implemented (the generator does not emit them either).
- Preview text truncates at 8 lines × 120 chars; `formatState` lists the first 60 shapes
  (with an explicit note beyond that).
- Themes/masters are honoured for geometry and colour, not for every style inheritance rule.
- `set_cell` with a literal value **deletes the cell's formula** (the `F` attribute),
  breaking theme inheritance/geometry constraints; edit formula-bearing drawings in Visio.
- The undo/redo stack lives in the engine process memory (25 steps): any engine restart
  (30 s timeout, engine file change, host reload) clears it, and the panel and agent share
  one stack. On-disk rollback relies on `<file>.bak-<timestamp>` (20 kept by default).
- Saving rewrites the whole zip (entry timestamps reset) and repacks `.vsdm` — macros are
  not executed, and a digital signature is invalidated.
- The `/dsh-visio/op` route checks same-origin; writes go through the path guard
  (`guardRequest`): `export` / `stencil_sheet` output must land in a folder opened in the
  panel and end in `.svg` / `.png`, while reads still accept any absolute path (the engine
  only opens .vsdx/.vsdm/.vssx/.vstx). The engine is the last line of defence: an `out` that
  points at the drawing itself or has the wrong suffix is refused.
- There is no file lock: a drawing open in Visio can still be written, so avoid editing the
  same file on both sides at once.

## Licence

MIT — see [LICENSE](LICENSE).  No third-party fixtures are bundled; tests build their own documents.

## CI

`.github/workflows/ci.yml` runs on every push/PR across Linux and Windows:

- `node --check` on both halves, `py_compile` on the engine
- `tests/test_engine.py` (40 cases: edits, connectors, undo, exports, snapshots)
- `tests/test_client_render.mjs` and `tests/test_client_contract.mjs` (slots + translations)
- `tests/test_host_contract.mjs` (tool schema, handler table, path guard, real bridge round trip)

`release.yml` publishes a zip on every `v*` tag, after the same test suite, and refuses a tag
that does not match `package.json` version.
