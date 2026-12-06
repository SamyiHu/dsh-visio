# dsh-visio

[![CI](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml/badge.svg)](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml)
![status](https://img.shields.io/badge/status-beta-yellow)
![license](https://img.shields.io/badge/license-MIT-blue)

A native **Visio (.vsdx) viewer and editor for the DeepSeek Harness (DSH) Web UI** — live preview,
shape editing, plus four agent tools (`visio_view` / `visio_draw` / `visio_connect` / `visio_export`).

Reading, rendering and editing `.vsdx` uses the Python standard library only: **no Visio install and
no Office dependency**. Only PNG export, `snapshot` and stencil previews need
[Pillow](https://pillow.readthedocs.io/).

English · [简体中文](README.md)

## ⚠️ Beta · back up your files first

> The plugin **writes to the drawing file** you open. Every save leaves a `.bak` beside it (the
> last 20 are kept), but that does not cover editing the same file in Visio, a crash or power loss,
> or a cloud-sync conflict; **any file damage or data loss caused by using this plugin is at your
> own risk** (see the MIT licence). Copy important drawings before opening them here.

## Screenshots

| Panel: drawing + inspector | Tabs: two drawings side by side |
|---|---|
| ![panel](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-panel.png) | ![tabs](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-tabs.png) |

| Floating canvas (right-hand orb) | First run: the four-step guide |
|---|---|
| ![float](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-float.png) | ![guide](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-empty.png) |

## Showcase

| [Global order fulfilment](https://github.com/SamyiHu/dsh-visio/blob/master/examples/showcase/showcase-1-global-fulfilment.vsdx)<br>4 swimlanes / 15 nodes / 3 gates / 3 rework loops | [Platform architecture](https://github.com/SamyiHu/dsh-visio/blob/master/examples/showcase/showcase-2-platform-architecture.vsdx)<br>Edge / service / data layers plus external systems |
|---|---|
| ![global fulfilment](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/examples/showcase/showcase-1-global-fulfilment.png) | ![platform architecture](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/examples/showcase/showcase-2-platform-architecture.png) |

## Features

- **Live preview** – renders the `.vsdx` page to SVG after every edit, including solid/gradient/hatch fills, shadows, and true rounded corners (`roundrect` / `terminator`).
- **Edit in place** – move / resize / rotate, text, preset colour swatches, line styles, shape data; top-left canvas tool rail (`Select` / `Link` / `Line` / `Hand`), right-drag to pan, Ctrl+wheel to zoom.
- **Shape library & identification** – 16 built-in vector shapes (real ShapeSheet geometry, identical in Visio) plus `.vssx` / `.vstx` stencil import; three-tab sidebar (`Shapes` / `Drawings` / `Pages`) with shape filtering, bidirectional hover highlight, and a `#IDs` canvas badge toggle.
- **Smart connectors** – switch between right-angle and straight styles; re-gluing ends avoids crossing shapes (including the glued boxes themselves), aligns to rotated shape ports, keeps free endpoints orthogonal, and shows a live dashed preview when dragging segment handles.
- **Relationship audit** – `validate` finds empty links, dangling ids, floating endpoints and
  zero-size shapes.
- **Multi-page, multi-tab, floating canvas, undo/redo** and external-change detection.
- **Agent tools** – the same operations split into four domain tools; see [docs/TOOLS.md](https://github.com/SamyiHu/dsh-visio/blob/master/docs/TOOLS.md).

## Install

**From the plugin market (recommended):** open Settings → Plugins in DSH, search `dsh-visio`,
install. Or:

```bash
dsh plugin --profile desktop add dsh-visio
```

npm package: <https://www.npmjs.com/package/dsh-visio> (see the npm page for `latest`).

To see it under **Plugins → Discover**, add the community index source first:

```
Settings → Plugins → Discover → Index sources
https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json
```

GitHub source still works as a fallback: `dsh plugin --profile desktop add github:SamyiHu/dsh-visio`

**Local development:** add `"dsh-visio": "link:/absolute/path/to/dsh-visio"` to the profile
`package.json`, run `pnpm install`, then reload the app. The bundle patch `cordis.patch.yml`
inserts the plugin automatically.

Requires Python 3.9+ on `PATH` (or set `pythonPath` in the plugin config / `DSH_VISIO_PYTHON`).
PNG export / snapshots / stencil previews additionally need Pillow for that interpreter:
`python -m pip install Pillow`. Full configuration and version requirements:
[docs/CONFIGURATION.md](https://github.com/SamyiHu/dsh-visio/blob/master/docs/CONFIGURATION.md).

## Five-minute tour

The first time you open the panel, the empty canvas carries a four-step card; the **?** button in
the header reopens it at any time.

1. **Pick a folder** — the panel follows the workspace by default, or type a path / click … to switch. It may only write inside folders you opened or followed.
2. **Open or create** — open a `.vsdx` from the Drawings tab or click **New** in the header. Saves write back in place and leave a `<name>.bak-<timestamp>` beside it.
3. **Edit on the canvas** — add shapes on the left (search or hover in the Shapes list to highlight on canvas, or toggle `#IDs` at the bottom), style text/colours/routing in the inspector, drag green edge dots to connect, right-drag to pan, Ctrl+wheel to zoom, and use Ctrl+Z / Ctrl+Y / Ctrl+D / Delete as usual.
4. **Let the agent draw** — ask for "a login flow diagram"; the model calls the same `visio` tool.
   The **Agent** switch in the header takes that permission away at any time.

Illustrated walkthrough with real screenshots and FAQ: [docs/GETTING-STARTED.md](https://github.com/SamyiHu/dsh-visio/blob/master/docs/GETTING-STARTED.md).

## The two rows in the plugin page

Settings → Plugins → dsh-visio lists **two components**:

| Component | What it is |
|---|---|
| `Visio 图纸` (local-visio) | The panel: canvas, inspector, tabs, floating orb, `/dsh-visio/*` routes |
| **Visio tools** (`dsh-visio/tools`) | The four grouped tools `visio_view` / `visio_draw` / `visio_connect` / `visio_export` |

Both rows share one switch: the Agent toggle in the panel header writes `~/.dsh/visio-agent.json`
and the tools row, subscribing to the same bus, registers or unregisters immediately.

## Documentation index

| I want to… | Document |
|---|---|
| Draw my first diagram in ten minutes | [Getting started](https://github.com/SamyiHu/dsh-visio/blob/master/docs/GETTING-STARTED.md) |
| Look up what the 42 agent actions do | [Tools and actions](https://github.com/SamyiHu/dsh-visio/blob/master/docs/TOOLS.md) |
| Check config keys, runtime and host versions | [Configuration](https://github.com/SamyiHu/dsh-visio/blob/master/docs/CONFIGURATION.md) |
| Understand the internals, add an action, run tests | [Architecture](https://github.com/SamyiHu/dsh-visio/blob/master/docs/ARCHITECTURE.md) |
| Move to another machine or DSH profile | [Migration](https://github.com/SamyiHu/dsh-visio/blob/master/docs/MIGRATION.md) |
| See what changed in each version | [CHANGELOG](https://github.com/SamyiHu/dsh-visio/blob/master/CHANGELOG.md) |

## Limitations

- **The preview is an SVG approximation**: embedded pictures, gradients, shadows, vertical text and
  hatch patterns render, but approximately — the remaining gaps are listed in `previewGaps` and
  surfaced as a chip in the panel; text metrics are real, line spacing and word-breaking are not
  Visio's.
- **Saves take an advisory lock**: a `*.dsh-visio.lock` file appears beside the drawing while it is
  written and expires after 120s, so two DSH windows or agents cannot clobber each other — Visio
  does not honour it, so do not edit the same file there. `.vsdm` macros never run but a digital
  signature is invalidated.
- **Writes go through the path guard**: only folders opened in the panel, and `export` must be
  `.svg` / `.png` and must not point at the drawing itself.

## Licence

MIT — see [LICENSE](LICENSE). No third-party fixtures are bundled; tests build their own documents.
