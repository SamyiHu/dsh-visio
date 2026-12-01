// Build a live panel page (real React, real DOM) so a browser can drive it.
// Used for visual checks of the onboarding tour; not part of npm test.
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const OUT = join(HERE, '_out')
mkdirSync(OUT, { recursive: true })

const html = `<!doctype html><meta charset="utf-8">
<title>visio panel (live)</title>
<style>

  /* DSH light-theme tokens (values read from dsh-client-ui-theme/design-platform.css),
     so the harness paints like the real sidebar instead of falling back to white. */
  :root{
    --dsw-alias-bg-base:#fff; --dsw-alias-bg-layer-1:#fff; --dsw-alias-bg-layer-2:#fff;
    --dsw-alias-bg-overlay:#e9ecf2; --dsw-alias-border-l1:rgba(0,0,0,.04); --dsw-alias-border-l2:rgba(0,0,0,.1);
    --dsw-alias-label-primary:#0f1115; --dsw-alias-label-secondary:#61666b;
    --dsw-alias-brand-primary:#0f1115; --dsw-alias-link:#4176e6;
    --dsw-alias-state-error-primary:#ec1313; --dsw-alias-state-success-primary:#22c55e;
  }
  html,body{margin:0;height:100%;background:#eef0f4;font-family:"Segoe UI",system-ui,sans-serif}
  #root{display:flex;width:960px;height:780px;margin:20px;background:#fff;
    box-shadow:0 12px 40px rgba(0,0,0,.16);overflow:hidden}
</style>
<div id="root"></div>
<div id="overlay"></div>
<script src="/tests/vendor/react.production.min.js"></script>
<script src="/tests/vendor/react-dom.production.min.js"></script>
<script>
  window.__ModuleLoader__ = { load(module) { window.__visioModule = module } }
  const json = (body) => Promise.resolve({ ok: true, status: 200, json: async () => body })
  window.fetch = (url, opts) => {
    const body = opts && opts.body ? JSON.parse(opts.body) : {}
    if (String(url).includes('/config')) {
      return json({ ok: true, defaultFolder: 'C:\\\\Users\\\\demo\\\\Documents\\\\visio-demo',
        workspace: 'C:\\\\Users\\\\demo\\\\Documents\\\\visio-demo',
        folderOk: true, python: 'python', pythonOk: true, engine: 'visio_bridge/1.24.2' })
    }
    if (String(url).includes('/agent')) return json({ ok: true, enabled: true })
    if (String(url).includes('/op')) {
      const dir = body.dir || 'C:\\\\Users\\\\demo\\\\Documents\\\\visio-demo'
      if (body.action === 'list') {
        return json({ ok: true, dir, files: [
          { name: 'agent-flow.vsdx', path: dir + '\\\\agent-flow.vsdx', size: 2048 },
          { name: 'ref-arch.vsdx', path: dir + '\\\\ref-arch.vsdx', size: 4096 },
        ] })
      }
      if (body.action === 'open' || body.action === 'render') {
        const path = String(body.path || dir + '\\\\agent-flow.vsdx')
        const name = path.split(/[\\\\/]/).pop()
        return json({ ok: true, path, name, folder: dir, page: 1, pageCount: 1,
          pageName: 'Page-1', pageSize: { w: 8.5, h: 5.5 }, pages: [{ index: 1, name: 'Page-1' }],
          shapes: [], masters: [], mtime: 1, canUndo: false, canRedo: false,
          svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8.5 5.5"><rect x="0" y="0" width="8.5" height="5.5" fill="#ffffff"/></svg>' })
      }
      return json({ ok: true })
    }
    return json({ ok: true })
  }
</script>
<script src="/client.js"></script>
<script>
  const React = window.React
  const ReactDOM = window.ReactDOM
  const slots = []
  let dictionaries = {}
  const ctx = {
    effect(fn) { const dispose = fn(); return typeof dispose === 'function' ? dispose : () => {} },
    get: () => undefined,
    inject: () => {},
    logger: () => ({ warn: () => {} }),
    locale: {
      register(ns, dict) { dictionaries = dict; return () => {} },
      bind() {
        return (key, params) => String((dictionaries.zh || {})[key] ?? key)
          .replace(/\\{(\\w+)\\}/g, (_m, name) => String((params || {})[name] ?? ''))
      },
    },
    slots: { inject: (_name, cb) => cb(), register(spec, component) { slots.push({ spec, component }); return () => {} } },
  }
  window.__visioModule.factory((id) => (id === 'react' ? React : null)).apply(ctx)
  const panel = slots.find((entry) => entry.spec.name === 'main').component
  const t = ctx.locale.bind('dsh-visio')
  window.__t = t
  ReactDOM.createRoot(document.getElementById('root')).render(
    React.createElement(panel, { t, pickFolder: async () => null }),
  )
  const overlay = slots.find((entry) => entry.spec.name === 'shell.overlay').component
  if (overlay) {
    ReactDOM.createRoot(document.getElementById('overlay')).render(
      React.createElement(overlay, { t, pickFolder: async () => null }),
    )
  }
</script>`

writeFileSync(join(OUT, 'live-panel.html'), html)
console.log('wrote', join(OUT, 'live-panel.html'))
