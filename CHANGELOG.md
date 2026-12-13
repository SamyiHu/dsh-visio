# Changelog

## 1.24.16 — 2026-12-13

### Added

- **Smart Python auto-discovery**: `lib/bridge.js` now probes real Python 3.9+ executables across `~/.dsh/visio-python`, `python`, `py -3`, `python3`, `%LOCALAPPDATA%\Programs\Python`, `uv`, `C:\Python3*`, Conda and Homebrew/Unix paths, automatically skips the Windows Store stub, and prefers interpreters that already have Pillow installed.
- **Browser `<canvas>` PNG export fallback & SVG export menu**: when Pillow is not installed (or backend PNG export reports a missing Pillow module), clicking **Export** seamlessly rasterizes the live SVG preview in the browser and downloads a crisp PNG directly; added **Export SVG** to the `⋯` overflow menu.
- **Interactive Python setup card & optional one-click portable Python**: when no Python 3.9+ is detected, the empty panel shows an inline setup card with platform-specific install commands (`winget` / `brew` / `apt`), a **Re-check** button (`GET /dsh-visio/config?refresh=1`, no DSH restart required), and on Windows an explicit user-triggered **One-click portable Python** button (`POST /dsh-visio/setup-python`) that downloads and verifies the official python.org Windows Embeddable 3.12 package into `~/.dsh/visio-python/`.

## 1.24.15 — 2026-12-13

### Added

- **DSH 0.3.x compatibility**: widened `engines.dsh`, `dsh.engines.dsh`, and `peerDependencies` (`@deepseek-ai/dsh`, `@deepseek-ai/dsh-client-locale`, `@deepseek-ai/dsh-client-ui-theme`) to cover DSH `0.3.x` (`>=0.2.1-rc.1 <0.4.0-0`).
- **Agent evaluation harness & real-Visio corpus scanner**: added `scripts/eval-agent.mjs` (`npm run eval:agent` / `eval:agent:mock`) for LLM-in-the-loop tool evaluation across 6 Visio tasks with automated `validate`/`audit_full` grading, and `scripts/check_real_visio.py` to test parse, SVG XML validity, PNG rasterization and round-trip saves against Apache POI's real Microsoft Visio `.vsdx` fixtures.
- **Marketplace icon**: added a dedicated 256×256 raster `docs/icon.png`.

### Changed

- **Modular Python engine**: split the 3,863-line `engine/vsdx_core.py` monolith into six acyclic modules (`vsdx_xml.py`, `vsdx_core.py`, `vsdx_edit.py`, `vsdx_routing.py`, `vsdx_style.py`, `vsdx_svg.py`) while keeping `Vsdx` and all public exports 100% backward-compatible.
- **Panel & floating window polish**: derived contrast-safe borders and surfaces from host paper/ink tokens across the panel, floating window, and orb; unified header toggle chip styling; aligned the document tab strip (`14px` left gutter, hidden when only 1 drawing is open, removed stray vertical scrollbar); redrew the floating resize grip with extra status-bar clearance; and styled `.ok` status notices as matching status pills.

### Fixed

- **Real Microsoft Visio compatibility**:
  - Stopped emitting unclosed `<g transform="matrix(...)">` tags in `to_svg()` when skipping grouped 1-D lines or zero-size children (restoring valid SVG XML and PNG export on real Visio files).
  - Stopped double-converting MS-VSDX metric `PageWidth`/`PageHeight` (`U="MM"` is display-only; `V` is already stored in inches).
  - Translated real Visio parent-local group child coordinates by `(parent.x, -parent.y)` and fixed innermost-to-outermost ancestor matrix composition order.
  - Closed the final `Z` stroke edge in `engine/svg_raster.py` so rounded rectangles and closed SVG paths render all four borders in PNG exports.
- **Connector drag & reglue stability**: `move_shape()` now translates the rendered `drawn_points` polyline and syncs `Begin*/End*/Pin*/Width/Height/LocPin*`; `_write_page()` invalidates `_smap`/`_serial` so sequential edits never double-apply drag offsets; `reglue()` and `move_endpoint()` sync the unmoved end to `drawn_points` so detaching/regluing never teleports the opposite endpoint.

## 1.24.14 — 2026-12-06

### Changed

- **Refreshed panel UI and layout**: streamlined the header with a `⋯` overflow menu for maintenance actions (`Refresh`, `Audit`, `Fix units`), reorganized the left sidebar into `Shapes` / `Drawings` / `Pages` tabs, moved canvas mode tools (`Select`, `Link`, `Line`, `Hand`) to a floating left rail, simplified the bottom view pill (`Zoom`, `Grid`, `#IDs`), added card-grouped inspector sections with preset colour swatches, and unified solid card surfaces across dialogs, menus and the floating launcher.
- **Shape identification and onboarding**: added bidirectional hover highlight between the shape list and canvas, a shape search filter, a `#IDs` canvas badge toggle, connection labels (`#from → #to`) for unnamed connectors, crisp vector SVG icons in the shape palette, and updated 4-step tour positioning and shortcuts.

### Fixed

- **Shape geometry & rounding**: fixed vertically inverted `triangle`, `trapezoid`, `arrow_up`, `arrow_down`, and `line` Rel* coordinates in `engine/kinds.py`, set `terminator` rounding to `0.5`, rendered `Rounding` corners in SVG/PNG output, and populated localized default text per shape kind.
- **Rotated ports & smart connector routing**: rotated connection ports with `Angle` across backend (`ports()`, `reglue()`, `route_grammar.anchors()`) and frontend (`portsOf()`), fixed `Begin`/`End` connector ordering after `reglue`, kept connectors from crossing or hugging glued shapes, kept free endpoints orthogonal in right-angle mode, added a `Right-angle` / `Straight` (`ShapeRouteStyle`) toggle, enabled blue drag handles on short interior segments with live polyline preview, and fixed connector label vertical drag scaling (`dy`).
- **Panel interaction & stability**: added solid/pattern fill colour pickers, fixed `audit` error reporting, dead-tab cleanup on missing files, `Escape` / modal keyboard guards, `pointercancel` / `blur` cleanup, and floating window maximize bounds.

## 1.24.13 — 2026-12-03

### Fixed

- **Reverts the image URL suffix from 1.24.12**: the `?v=` query made every screenshot URL fail
  the DSH market's image gate (it only accepts URLs ending in an image extension), so the card
  showed no pictures at all. The README points at the plain `docs/ui-*.png` URLs again, and the
  screenshots are back to the files from before the re-shoot (the re-shoot had also written a
  duplicate frame). Documentation only — no code change.
## 1.24.12 — 2026-12-03

### Fixed

- **Screenshots on the market card were a version behind the UI**: the README still pointed at
  captures of 1.24.2 (glyph toolbar, no fill controls). All four panel images were re-shot against
  1.24.11 and their URLs carry a version suffix, so an image proxy cannot keep serving old bytes.
  Documentation only — no code change.
## 1.24.11 — 2026-12-01

### Fixed

- **Text XML cannot carry no longer corrupts the drawing**: a control character (`\x00`,
  `\x01`, `\x1b`…) or a lone surrogate — half an emoji, what a JS `slice()` or a truncated
  model string leaves behind — went straight into the page part. The saved package then
  failed to parse and the drawing stopped opening; the surrogate case also killed the
  engine daemon mid-reply. Text is sanitised on the way in, and the reply writer falls back
  to `\u` escapes instead of dying.
- **Editing an engine module no longer costs a request**: the fingerprint restart left the
  pool tracking a child it had already killed, so the request that triggered the restart
  failed with "engine exited with code null" and the fresh process was orphaned. The pool
  now ignores the exit of a child it has already replaced.
- **The path guard confines writes again**: a bare `list` no longer unlocks a folder for
  writing (the panel passes `grant: true` when the user picks one), editing a drawing that
  lives outside the opened folders is refused, and a relative `snapshot` folder is anchored
  next to the drawing instead of the Host's working directory.
- **`set_cells` refuses text in a numeric cell**: `Width: "abc"` used to drop the cell and
  collapse the shape to zero width without an error. Numeric cells must parse as numbers
  and `Width`/`Height` must be positive.
- **`create` with `overwrite` keeps a `.bak`**: replacing a drawing was the one write that
  left no way back.
- **Readable failures instead of tracebacks**: a missing stencil, a bad `align` mode, an
  impossible page size and a rasterisation that would need a gigapixel canvas now return a
  400 with a sentence; a missing `shape_id` is named instead of "shape  not found".
- **A glyph the font cannot draw no longer kills the PNG export**: libraqm refuses a whole
  text run when the font has no glyph for one character (an emoji on a box with no emoji
  font), so `snapshot` died with "raqm_layout() failed" and wrote no image at all. The
  renderer now drops just the characters it cannot shape.
- **`npm test` no longer flips the machine's Agent switch**: the host-contract suite posted
  `enabled: false` to `/agent`, which wrote the real `~/.dsh/visio-agent.json` and left the
  visio tools unregistered. The preference path is overridable (`DSH_VISIO_AGENT_PREF`) and
  every harness uses its own file.
- **A crafted package cannot exhaust memory**: every part is loaded into memory for
  editing, so a 2 GB / 50 000-part zip used to be read before anything else happened. Parts,
  per-part size and total unpacked size are now bounded, and a file that is not a zip says
  so instead of surfacing `BadZipFile`.
- **A failed save leaves no `<drawing>.vsdx.tmp`** behind, and a read-only or locked target
  reports "cannot write …" instead of a `PermissionError` traceback.
- **Case folding follows the filesystem**: Windows and macOS compare paths case-insensitively,
  Linux does not — folding everywhere let `/Foo` inherit `/foo`'s write permission.
- **New `tests/test_user_scenarios.mjs`** drives the flows a person actually performs
  (create → draw → connect → export → undo, the agent tool path, and the awkward cases:
  pasted junk text, overwrite, export to a new folder, editing outside the panel).

### Changed

- **A GitHub release now carries its own notes**: the Release workflow publishes the
  `## x.y.z` section of this file instead of the whole document, so a release body is the
  change set of that version rather than every version so far. `npm run check` refuses a
  version that has no section yet.

### Documentation

- **README 变短，细节进 docs/**：README / README.en 只留介绍、截图、安装、五分钟上手和一张文档索引表。
  动作清单移到 `docs/TOOLS.md`，配置与兼容性移到 `docs/CONFIGURATION.md`，开发与测试并入
  `docs/ARCHITECTURE.md`。README 里的截图和文档链接改成绝对地址，npm 页面上也能正常打开
  （`docs/` 本来就不进发布包）。
- **个人操作笔记移出仓库**：发布流程、发布模板与交接待办属于本机笔记，不再随源码外发。
- **删掉与本项目无关的引用**：README、架构文档、代码注释和 CHANGELOG 不再拿别的插件做类比；
  测试夹具里的本机绝对路径改成占位路径（`tests/make_fixture.py` 生成时固定写占位根目录）。

## 1.24.10 — 2026-12-01

### Fixed

- **README no longer hard-codes the npm version**: it said `latest = 1.24.1` long after that was
  true. It now points at the npm page, so this cannot drift again. Documentation only — no code
  change.

## 1.24.9 — 2026-12-01

### Added

- **Line jumps**: where one connector's right-angle run crosses another connector, the later
  one hops over it with a small quadratic bump — the standard "these two cross, they are not
  connected" notation. The bump is a Q curve, so the PNG raster paints it too.
- **Junctions on a line**: a line can carry connection points now (Visio's Connection section).
  Select a line or connector, the inspector has a 汇合点 block with 在中间加汇合点; afterwards other
  connectors can glue to that point (the drop marker snaps to it like any other port).

## 1.24.8 — 2026-12-01

### Fixed

- **Connectors stop short of a master instance**: the router aimed at the shape's cell box, but a
  master (a diamond, an icon with padding) draws its outline *inside* that box, so the line ended
  a few pixels before the tip and the arrowhead vanished under the shape. Routing now uses the ink
  box of a master instance when there is one.

## 1.24.7 — 2026-12-01

### Fixed

- **Dragging a connector no longer deforms it**. Two causes: the glue (`Connects`) stayed
  behind, so the router pulled the line back to the old port while its box had already moved, and
  a routed connector kept its multi-row polyline, which was stretched into the new box.
  - drag an **end point**: that end's glue is dropped and the polyline is flattened to a straight
    run (the other end keeps its glue);
  - drag the **body**: both ends detach and the line goes where you put it, instead of snapping
    back across the page.
- The label drag from 1.24.6 is unchanged and verified in the panel ("文字位置已保存").

## 1.24.6 — 2026-12-01

### Fixed

- **Dragging a connector's label failed with a formula error**: `TxtPinX`/`TxtPinY` inherit
  (`Inh`) from the master on just about every connector, and the cell guard refused the write with
  "cell TxtPinX already has a formula". A label drag is explicit user intent, so `move_label` now
  replaces the pin; regression test included.

## 1.24.5 — 2026-12-01

### Fixed

- **Masters written by name resolve again**: some generators (and Visio itself in a few paths)
  write `Master="Process"` instead of the numeric id, so every such shape fell back to an empty
  outline. Master lookup now tries the id first and then NameU, case-insensitively — on a real
  drawing that is 5 of 17 master instances recovered (the other 12 are connector masters, which
  are routed from their endpoints and legitimately carry no geometry).

## 1.24.4 — 2026-12-01

### Fixed

- **Master instances no longer crash the preview**: a leftover `self._master_outline()` call
  (the method is `_master_geometry` since the refactor) raised `AttributeError` for every shape
  that had a master id *and* its own geometry — which is most stencilled shapes in drawings made
  in real Visio. It now compares against the master's point count and falls back only when the
  local outline is thinner. Regression test included.

## 1.24.3 — 2026-12-01

- **Hatch patterns, bullets and style inheritance**: FillPattern 2-8 draw as SVG `<pattern>` hatches
  (base colour plus lines at the pattern angle, painted in the PNG too); paragraphs with
  `Bullet=1` get their `BulletStr` (default •) prefixed, since Visio keeps bullets as
  formatting rather than text; and `style()` now walks StyleSheet -> StyleSheet references, so a
  derived sheet inherits every cell it does not override.

### Fixed

- Windows: the final rename of a save is retried a few times (20-120 ms backoff) before failing, so
  an antivirus or Explorer holding the file for a moment no longer surfaces as `WinError 5`.

### Added

- **The inspector edits what the renderer draws**: 填充方式 (纯色 / 渐变 / 图案 / 无) with
  start/end colours and angle, a hatch picker with its background colour, a 阴影 block
  (on/off, X/Y offset, colour) and a 文字排版 block (横排/竖排, 项目符号) — all writing through
  `set_cells`, with bullets going through the new `paragraph` action.

### Changed

- The canvas toolbar names its three tools (连线 / 移动 / 网格) instead of showing arrow and hand
  glyphs, so each button reads without hovering.
- **Gradients, shadows and vertical text**: a two-stop linear gradient (`FillGradType`/`FillGradAngle` +
  `FillBkgnd`) becomes a real SVG `<linearGradient>`; the PNG path paints it by blending a
  rotated ramp inside the silhouette. `ShapeShdw*` draws a faded offset copy, and
  `TextDirection` 1/2 wraps on the box height and rotates the run so it reads top-to-bottom.
- **Rotated text is anchored properly in the raster**: the tile rotates about the text anchor (with
  expansion) instead of its own corner, so labels on rotated shapes no longer drift.
- **Embedded pictures render**: a shape with `<ForeignData>` pointing at `visio/media/*` now
  draws that bitmap (inlined as a `data:` URI, so the panel and the PNG path both show it);
  OLE objects get a dashed placeholder labelled OLE instead of an empty hole.
- **The preview says what it approximates**: `preview_gaps` scans a page for OLE objects,
  gradient sections, vertical text and shape shadows; the state carries `previewGaps`, the
  panel shows an amber `预览近似 …` chip with the notes on hover, and the tool text lists them.
- **Skew**: `SkewX`/`SkewY` cells (degrees) now shear the outline around the shape centre, so
  drawings from generators that bend a shape no longer render as their bounding box.
- **Concurrent saves are serialised**: every write takes an advisory `<file>.dsh-visio.lock`
  (120 s TTL, stolen when stale), so two DSH windows, or the panel and an agent, can no longer
  overwrite each other silently; the lock is released in a `finally`.
- **Canvas toolbar calmed down**: the zoom/fit/link/hand/grid strip is one segmented control with the standard border, radius, hairline shadow and a 1px divider; the active tool is a tinted accent chip instead of a solid blue block (and the hand icon is no longer an emoji).
- **Text is measured, not guessed**: wrapping used a 0.55em-per-character estimate; it now
  measures each line with the fonts the preview draws with (`engine/text_metrics.py`, Pillow
  optional, falls back to the estimate), and Latin text breaks at spaces instead of mid-word.
- **Bad input stays a clean error**: `tests/test_robustness.py` drives 13 malformed requests
  (missing file, wrong suffix, unknown action, NaN width, malformed JSON, formula overwrite…)
  and asserts every one answers `ok:false` with a message and never a traceback.
- **`npm run e2e` grew up**: it now creates a drawing in a folder with a space and Chinese
  characters, edits it, writes a formula, undoes/redoes, exports PNG + SVG, snapshots with
  review and reopens it — twelve checks, all against the real engine.
- **Empty state cleaned up**: the inspector pane is hidden until a drawing is open, a folder
  that no longer exists shows a sentence instead of a raw engine error, dead tabs are pruned
  when their folder is listed, and the panel root fills its slot (`width:100%`).
- **Undo survives a restart**: snapshots are written to
  `%TEMP%\dsh-visio-history\<hash>` instead of living only in the engine process, so the panel's
  Undo button keeps working across an engine restart or a Host reload. Creating a drawing resets
  its stack (the old one used to be inherited by the next file at the same path).
- **`set_cell` no longer eats formulas**: a cell that carries a formula is refused with a clear
  message unless the caller passes `force=true`, and the new `set_formula` action writes the
  formula itself (keeping theme inheritance). The panel treats a typed value as intent and
  passes `force`, so editing behaves as before for humans.
- **The tools row has a name in the plugin page**: DSH reads a row's display metadata from
  `<specifier>/locale/<lang>.json` (`meta.title` / `meta.description`), so the tools row showed
  the raw module id `dsh-visio/tools` with an empty description. It now ships
  `tools/locale/{zh,en}.json` and exports them — the page reads "Visio 工具" with a summary of
  the four grouped tools.
- **README refreshed for the new UI**: screenshots are now real captures of the current panel
  (drawing + inspector, tabs, floating canvas, first-run guide) laid out like the showcase
  table, and the known-issues list is six short lines instead of a page.
- **Tools are their own component in the plugin page**: the bundle now inserts two rows —
  `local-visio` (panel) and `local-visio-tools` (`dsh-visio/tools`, the four grouped tools) —
  so Settings → Plugins lists them separately. The two rows share one
  module instance: the panel switch publishes on a small bus and the tools row registers or
  unregisters immediately; `agentLinked()` tells the panel whether the tools are really up.
- **Panel shows the agent link state**: the header switch is now three-state — `Agent 已连接`
  (tools registered), `Agent 关` (user disabled) and `独立模式` (the Host exposed no tools
  service, so the panel still edits but the model cannot see the drawing). `/agent` reports a
  `linked` flag to drive it.
- **Full-stack e2e harness (`npm run e2e`)**: boots the real Host routes with the real Python
  engine and serves the real panel on one port, then drives all four tools (create → shapes →
  connect → validate → export PNG). Handy for clicking through the UI against a live backend.
- **Fixes found by driving the panel**: `create` ignored the file name (the tool only accepted a
  title, so every drawing was `drawing.vsdx`); a new drawing did not open a tab; the export
  notice printed `undefined`; switching to a tab whose file had been deleted left a dead tab.
- **Agent tools split by domain**: one `visio` tool with 41 actions became four — `visio_view`,
  `visio_draw`, `visio_connect`, `visio_export` — so the plugin page / tool list shows what the
  plugin can do at a glance. Each
  tool advertises only its own actions, and its parameter schema only carries the parameters its
  handlers read (derived from the handler source, so it cannot drift).
- **Design language**: the panel now has one set of tokens (radius 6/8/12, type 10.5/11.5/12.5/14,
  control height 28, two shadow levels, one accent) and a normalisation block that pins buttons,
  inputs, tabs and switches to it. Focus rings are one 2px accent ring, primary-button text uses
  `label-on-color` so it survives dark mode, and the floating bar stopped using its own darker blue.
- **Group transforms completed**: a group now composes scale (a group box smaller than its children
  shrinks them) and FlipX/FlipY mirroring on top of rotation, so a resized or mirrored group
  previews like Visio draws it.
- **Tabs, like an editor**: opening a drawing no longer replaces the canvas — it adds a tab
  (switch, close, remembered across restarts). The floating window keeps its own tab set, so
  the sidebar can show the agent's drawing while the float shows a reference drawing.
- **Masters with several shapes**: a master part is a mini page — an icon plus a label, a
  callout with a pointer. `_master_geometry` now walks every shape in the part, normalises
  the union box and scales the whole set into the instance, instead of drawing only the first.
- **Text block layout**: shape text now honours `TextBlock` cells — Left/Right/Top/Bottom
  margins (4pt Visio default), `VerticalAlign` (top/middle/bottom) and the text box width —
  and wraps Latin text at spaces instead of chopping words mid-token. Shapes with a real
  TextBlock keep their point size (Visio wraps); only auto-sized generated shapes shrink to fit.
- **`tests/test_text_layout.py`**: margins move the wrap points, text stays inside the block,
  and VerticalAlign really moves the block (3 cases).
- **The folder follows the agent**: `/config` now reports the Host `workingDirectory`, and the
  panel starts there instead of demanding a folder pick. A header toggle switches between
  follow mode (default, re-checked every 5 s so a mid-session workspace change is picked up)
  and manual mode (remembered). Picking a folder switches to manual by itself.
- **Master instances render from the master**: a drawing made with a real Visio stencil has
  instances with no Geometry of their own, so the preview showed text only. `_master_geometry`
  now parses every Geometry section of the master (Rel* rows, absolute rows, Ellipse rows) and
  scales it into the instance box, honouring FlipX/FlipY.
- **Group children render**: children (`depth > 0`) were skipped outright. They are painted
  with their own geometry, and a rotated group composes its rotation into a matrix over the
  whole set (nested groups included).
- **Two new test files** pin both behaviours (`tests/test_master_geometry.py`,
  `tests/test_group_render.py`, 7 cases) and run in `npm test` and CI.
- **Guided tour**: the first-run card now has a **Start the tour** button that walks the
  four steps with a spotlight over the folder box, the file list, the canvas and the Agent
  switch (skippable, remembered per browser, re-openable from the header "?").
- **Accent colour fixed**: DSH\'s `brand-primary` is a neutral (near-black in light mode,
  near-white in dark), so every "blue" accent rendered black. The panel now routes accents
  through `--dsw-alias-link` (DeepSeek blue #4176E6) via one `--dshv-accent` alias: step
  numbers, Agent switch, focus rings, tab underline, selection rails, spinner, chips.
- **`docs/GETTING-STARTED.md`**: ten-minute tutorial with real panel screenshots
  (`docs/ui-empty.png`, `docs/ui-tour.png`), and a `tests/make_live_panel.mjs` harness
  that boots the real panel in a browser for that kind of visual check.
- **PNG export now paints the panel's SVG**: `engine/svg_raster.py` was a regex matcher that
  silently dropped `<g transform>` (rotated shapes exported upright), `<line>` (every 1D
  connector vanished) and resized arrow heads by guessing. It is now a small SVG interpreter
  (nested transforms, rect/circle/ellipse/line/path, marker arrow heads at spec size,
  dash patterns, fill-opacity, CJK font fallback), painted at 2x and downsampled. A parity
  fixture renders within 0.5% of the Chromium rendering at the same size.
- **`tests/test_svg_raster.py`**: walks a real drawing, fails when `to_svg()` emits an element
  the rasterizer cannot paint, and checks rotation, dashes, arrow heads and text pixels.
- **Removed the dead second renderer** (`engine/vsdx_png.py`, 239 lines): nothing imported it
  since the PNG path moved to the shared SVG.
- **First-run guide**: the empty canvas carries a four-step onboarding card (pick a folder /
  open or create / edit on canvas / let the agent draw), and a `?` button in the header
  reopens the same steps plus the shortcuts. Dismissed once per browser.
- **Host split into modules**: `index.js` was 1220 lines doing six jobs; it is now ~150 lines
  of wiring plus `lib/{bridge,paths,http,schema,actions,format,agent-tool}.js`. No behaviour
  change — same action table, same schema, same path guard, moved.
- **`npm run check`**: dependency-free structural check (JS syntax, `py_compile`, handler →
  engine action parity, `CLIENT_BUILD` vs package version, published-file coverage);
  `npm test` now also runs the headless panel render test.
- **Panel storage**: every localStorage access goes through one guarded `store` helper
  (private mode used to throw at six call sites).
- **Engine readability**: section banners, docstrings on the validators, and the 49-entry
  `ACTIONS` registry grouped by domain. No behaviour change.
- **Docs**: `docs/ARCHITECTURE.md` (layers, invariants, recipes, test map) and a five-minute
  tour in both READMEs; the structure section now lists `lib/` and `scripts/`.

## 1.24.2 (2026-11-24)

- **Panel UI polish**: the header now groups its actions, shows the Agent switch as a
  status pill and treats undo/redo as icons; list selection is a tint with a left rule
  instead of a solid blue block; status errors are dismissible chips. The empty canvas is
  a landing card with one primary action, and the inspector has a sticky shape header,
  two-column geometry fields, segmented line-pattern/route pickers and a compact delete row.
- **Agent tool switch**: the panel header now has an `Agent` toggle that registers or
  unregisters the `visio` drawing tool at runtime (persisted in `~/.dsh/visio-agent.json`);
  `agentTool: false` in the plugin config disables it by default. Panel editing is unaffected.
- **Floating launcher reworked to a three-state orb**: a 44px
  round ball that expands into a labelled capsule on hover and opens the floating
  canvas on click. Its position is stored as a viewport fraction, so resizing the
  DSH window keeps it in the same relative place instead of pressing it into the
  bottom-right corner where other overlays' balls sit. Drag still moves it; the
  default anchor is 24px from the right and 96px from the bottom.

## 1.24.1 (2026-11-16)

- **Ellipse geometry fixed**: the Ellipse row wrote A/B radii swapped, so a
  2.4 x 1.2 ellipse rendered 1.2 x 2.4 while its selection box stayed 2.4 x 1.2.
- **Selection overlay follows rotation**: the dashed box and the eight handles are
  drawn in page space and rotated around the shape centre.
- **PNG export draws ellipses** (the rasteriser only handled rect/path/text).
- **Stencil import repaired**: `stencils` called a non-existent action,
  `stencil_add` ignored the `stencil` argument, masters could only be picked by
  numeric id, and the second import in one session failed on a stale relationship
  cache. All four fixed; `stencil_sheet` verified.
- **Grid** is a faint reference again (0.07 / 0.15 alpha, fine cells hidden when
  denser than 12px) instead of competing with connector lines.
- READMEs now carry panel, shape-editor and connector-editor screenshots plus the
  two showcase drawings.

## 1.24.0 (2026-11-13) — AI drawing parity + editor guidance

- **Escape hatch restored**: `add_shape` accepts an explicit `geometry` vertex list
  (0..1 fractions or absolute inches). Early DeepSeek drawings composed arrow heads,
  decision gates and swimlane decorations from line stacks; the engine always rendered
  them (857 closed paths in a real 467-shape drawing) but the agent tool never exposed
  the primitive. Now any silhouette is expressible again.
- **Two shape libraries**: read-only built-in `engine/shape_library.json` (9 styled shapes)
  plus a user cache at `~/.dsh/visio-shapes.json` (or `DSH_VISIO_SHAPES`) that survives
  upgrades. `shape_save` renders a composed shape once to verify it before caching;
  `shape_list` lists both; `add_shape(kind=<name>)` reuses them.
- **Agent contract**: `guide` / `capabilities` now return a 5k-char machine-readable
  contract for 15 actions (usage / meaning / limits / example / checks), a 7-step
  workflow and hard rules. The tool description points at it instead of a vague paragraph.
- **Check stage**: `snapshot(review=true)` attaches a structured audit report. The DSH
  tool result schema is text-only, so the model reads the report and the user views the
  PNG in the panel - stated honestly in the contract.
- **AI-side parity with the UI**: `audit_full` adds overlap / out-of-page / text-overflow
  checks on top of `validate`; `align` snaps shapes by edges/centres; `add_shape` accepts
  font colour/size/bold, line pattern/width and rotation.
- **Connector label drag fixed**: the renderer no longer snaps `TxtPin*` back to the line
  midpoint, the drag converts screen pixels to inches and flips `dy` correctly, and the
  commit refreshes the document instead of being quiet.
- 40 engine tests (+5), client render/contract green.
- **Dashed connectors actually render now.** Neither rasteriser honoured
  `stroke-dasharray` (PIL's `draw.line` has no dash support), so a rework link
  written as `LinePattern=2` still came out solid. `svg_raster` walks each
  segment and paints the on-runs; `vsdx_png` got the same helper.
- **Connector layer ordering fixed**: `to_svg` used to emit connectors BEFORE the
  shape layer, so opaque lane bands and node boxes hid every arrow.
- **`connect_styled`**: one action builds a connector with explicit orthogonal
  waypoints plus its own colour and dash pattern - the way a process map needs
  navy normal flow, green cross-lane delivery and red dashed rework side by side.
- **`text_bg`**: white (`true`) or transparent (`false`) plate behind shape text,
  exposed to the agent so labels sitting on a line stay readable.
- **Grid no longer paints over shapes**: the page carries its own grid background
  and the SVG sits above it; the outside grid layer is `z-index:-1`.
  (Previously grid lines showed through every filled node.)
- **Fixed connectors being hidden behind shapes**: `to_svg` assembled the
  connector layer BEFORE the shape layer, so any opaque lane band / node box
  covered the arrows (a generated swimlane map looked like it had no links).
  Layer order is now shapes -> connectors -> 1-D lines. Verified by drawing a
  47-shape / 14-connector A3 process map through agent actions only.
- `connect` accepts optional `line_width` / `line_color` / `line_pattern`
  (defaults in the file are untouched).
- `tests/draw_ai_showcase.py`: reproducible end-to-end AI drawing check.

### Editor
- Line style picker for any shape or connector (solid / dashed / dotted / dash-dot / none).
- Endpoint direction controls: pin either end to the top, bottom, left or right side of its shape.
- Free endpoint drag with a 0.25in port magnet; Alt forces a free drop.
- Segment drag magnet reduced to 0.05in (Shift disables it), dead zone 0.004in.
- Workspace grid restored; the page (export / PNG area) is framed and shares the same phase.
- Keyboard shortcuts work inside the DSH shell (focusable root, capture-phase listener, composedPath).

### Agent tool
- New actions: `move_endpoint`, `set_end_direction`, `add_anchor`, `swimlane`.
- `connect_styled`: orthogonal and within-lane validation, endpoint side-midpoint policy (auto-snap 0.15in),
  no route through a shape; every bypass needs `user_approved=true`.
- `audit_full(strict=true)` fails on any warning; new checks `arrow-degenerate`,
  `endpoint-inside-shape`, `endpoint-off-midpoint` and a lane-aware crossing filter.

## 1.23.0 — 2026-11-12

Connector interaction polish, keyboard shortcuts and a full-workspace grid.

- **Connector drags no longer judder.** The hover handler rebuilt four connection dots
  on every `pointermove` during a drag; they also sat under `elementFromPoint` and
  made the drop target flicker. Hover work is now suspended for the whole gesture, and
  drop-target groups are cached once instead of queried every frame.
- **The connect preview has an arrow head and distinct ends**: a hollow start dot and a
  filled arrow head at the target, so direction is obvious before releasing. Hover dots
  are green (start), the tooltip reads `起点 #A → 终点 #B`, and re-glue says 新起点/新终点.
- **Grabbing an existing line moves the whole connector** (a plain `move`) instead of
  bending one run (`move_segment`). Only the blue segment dot adjusts a run now, so a
  click-and-drag on a line can no longer silently turn it into a jog.
- **Right-button drag pans the canvas** in any tool, and the native context menu is
  suppressed on the canvas.
- **Keyboard shortcuts**: `Del`/`Backspace` delete, `Ctrl+Z` undo, `Ctrl+Shift+Z` /
  `Ctrl+Y` redo, `Esc` deselect. A hint sits in the status bar so they are discoverable.
- **The grid is one continuous net across the whole workspace, including inside the
  page.** It is a measuring aid for comparing shape sizes, so it must stay visible
  over the paper rather than stopping at its edge. The page is now transparent with
  only a size border; the grid lives in the scrolling content layer (so panning
  cannot shift it against the shapes) and its offset is a multiple of the cell size
  (so a grid line always lands exactly on the page's SVG origin at any zoom).
  Cells stay a quarter inch of the drawing. The cell size and the page element's
  aspect ratio are derived from the SVG `viewBox` (which the engine pads by 0.25in and
  may extend for off-page shapes), not from the paper size: using two different scales
  made the grid drift against the shapes and stretch the drawing on the y axis. Grid
  origin also compensates for the `viewBox.x/y` padding. Verified at 64% / 100% / 195%:
  x and y px-per-inch agree within 0.001%, and a 2.2 x 0.9in shape always spans
  8.8 x 3.6 cells.
- `ENGINE_VERSION` and the `/config` engine string now read `package.json` instead of
  a hard-coded `1.0.0`, so the build shown in the panel and reported by the engine
  agree. `tests/test_client_contract.mjs` asserts `CLIENT_BUILD === package.version`.
- **Compatibility declared explicitly.** A peer range without explicit prerelease
  branches silently excludes every prerelease harness build, so `package.json` pins
  official `@deepseek-ai/*` packages as `peerDependencies`. It now has `engines.node >=18`, `dsh.engines.dsh
  >=0.1.7-rc.2`, and `peerDependencies["@deepseek-ai/dsh"]` with explicit `||`
  branches (`^0.1.7-rc.2 || ^0.2.0-rc.1 || ^0.2.1-rc.1 || ^0.2.2-rc.1`). Verified with
  node-semver: `0.2.2-rc.1` (the guaranteed host) and the early `0.1.7-rc.2` both match,
  `0.3.0` does not. Both READMEs gained a Compatibility section distinguishing the
  guaranteed version, the first-build version, and earlier builds that are not guaranteed;
  `tests/test_client_contract.mjs` asserts the fields stay present.
- **Dependency documentation corrected** after upstream review: the core engine is
  stdlib-only, but PNG export, `snapshot` and stencil previews need Pillow. Both READMEs
  now state Python 3.9+ on `PATH` and Pillow for those paths.
- `.gitattributes` pins LF so editor CRLF churn no longer shows whole-file diffs.
- Client render test updated for the workspace grid; browser harness grew to 37 assertions
  (preview direction, line-body drag, right-button pan, grid coverage).

## 1.22.1 — 2026-11-02

- **A new shape no longer lands on top of the previous one.** Every insert was placed at
  the exact centre of the page, so clicking 矩形 twice produced two identical boxes stacked
  on each other: the canvas did not change and the click looked like it had failed. New
  shapes now cascade to the first free spot on the page.
- **A new shape is selected immediately**, so its eight handles and the inspector are there
  without a second click.

## 1.22.0 — 2026-11-02

- **Resize a shape by its handles.** A selected shape now shows eight scale handles
  (four corners, four edges). Dragging one rewrites Width/Height and keeps the opposite
  edge anchored; Shift on a corner keeps the aspect ratio; a dashed box previews the
  result while dragging.
- **Rotation.** A knob above the shape sets the Angle cell (Shift snaps to 15°), the value
  is editable in the inspector, and the renderer now applies it — the Angle cell used to be
  ignored, so a rotated shape in a real drawing came out upright.
- **Connector ends are round dots**, not red squares: an end is a point you drop on a port,
  not a shape handle.
- Browser harness: 30 assertions (+6) covering the handles, resizing and rotation.

## 1.21.2 — 2026-11-02

Repository hygiene only, no behaviour change.

- The repository root had collected 95 scratch files (throw-away drawings, probe scripts,
  screenshots), 40 of which had been committed by accident, plus 40 `*.bak-*` backup copies.
  All of them are gone; the root now holds only project files.
- `.gitignore` is regrouped and refuses anything matching `/_*`, so a probe script or a
  screenshot dropped in the root can never be committed again. Scratch output belongs in
  `tests/_out/`, which is ignored.

## 1.21.1 — 2026-11-02

- **The background grid did not scale with the shapes.** The cell size was a fixed
  `18px * zoom` while the page was `fitBox * zoom`, so grid and drawing ran on two
  unrelated scales and slid against each other when zooming. A cell is now a quarter
  inch of the drawing (`pageBox / pageWidth * 0.25`) and the grid is painted on the page
  element itself, so it shares the page origin: an 11in page is 44 cells wide at every
  zoom level.
- The grid now covers the page only (as Visio does) instead of the whole scroll area.
- The page no longer shrinks below its zoomed width (`max-width:100%` used to squeeze it
  inside the scroll box, which also desynchronised the grid from the SVG).
- Browser harness: one more assertion that the cell count stays constant across a
  two-step zoom (24 assertions total).

## 1.21.0 — 2026-11-02

- **A line is a line, not a shape.** The 直线 tool used to drop a 2x1.2in box with a diagonal
  drawn inside it: it had a fill, eight scale handles and took part in shape alignment. It now
  creates a 1-D line (Begin/End cells), is drawn by its own renderer pass (a horizontal line
  has a zero-height box and used to disappear entirely), is selected with two end dots instead
  of a dashed box, and the inspector edits X1/Y1/X2/Y2 instead of width/height. The tool also
  arms the canvas: drag to draw the line, hold Shift for a perfect horizontal or vertical.
- **Connection points are a second alignment dimension.** Dragging a shape now first tries to
  line one of its four connection points up with a connection point of another shape, on both
  axes, and shows a short blue guide between the two points that matched. Box edges and centre
  lines still work as before and are drawn in red; connections win when both apply.
- **Drag-to-connect.** Hovering a shape reveals its connection dots; dragging from one dot to
  another shape creates the connector and glues it to the port it was released near. This is one
  gesture instead of arming a tool and clicking two shapes (the tool is still there).
- `connect` accepts explicit `from_port` / `to_port`, and the router now honours the ports a
  connector is already glued to instead of picking a nicer side, so a dropped end stays where
  the drop marker said it would.
- Moving a shape commits through the ordinary response instead of a "light" one plus a second
  render request: between the two, handles were placed from the new coordinates into the old
  picture and could sit inches away from the shape they belonged to.
- 4 more engine tests (35 total) for 1-D lines, explicit ports and pin-preserving routing; the
  browser harness grew to 23 assertions covering the line tool, connection-point guides and
  drag-to-connect.
- Connector handles were positioned from the stored Begin/End points while the picture drew
  the automatic route, so they floated away from the line. The panel now receives the
  polyline that is actually rendered.
- Dragging a connector segment used the same two-point stub, so the first drag replaced the
  automatic route with a two-point detour. It now starts from the drawn polyline.
- A dragged connector end now **snaps to the nearest connection point** of the target shape
  (four edge midpoints, or the shape's own `Connection` rows), so the end is glued to a real
  port instead of floating where the mouse was released.
- Connector handles are larger with a screen-pixel outline, so they stay visible when zoomed
  out.
- The whole connector is now grabbable: a wide invisible band follows the line, so dragging
  the line itself works instead of only the small dots.
- The drag axis follows the run (horizontal runs move up/down, vertical runs move sideways),
  which is why a sideways drag on a horizontal line used to do nothing.
- Collinear points are dropped before the handles are built, so one run is one corner.
- Dragging a connector end now shows a **drop preview**: a green dot marks the port it will
  glue to, a dashed line joins it to the cursor, and the tooltip names the target shape.
  Releasing with no target reports it instead of silently doing nothing.
- **Fixed dragging the line itself doing nothing**: the grab band sent `shape_id: null`
  (it read `data-route-handle` off an element that has `data-route-band`), so the engine
  rejected every request. Both handles now resolve the connector the same way.
- **Fixed an end dropped onto one shape landing on its neighbour**: the pointer was mapped
  through the viewBox as if it started at the origin, but the engine pads the view box by
  0.25in. The offset is now applied, so a release lands on the port under the cursor.
- **Fixed a re-glued end leaving the line behind**: `reglue` rewrote the glue rows and the
  Begin/End cells but not the hand-drawn polyline, so the picture kept the old corner. The
  route's end point now moves too, and keeps the run axis aligned.
- **Fixed the segment drag pulling the ends**: `move_segment` shifted the neighbouring
  corners as well, so a run that touched an end dragged that end with it, and a two-point
  line came back as a non-orthogonal three-point stub. Ends are now fixed, only the run
  under the cursor travels, and a straight line grows a proper jog first.
- A hand-drawn route of exactly two points now stays manual (`drawn_points` used to need
  more than two points, so straightening a connector handed it back to the router).
- The zoom toolbar moved out of the drawing into a dock row under it: floating over the
  page it could cover a connector handle near the bottom edge and swallow the click.
- **Fixed a connector drawn straight through a shape**: the router crashed in `assign()`
  (`StopIteration` on shapes that carry their own `Connection` rows), returned no routes,
  and every connector fell back to a two-point stub across the page. The fallback now uses
  the node's real anchors.
- **Connectors route around shapes, not through them.** The candidate search only nudged the
  join by a few tenths of an inch, so two ends on opposite sides of a box had no way around
  it. Routing now also tries lanes just outside every box, which is what actually gets the
  line around a shape. A matrix of all 26 single-end reglue combinations in `examples/demo.vsdx`
  went from 12 crossings to 0.
- **A re-glued end no longer keeps a hand-drawn route that cuts through a shape.** Hand-drawn
  geometry wins over the router, so dragging an end across the diagram parked the crossing
  permanently. `reglue` now drops that route and lets the router re-route it.
- **The drop marker now matches where the end lands** (what you see is what you get). The green
  marker was positioned through a second transform that mixed the viewBox origin into sheet
  coordinates, so it promised a port 0.25in away from the one the drop glued to. The panel
  also uses the engine's real `Connection` points instead of guessing four bbox midpoints,
  and the tooltip names the exact coordinate it will commit.
- **Alignment assist while dragging a connector run**: the run snaps to the edges and centre
  lines of the nearby shapes, a blue dashed guide shows the line it aligned to, and the tooltip
  says `[对齐]`. Hold Alt to drag free. Shape drags use the same guide code.
- **Zero-length connectors are marked, not drawn**: a connector whose two ends coincide was
  painted as a bare arrow head floating in mid-air with no line to grab. It is now drawn as a
  dashed marker with a warning, keeps a click target, and `set_route` refuses to create one.
- **Micro steps in a route are collapsed**: a router landing 0.017in beside its port left a step
  that reads as a kink at high zoom and gives the segment handles a useless extra run. Steps
  under 0.02in are removed without moving either glued end.
- Rendering now draws exactly `drawn_points()` — the polyline the panel shows — instead of the
  raw Geometry rows, so the picture and the handles can no longer disagree.
- New regression tests: 16 engine tests for `reglue` / `move_segment` / `_simplify` /
  `drawn_points` / degenerate connectors / route rendering, plus `tests/interactive.html` — a
  real-browser harness that drives the actual panel against the actual engine and asserts the
  connector gestures, including that the drop marker and the committed end agree.


## 1.20.0
- **Fixed the segment handles never appearing**: they were appended after `</svg>`, so the
  browser never rendered them. That is why dragging a connector did nothing.
- Every connector end now has a red square handle; dragging it re-glues that end to the
  nearest shape (`reglue`, which writes the page-level `<Connects>` row Visio actually uses).
- A **connect tool** in the toolbar: click a shape, then a second one, and a connector is
  created between them.


## 1.19.1
- Connector editing now works the way Visio does: every run of a selected connector gets a
  handle at its middle, and dragging it slides that run (horizontal runs move up/down,
  vertical runs move sideways). The two ends never move.
- Dragging a straight connector for the first time splits it into a detour so there is a
  corner to slide.
- The up/down/left/right buttons are gone; they were an invention of mine, not Visio.


## 1.19.0
- Connector routing can be edited by hand. Select a connector and the inspector shows a
  **走线** section: over / under / left / right, or auto. The polyline is written into the
  connector's `Geometry` section, and a hand-routed connector is no longer touched by the
  automatic router.
- A blue dot on the selected connector can be dragged to add a bend (`bend`), so the line
  can be shaped point by point.
- A detour that would fold back on itself is redirected to a sideways lane instead.


## 1.18.4
- Fixed the reset and close buttons of the floating window: a pointerdown on the title bar
  called `preventDefault()`, which swallowed the click that followed.
- The title bar is kept below the app chrome (y >= 48), and the left move handle is now a
  thin strip that appears on hover, so it no longer blocks the panel underneath.


## 1.18.3
- The floating canvas can no longer be dragged under the app chrome: the title bar always
  stays reachable, and a geometry saved on a larger screen is clamped when it opens.
- `Esc` closes the floating window, and a reset button (top right) puts it back on screen,
  so a stuck window is always recoverable.


## 1.18.2
- The floating canvas window can be moved from a dedicated handle on its left edge, not
  only by its title bar.
- The bottom-right launcher is draggable; its position is remembered, and a drag no longer
  toggles the window (only a click does).


## 1.18.1
- Dragging a shape **snaps to the other shapes**: left/right/top/bottom edges and centre
  lines within 0.35in, with red dashed guide lines showing which line it locked onto.
- With nothing to align to, the move falls back to a 0.25in grid (`Alt` turns that off).


## 1.18.0
- Guide arrows on the four sides of a selected shape. Clicking one **connects** to an
  aligned neighbour (`probe` finds it), or **duplicates** the shape in that direction and
  links the copy when nothing is aligned.
- `Delete` / `Backspace` deletes the selection without a dialog (undo covers it), `Esc`
  clears the selection; typing in a field still never triggers them.
- New engine actions `probe` and `duplicate`, also exposed to the `visio` tool.


## 1.17.0
- Connectors are laid out from Visio's **connection points**: `Section N="Connection"`
  rows when a shape defines them (X/Y plus the DirX/DirY normal), otherwise the four edge
  midpoints a plain 2-D shape gets by default.
- One connection point carries at most one connector (`anchor-shared`), a line leaves and
  enters along the port normal (`dir-mismatch`), and a decision's branches spread over
  different points, preferring the side opposite its entry (`branch-ports`).


## 1.16.3
- Connectors are laid out from the **relationship graph**, not drawn straight from the
  stored cells: `engine/route_grammar.py` builds nodes/edges, gives every connector end its
  own side, and routes orthogonally around obstacles.
- The same module **checks the grammar** (axis-aligned, on-boundary, no crossing, no shared
  port, decisions spread their branches over distinct sides) and reports violations instead
  of shipping a broken picture.


## 1.16.2
- Connectors attach to the **middle of the facing side** and route at right angles, so a line
  never stops short of a shape, dives into it at an angle, or leaves a dangling stub.


## 1.16.1
- Dynamic connectors are drawn with **right-angle routing**, the way Visio shows them,
  instead of the straight diagonal stored in the file.
- `validate` also reports connectors that **run through an unrelated shape** — before, it
  only checked that Connect rows existed, so a visibly broken page could still pass.


## 1.15.3
- The inspector has an **occlusion** switch for the text block (`TextBkgnd`): on = an opaque
  white block behind the text, so lines underneath are hidden.


## 1.15.1
- Dragging a connector label moves only the text block (`TxtPinX/TxtPinY`); the line keeps
  its endpoints.
- Connector labels resolve their colour like any other text (Character runs / style / theme)
  instead of a hardcoded grey.


## 1.15.0
- Connectors move by their endpoints: dragging a connector (or its label) no longer
  rewrites Width/Height, which used to collapse the line.
- Editing text keeps the Character runs, so per-line colours survive a text edit.
- LinePattern 0 means no outline; connectors are drawn behind shapes so labels stay readable.
- `tests/make_uicheck.mjs`: renders the inspector in a real browser and measures the boxes.


## 1.14.4
- The text box spans the full inspector width (it was sized by the browser's default `cols`),
  and its height dropped to 74px (3 rows), still resizable.


## 1.14.3
- The panel footer shows the client build (`v1.14.3`), so a stale bundle is visible at a glance.


## 1.14.2
- Geometry fields share one 4-column grid: no field can grow wider than its neighbours.
- The text box is 104px tall (was 64px) and resizable.


## 1.14.1
- Geometry is kept inside the page: drag clamps to the page box, and typing X/Y/W/H clamps too.
- The inspector shows a red "outside the page" warning with a one-click "bring back" action.


## 1.14.0
- `stencil_info`: name, prompt, keywords, size, shape count and sample text per master.
- `stencil_sheet`: PNG contact sheet of every master in a `.vssx`/`.vstx`.
- `snapshot`: renders every page to PNG **through the same SVG the panel shows**
  (`engine/svg_raster.py`), so exports and preview can no longer drift.
- `capabilities`: machine-readable list of actions, kinds and notes.
- `examples/basic-shapes.vssx` + `tests/make_vssx.py` fixture builder.


## 1.13.2
- Drag: `pointercancel` / window `blur` end the drag, so a release outside the window no
  longer leaves a shape at 85% opacity with a stale selection box.
- Selection survives the post-drop refresh (`render` with `selected` instead of `svg`).
- Polling pauses while the right pane has focus, so typing is never overwritten.
- SVG root and page container no longer clip: a shape dragged past the page edge stays visible.


## 1.12.0
- Relationship audit (`validate`): empty connectors, dangling ids, floating endpoints,
  zero-size shapes, connector labels.
- Text: per-run colours, `TxtWidth` soft wrap, centred blocks, optional `TextBkgnd` fill.
- Shape fill translucency (`FillForegndTrans`) honoured.
- Connectors: real line colour/weight, begin+end arrow markers.
- Engine hot-restart when `engine/*.py` changes.

## 1.10.0
- Master outline fallback when a master instance carries broken local geometry.

## 1.8.0
- 16 built-in kinds, `.vssx` stencil import, floating canvas, zoom/pan, undo/redo.

## 1.0.0
- First working panel: file browser, SVG preview, text/cell editing, create/new.
## 1.24.0 (2026-11-13) — AI drawing parity + editor guidance

- **Escape hatch restored**: `add_shape` accepts an explicit `geometry` vertex list
  (0..1 fractions or absolute inches). Early DeepSeek drawings composed arrow heads,
  decision gates and swimlane decorations from line stacks; the engine always rendered
  them (857 closed paths in a real 467-shape drawing) but the agent tool never exposed
  the primitive. Now any silhouette is expressible again.
- **Two shape libraries**: read-only built-in `engine/shape_library.json` (9 styled shapes)
  plus a user cache at `~/.dsh/visio-shapes.json` (or `DSH_VISIO_SHAPES`) that survives
  upgrades. `shape_save` renders a composed shape once to verify it before caching;
  `shape_list` lists both; `add_shape(kind=<name>)` reuses them.
- **Agent contract**: `guide` / `capabilities` now return a 5k-char machine-readable
  contract for 15 actions (usage / meaning / limits / example / checks), a 7-step
  workflow and hard rules. The tool description points at it instead of a vague paragraph.
- **Check stage**: `snapshot(review=true)` attaches a structured audit report. The DSH
  tool result schema is text-only, so the model reads the report and the user views the
  PNG in the panel - stated honestly in the contract.
- **AI-side parity with the UI**: `audit_full` adds overlap / out-of-page / text-overflow
  checks on top of `validate`; `align` snaps shapes by edges/centres; `add_shape` accepts
  font colour/size/bold, line pattern/width and rotation.
- **Connector label drag fixed**: the renderer no longer snaps `TxtPin*` back to the line
  midpoint, the drag converts screen pixels to inches and flips `dy` correctly, and the
  commit refreshes the document instead of being quiet.
- 40 engine tests (+5), client render/contract green.
- **Dashed connectors actually render now.** Neither rasteriser honoured
  `stroke-dasharray` (PIL's `draw.line` has no dash support), so a rework link
  written as `LinePattern=2` still came out solid. `svg_raster` walks each
  segment and paints the on-runs; `vsdx_png` got the same helper.
- **Connector layer ordering fixed**: `to_svg` used to emit connectors BEFORE the
  shape layer, so opaque lane bands and node boxes hid every arrow.
- **`connect_styled`**: one action builds a connector with explicit orthogonal
  waypoints plus its own colour and dash pattern - the way a process map needs
  navy normal flow, green cross-lane delivery and red dashed rework side by side.
- **`text_bg`**: white (`true`) or transparent (`false`) plate behind shape text,
  exposed to the agent so labels sitting on a line stay readable.
- **Grid no longer paints over shapes**: the page carries its own grid background
  and the SVG sits above it; the outside grid layer is `z-index:-1`.
  (Previously grid lines showed through every filled node.)
- **Fixed connectors being hidden behind shapes**: `to_svg` assembled the
  connector layer BEFORE the shape layer, so any opaque lane band / node box
  covered the arrows (a generated swimlane map looked like it had no links).
  Layer order is now shapes -> connectors -> 1-D lines. Verified by drawing a
  47-shape / 14-connector A3 process map through agent actions only.
- `connect` accepts optional `line_width` / `line_color` / `line_pattern`
  (defaults in the file are untouched).
- `tests/draw_ai_showcase.py`: reproducible end-to-end AI drawing check.
## 1.23.0 — 2026-11-12

Connector interaction polish, keyboard shortcuts and a full-workspace grid.

- **Connector drags no longer judder.** The hover handler rebuilt four connection dots
  on every `pointermove` during a drag; they also sat under `elementFromPoint` and
  made the drop target flicker. Hover work is now suspended for the whole gesture, and
  drop-target groups are cached once instead of queried every frame.
- **The connect preview has an arrow head and distinct ends**: a hollow start dot and a
  filled arrow head at the target, so direction is obvious before releasing. Hover dots
  are green (start), the tooltip reads `起点 #A → 终点 #B`, and re-glue says 新起点/新终点.
- **Grabbing an existing line moves the whole connector** (a plain `move`) instead of
  bending one run (`move_segment`). Only the blue segment dot adjusts a run now, so a
  click-and-drag on a line can no longer silently turn it into a jog.
- **Right-button drag pans the canvas** in any tool, and the native context menu is
  suppressed on the canvas.
- **Keyboard shortcuts**: `Del`/`Backspace` delete, `Ctrl+Z` undo, `Ctrl+Shift+Z` /
  `Ctrl+Y` redo, `Esc` deselect. A hint sits in the status bar so they are discoverable.
- **The grid is one continuous net across the whole workspace, including inside the
  page.** It is a measuring aid for comparing shape sizes, so it must stay visible
  over the paper rather than stopping at its edge. The page is now transparent with
  only a size border; the grid lives in the scrolling content layer (so panning
  cannot shift it against the shapes) and its offset is a multiple of the cell size
  (so a grid line always lands exactly on the page's SVG origin at any zoom).
  Cells stay a quarter inch of the drawing. The cell size and the page element's
  aspect ratio are derived from the SVG `viewBox` (which the engine pads by 0.25in and
  may extend for off-page shapes), not from the paper size: using two different scales
  made the grid drift against the shapes and stretch the drawing on the y axis. Grid
  origin also compensates for the `viewBox.x/y` padding. Verified at 64% / 100% / 195%:
  x and y px-per-inch agree within 0.001%, and a 2.2 x 0.9in shape always spans
  8.8 x 3.6 cells.
- `ENGINE_VERSION` and the `/config` engine string now read `package.json` instead of
  a hard-coded `1.0.0`, so the build shown in the panel and reported by the engine
  agree. `tests/test_client_contract.mjs` asserts `CLIENT_BUILD === package.version`.
- **Compatibility declared explicitly.** A peer range without explicit prerelease
  branches silently excludes every prerelease harness build, so `package.json` pins
  official `@deepseek-ai/*` packages as `peerDependencies`. It now has `engines.node >=18`, `dsh.engines.dsh
  >=0.1.7-rc.2`, and `peerDependencies["@deepseek-ai/dsh"]` with explicit `||`
  branches (`^0.1.7-rc.2 || ^0.2.0-rc.1 || ^0.2.1-rc.1 || ^0.2.2-rc.1`). Verified with
  node-semver: `0.2.2-rc.1` (the guaranteed host) and the early `0.1.7-rc.2` both match,
  `0.3.0` does not. Both READMEs gained a Compatibility section distinguishing the
  guaranteed version, the first-build version, and earlier builds that are not guaranteed;
  `tests/test_client_contract.mjs` asserts the fields stay present.
- **Dependency documentation corrected** after upstream review: the core engine is
  stdlib-only, but PNG export, `snapshot` and stencil previews need Pillow. Both READMEs
  now state Python 3.9+ on `PATH` and Pillow for those paths.
- `.gitattributes` pins LF so editor CRLF churn no longer shows whole-file diffs.
- Client render test updated for the workspace grid; browser harness grew to 37 assertions
  (preview direction, line-body drag, right-button pan, grid coverage).

## 1.22.1 — 2026-11-02

- **A new shape no longer lands on top of the previous one.** Every insert was placed at
  the exact centre of the page, so clicking 矩形 twice produced two identical boxes stacked
  on each other: the canvas did not change and the click looked like it had failed. New
  shapes now cascade to the first free spot on the page.
- **A new shape is selected immediately**, so its eight handles and the inspector are there
  without a second click.

## 1.22.0 — 2026-11-02

- **Resize a shape by its handles.** A selected shape now shows eight scale handles
  (four corners, four edges). Dragging one rewrites Width/Height and keeps the opposite
  edge anchored; Shift on a corner keeps the aspect ratio; a dashed box previews the
  result while dragging.
- **Rotation.** A knob above the shape sets the Angle cell (Shift snaps to 15°), the value
  is editable in the inspector, and the renderer now applies it — the Angle cell used to be
  ignored, so a rotated shape in a real drawing came out upright.
- **Connector ends are round dots**, not red squares: an end is a point you drop on a port,
  not a shape handle.
- Browser harness: 30 assertions (+6) covering the handles, resizing and rotation.

## 1.21.2 — 2026-11-02

Repository hygiene only, no behaviour change.

- The repository root had collected 95 scratch files (throw-away drawings, probe scripts,
  screenshots), 40 of which had been committed by accident, plus 40 `*.bak-*` backup copies.
  All of them are gone; the root now holds only project files.
- `.gitignore` is regrouped and refuses anything matching `/_*`, so a probe script or a
  screenshot dropped in the root can never be committed again. Scratch output belongs in
  `tests/_out/`, which is ignored.

## 1.21.1 — 2026-11-02

- **The background grid did not scale with the shapes.** The cell size was a fixed
  `18px * zoom` while the page was `fitBox * zoom`, so grid and drawing ran on two
  unrelated scales and slid against each other when zooming. A cell is now a quarter
  inch of the drawing (`pageBox / pageWidth * 0.25`) and the grid is painted on the page
  element itself, so it shares the page origin: an 11in page is 44 cells wide at every
  zoom level.
- The grid now covers the page only (as Visio does) instead of the whole scroll area.
- The page no longer shrinks below its zoomed width (`max-width:100%` used to squeeze it
  inside the scroll box, which also desynchronised the grid from the SVG).
- Browser harness: one more assertion that the cell count stays constant across a
  two-step zoom (24 assertions total).

## 1.21.0 — 2026-11-02

- **A line is a line, not a shape.** The 直线 tool used to drop a 2x1.2in box with a diagonal
  drawn inside it: it had a fill, eight scale handles and took part in shape alignment. It now
  creates a 1-D line (Begin/End cells), is drawn by its own renderer pass (a horizontal line
  has a zero-height box and used to disappear entirely), is selected with two end dots instead
  of a dashed box, and the inspector edits X1/Y1/X2/Y2 instead of width/height. The tool also
  arms the canvas: drag to draw the line, hold Shift for a perfect horizontal or vertical.
- **Connection points are a second alignment dimension.** Dragging a shape now first tries to
  line one of its four connection points up with a connection point of another shape, on both
  axes, and shows a short blue guide between the two points that matched. Box edges and centre
  lines still work as before and are drawn in red; connections win when both apply.
- **Drag-to-connect.** Hovering a shape reveals its connection dots; dragging from one dot to
  another shape creates the connector and glues it to the port it was released near. This is one
  gesture instead of arming a tool and clicking two shapes (the tool is still there).
- `connect` accepts explicit `from_port` / `to_port`, and the router now honours the ports a
  connector is already glued to instead of picking a nicer side, so a dropped end stays where
  the drop marker said it would.
- Moving a shape commits through the ordinary response instead of a "light" one plus a second
  render request: between the two, handles were placed from the new coordinates into the old
  picture and could sit inches away from the shape they belonged to.
- 4 more engine tests (35 total) for 1-D lines, explicit ports and pin-preserving routing; the
  browser harness grew to 23 assertions covering the line tool, connection-point guides and
  drag-to-connect.
- Connector handles were positioned from the stored Begin/End points while the picture drew
  the automatic route, so they floated away from the line. The panel now receives the
  polyline that is actually rendered.
- Dragging a connector segment used the same two-point stub, so the first drag replaced the
  automatic route with a two-point detour. It now starts from the drawn polyline.
- A dragged connector end now **snaps to the nearest connection point** of the target shape
  (four edge midpoints, or the shape's own `Connection` rows), so the end is glued to a real
  port instead of floating where the mouse was released.
- Connector handles are larger with a screen-pixel outline, so they stay visible when zoomed
  out.
- The whole connector is now grabbable: a wide invisible band follows the line, so dragging
  the line itself works instead of only the small dots.
- The drag axis follows the run (horizontal runs move up/down, vertical runs move sideways),
  which is why a sideways drag on a horizontal line used to do nothing.
- Collinear points are dropped before the handles are built, so one run is one corner.
- Dragging a connector end now shows a **drop preview**: a green dot marks the port it will
  glue to, a dashed line joins it to the cursor, and the tooltip names the target shape.
  Releasing with no target reports it instead of silently doing nothing.
- **Fixed dragging the line itself doing nothing**: the grab band sent `shape_id: null`
  (it read `data-route-handle` off an element that has `data-route-band`), so the engine
  rejected every request. Both handles now resolve the connector the same way.
- **Fixed an end dropped onto one shape landing on its neighbour**: the pointer was mapped
  through the viewBox as if it started at the origin, but the engine pads the view box by
  0.25in. The offset is now applied, so a release lands on the port under the cursor.
- **Fixed a re-glued end leaving the line behind**: `reglue` rewrote the glue rows and the
  Begin/End cells but not the hand-drawn polyline, so the picture kept the old corner. The
  route's end point now moves too, and keeps the run axis aligned.
- **Fixed the segment drag pulling the ends**: `move_segment` shifted the neighbouring
  corners as well, so a run that touched an end dragged that end with it, and a two-point
  line came back as a non-orthogonal three-point stub. Ends are now fixed, only the run
  under the cursor travels, and a straight line grows a proper jog first.
- A hand-drawn route of exactly two points now stays manual (`drawn_points` used to need
  more than two points, so straightening a connector handed it back to the router).
- The zoom toolbar moved out of the drawing into a dock row under it: floating over the
  page it could cover a connector handle near the bottom edge and swallow the click.
- **Fixed a connector drawn straight through a shape**: the router crashed in `assign()`
  (`StopIteration` on shapes that carry their own `Connection` rows), returned no routes,
  and every connector fell back to a two-point stub across the page. The fallback now uses
  the node's real anchors.
- **Connectors route around shapes, not through them.** The candidate search only nudged the
  join by a few tenths of an inch, so two ends on opposite sides of a box had no way around
  it. Routing now also tries lanes just outside every box, which is what actually gets the
  line around a shape. A matrix of all 26 single-end reglue combinations in `examples/demo.vsdx`
  went from 12 crossings to 0.
- **A re-glued end no longer keeps a hand-drawn route that cuts through a shape.** Hand-drawn
  geometry wins over the router, so dragging an end across the diagram parked the crossing
  permanently. `reglue` now drops that route and lets the router re-route it.
- **The drop marker now matches where the end lands** (what you see is what you get). The green
  marker was positioned through a second transform that mixed the viewBox origin into sheet
  coordinates, so it promised a port 0.25in away from the one the drop glued to. The panel
  also uses the engine's real `Connection` points instead of guessing four bbox midpoints,
  and the tooltip names the exact coordinate it will commit.
- **Alignment assist while dragging a connector run**: the run snaps to the edges and centre
  lines of the nearby shapes, a blue dashed guide shows the line it aligned to, and the tooltip
  says `[对齐]`. Hold Alt to drag free. Shape drags use the same guide code.
- **Zero-length connectors are marked, not drawn**: a connector whose two ends coincide was
  painted as a bare arrow head floating in mid-air with no line to grab. It is now drawn as a
  dashed marker with a warning, keeps a click target, and `set_route` refuses to create one.
- **Micro steps in a route are collapsed**: a router landing 0.017in beside its port left a step
  that reads as a kink at high zoom and gives the segment handles a useless extra run. Steps
  under 0.02in are removed without moving either glued end.
- Rendering now draws exactly `drawn_points()` — the polyline the panel shows — instead of the
  raw Geometry rows, so the picture and the handles can no longer disagree.
- New regression tests: 16 engine tests for `reglue` / `move_segment` / `_simplify` /
  `drawn_points` / degenerate connectors / route rendering, plus `tests/interactive.html` — a
  real-browser harness that drives the actual panel against the actual engine and asserts the
  connector gestures, including that the drop marker and the committed end agree.


## 1.20.0
- **Fixed the segment handles never appearing**: they were appended after `</svg>`, so the
  browser never rendered them. That is why dragging a connector did nothing.
- Every connector end now has a red square handle; dragging it re-glues that end to the
  nearest shape (`reglue`, which writes the page-level `<Connects>` row Visio actually uses).
- A **connect tool** in the toolbar: click a shape, then a second one, and a connector is
  created between them.


## 1.19.1
- Connector editing now works the way Visio does: every run of a selected connector gets a
  handle at its middle, and dragging it slides that run (horizontal runs move up/down,
  vertical runs move sideways). The two ends never move.
- Dragging a straight connector for the first time splits it into a detour so there is a
  corner to slide.
- The up/down/left/right buttons are gone; they were an invention of mine, not Visio.


## 1.19.0
- Connector routing can be edited by hand. Select a connector and the inspector shows a
  **走线** section: over / under / left / right, or auto. The polyline is written into the
  connector's `Geometry` section, and a hand-routed connector is no longer touched by the
  automatic router.
- A blue dot on the selected connector can be dragged to add a bend (`bend`), so the line
  can be shaped point by point.
- A detour that would fold back on itself is redirected to a sideways lane instead.


## 1.18.4
- Fixed the reset and close buttons of the floating window: a pointerdown on the title bar
  called `preventDefault()`, which swallowed the click that followed.
- The title bar is kept below the app chrome (y >= 48), and the left move handle is now a
  thin strip that appears on hover, so it no longer blocks the panel underneath.


## 1.18.3
- The floating canvas can no longer be dragged under the app chrome: the title bar always
  stays reachable, and a geometry saved on a larger screen is clamped when it opens.
- `Esc` closes the floating window, and a reset button (top right) puts it back on screen,
  so a stuck window is always recoverable.


## 1.18.2
- The floating canvas window can be moved from a dedicated handle on its left edge, not
  only by its title bar.
- The bottom-right launcher is draggable; its position is remembered, and a drag no longer
  toggles the window (only a click does).


## 1.18.1
- Dragging a shape **snaps to the other shapes**: left/right/top/bottom edges and centre
  lines within 0.35in, with red dashed guide lines showing which line it locked onto.
- With nothing to align to, the move falls back to a 0.25in grid (`Alt` turns that off).


## 1.18.0
- Guide arrows on the four sides of a selected shape. Clicking one **connects** to an
  aligned neighbour (`probe` finds it), or **duplicates** the shape in that direction and
  links the copy when nothing is aligned.
- `Delete` / `Backspace` deletes the selection without a dialog (undo covers it), `Esc`
  clears the selection; typing in a field still never triggers them.
- New engine actions `probe` and `duplicate`, also exposed to the `visio` tool.


## 1.17.0
- Connectors are laid out from Visio's **connection points**: `Section N="Connection"`
  rows when a shape defines them (X/Y plus the DirX/DirY normal), otherwise the four edge
  midpoints a plain 2-D shape gets by default.
- One connection point carries at most one connector (`anchor-shared`), a line leaves and
  enters along the port normal (`dir-mismatch`), and a decision's branches spread over
  different points, preferring the side opposite its entry (`branch-ports`).


## 1.16.3
- Connectors are laid out from the **relationship graph**, not drawn straight from the
  stored cells: `engine/route_grammar.py` builds nodes/edges, gives every connector end its
  own side, and routes orthogonally around obstacles.
- The same module **checks the grammar** (axis-aligned, on-boundary, no crossing, no shared
  port, decisions spread their branches over distinct sides) and reports violations instead
  of shipping a broken picture.


## 1.16.2
- Connectors attach to the **middle of the facing side** and route at right angles, so a line
  never stops short of a shape, dives into it at an angle, or leaves a dangling stub.


## 1.16.1
- Dynamic connectors are drawn with **right-angle routing**, the way Visio shows them,
  instead of the straight diagonal stored in the file.
- `validate` also reports connectors that **run through an unrelated shape** — before, it
  only checked that Connect rows existed, so a visibly broken page could still pass.


## 1.15.3
- The inspector has an **occlusion** switch for the text block (`TextBkgnd`): on = an opaque
  white block behind the text, so lines underneath are hidden.


## 1.15.1
- Dragging a connector label moves only the text block (`TxtPinX/TxtPinY`); the line keeps
  its endpoints.
- Connector labels resolve their colour like any other text (Character runs / style / theme)
  instead of a hardcoded grey.


## 1.15.0
- Connectors move by their endpoints: dragging a connector (or its label) no longer
  rewrites Width/Height, which used to collapse the line.
- Editing text keeps the Character runs, so per-line colours survive a text edit.
- LinePattern 0 means no outline; connectors are drawn behind shapes so labels stay readable.
- `tests/make_uicheck.mjs`: renders the inspector in a real browser and measures the boxes.


## 1.14.4
- The text box spans the full inspector width (it was sized by the browser's default `cols`),
  and its height dropped to 74px (3 rows), still resizable.


## 1.14.3
- The panel footer shows the client build (`v1.14.3`), so a stale bundle is visible at a glance.


## 1.14.2
- Geometry fields share one 4-column grid: no field can grow wider than its neighbours.
- The text box is 104px tall (was 64px) and resizable.


## 1.14.1
- Geometry is kept inside the page: drag clamps to the page box, and typing X/Y/W/H clamps too.
- The inspector shows a red "outside the page" warning with a one-click "bring back" action.


## 1.14.0
- `stencil_info`: name, prompt, keywords, size, shape count and sample text per master.
- `stencil_sheet`: PNG contact sheet of every master in a `.vssx`/`.vstx`.
- `snapshot`: renders every page to PNG **through the same SVG the panel shows**
  (`engine/svg_raster.py`), so exports and preview can no longer drift.
- `capabilities`: machine-readable list of actions, kinds and notes.
- `examples/basic-shapes.vssx` + `tests/make_vssx.py` fixture builder.


## 1.13.2
- Drag: `pointercancel` / window `blur` end the drag, so a release outside the window no
  longer leaves a shape at 85% opacity with a stale selection box.
- Selection survives the post-drop refresh (`render` with `selected` instead of `svg`).
- Polling pauses while the right pane has focus, so typing is never overwritten.
- SVG root and page container no longer clip: a shape dragged past the page edge stays visible.


## 1.12.0
- Relationship audit (`validate`): empty connectors, dangling ids, floating endpoints,
  zero-size shapes, connector labels.
- Text: per-run colours, `TxtWidth` soft wrap, centred blocks, optional `TextBkgnd` fill.
- Shape fill translucency (`FillForegndTrans`) honoured.
- Connectors: real line colour/weight, begin+end arrow markers.
- Engine hot-restart when `engine/*.py` changes.

## 1.10.0
- Master outline fallback when a master instance carries broken local geometry.

## 1.8.0
- 16 built-in kinds, `.vssx` stencil import, floating canvas, zoom/pan, undo/redo.

## 1.0.0
- First working panel: file browser, SVG preview, text/cell editing, create/new.
