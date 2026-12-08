# 架构与维护手册

面向改这个插件的人（包括三个月后的自己）。先读这一页，再动代码。

## 三层结构

```
浏览器（client.js）              宿主（index.js + lib/）                  引擎（engine/*.py）
面板 / 浮窗 / 检查器   ──HTTP──▶  路由 → 路径守卫 → 桥进程池   ──stdin/stdout──▶  visio_bridge.py
                       ◀──JSON──                        ◀──JSON 行──
```

一次编辑的完整路径：

1. 面板 `postJson('/dsh-visio/op', { action, path, ... })`
2. `lib/http.js#route` 校验同源、方法、体积
3. `lib/paths.js#guardRequest` 解析相对路径，拒绝写到面板没打开过的目录
4. `lib/bridge.js#runBridge` 把请求发给常驻的 `visio_bridge.py --serve`（每个解释器一个子进程，串行）
5. 引擎 `ACTIONS[action]` → 读写 .vsdx → 就地保存（含 .bak）→ 回一个 `state`
6. `rememberPaths` 记住这次成功到达的目录，面板拿 `state` 重绘

Agent 侧走同一套 handler：`lib/agent-tool.js` 用 `buildHandlers` 注册 `visio` 工具，工具名到 action 的映射就是那张表。

## 不变量（改代码前先确认）

| 不变量 | 由谁保证 |
|---|---|
| 面板预览与 PNG 是同一张 SVG | `visio_bridge` 只把 `to_svg()` 交给栅格器；`tests/test_svg_raster.py` 检查元素覆盖与像素 |
| schema 里的 action 枚举 = 实现表 = 引擎能处理的动作 | `lib/actions.js` 的 key 生成枚举；`npm run check` 核对每个 handler 调用的动作都存在于引擎 `ACTIONS` |
| 任何写操作都经过路径守卫 | `guardRequest` 检查 `path` / `dir` / `out` 三处；`list` 只有面板带 `grant: true` 才扩大写面；新增写文件的 action 必须同时加进 `MUTATING` |
| 失败必须是工具失败 | handler 抛异常 → `execute` 抛异常；绝不返回"看起来成功"的文本 |
| 中英文案键集一致、UI 里没有硬编码中文 | `tests/test_client_contract.mjs` |
| 版本号一致 | `package.json#version` == `client.js#CLIENT_BUILD`，`npm run check` + 契约测试都查 |
| 改了引擎立刻生效 | 桥进程池按 `engine/*.py`、`engine/*.json` 的 mtime+size 指纹重启，新增文件自动纳入 |
| 发布包自洽 | `package.json#files` 必须覆盖运行时加载的文件（`npm run check` 检查） |

## 预览是怎么画出来的

`Vsdx.to_svg()` 是唯一图源（面板、PNG、快照都吃它），顺序是：

1. 遍历页面形状（含编组成员，`depth > 0` 不再跳过）；
2. 每个形状取自己的 `Geometry`；没有就用 `_master_geometry()` 读模具部件的几何（`Rel*` 行按模具宽高换算，`Ellipse` 行单独成椭圆），按实例框缩放并处理 `FlipX/FlipY`；
3. 有旋转编组时，把上级编组的旋转合成为一个 `matrix(...)` 包在形状外（支持嵌套）；
4. 文字按 `TxtWidth` 软换行、按形状框居中，逐行发 `<text>`；
5. 连接线单独一遍：几何点来自 `drawn_points()`，端点箭头由 `<marker>` 提供。

渲染管线的回归由三个测试把守：`test_svg_raster.py`（PNG 与 SVG 同源）、`test_master_geometry.py`（母版实例）、`test_group_render.py`（编组成员与旋转）。

## 两个 bundle 行

`cordis.patch.yml` 插入两行：`local-visio`（面板）和 `local-visio-tools`（`dsh-visio/tools`，四个工具）。DSH 的插件页按行显示组件，所以工具和面板在管理面板里是分开的两项。

两行之间没有引用关系，只共享 `lib/agent-tool.js` 这一个模块实例：

- `agentLinked()` 告诉面板工具是否真的注册上了（面板据此显示「已连接 / 独立模式」）；
- `notifyAgentToggle(enabled)` 是面板开关 → 工具行的单向通知，工具行收到后同步注册/注销。

面板行不再自己注册任何工具；`tools/index.js` 只做注册，动作表仍在 `lib/actions.js`。

## Agent 工具的分组

42 个动作按域拆成 **4 个工具**，分组表在 `lib/agent-tool.js#TOOL_GROUPS`，每个动作做什么见 [TOOLS.md](TOOLS.md)：

| 工具 | 面向 | 动作数 |
|---|---|---|
| `visio_view` | 看 / 查 / 审 | 13 |
| `visio_draw` | 画 / 改 | 17 |
| `visio_connect` | 连线 | 9 |
| `visio_export` | 导出 | 3 |

每个工具的 `action` 枚举由组内动作生成，参数表只带这组真正读到的参数（`lib/schema.js#toolParameters` 从 handler 源码里解析）。`npm run check` 校验"每个动作恰好属于一个工具"，Host 契约测试校验"每个工具只放行自己的动作"。

## 常见改动怎么做

**加一个 Agent action**

1. `lib/actions.js` 加 handler（返回 `{ text }`）；
2. 需要新参数就加到 `lib/schema.js#TOOL_PARAMS`（schema 是 `additionalProperties:false`，没声明的参数进不来）；
3. `engine/visio_bridge.py` 写 `action_xxx(req)`，登记到 `ACTIONS`（按域分组）；
4. 在 `tests/test_tool_integration.mjs` 加一条真实往返；
5. `npm run check && npm test`。

**加面板文案 / 控件**

1. 两个字典 `zh` / `en` 各加同名键（键集必须对齐）；
2. 组件里用 `t('key')`，不要写字面量；
3. 样式加到 `CSS_REFRESH`（最后一层，覆盖前面的）。

**调面板样式**：样式表按 `CSS → CSS_POLISH → CSS_FLOAT → CSS_REFRESH` 叠加，后者胜。规则"不起作用"通常是前面某层的选择器更具体，不是漏写。

**改引擎行为**：`engine/vsdx_core.py` 是文档模型与渲染，`engine/visio_bridge.py` 是协议与参数校验。前者不谈 HTTP，后者不碰 XML 细节。

## 目录

| 路径 | 职责 |
|---|---|
| `index.js` | 装配：配置、路由、agent 工具开关、生命周期 |
| `lib/bridge.js` | 子进程池、指纹、超时、一次性回退 |
| `lib/paths.js` | `defaultFolder`、`PathStops`、`guardRequest`、`rememberPaths` |
| `lib/http.js` | `json` / `route` / `sameOrigin` / `readBody` |
| `lib/schema.js` | `TOOL_PARAMS`、`ACTION_HELP`、`toolParameters` |
| `lib/actions.js` | 42 个 action handler |
| `lib/format.js` | `formatState`：state → 模型可读文本 |
| `lib/agent-tool.js` | 四个分组工具（`visio_view/draw/connect/export`）+ `~/.dsh/visio-agent.json` |
| `client.js` | 面板、浮窗、检查器、i18n、样式（单文件，见下方约束） |
| `engine/vsdx_core.py` | OPC/XML 读写、几何、SVG 渲染（面板与 PNG 的唯一图源） |
| `engine/svg_raster.py` | 把上面那张 SVG 画成 PNG（transform/marker/虚线/CJK 字体回退） |
| `engine/visio_bridge.py` | JSON 行协议、参数校验、action 表 |
| `scripts/check.mjs` | 零依赖结构检查 |

## 视觉规范（面板）

面板样式是四层叠加：`CSS → CSS_POLISH → CSS_FLOAT → CSS_REFRESH`。**不要在新代码里写裸数值**，用 `CSS_REFRESH` 顶部的一组 token：

| Token | 值 | 用在哪 |
|---|---|---|
| `--dshv-radius-sm/md/lg` | 6 / 8 / 12px | 按钮输入框 / 卡片内块 / 卡片弹窗 |
| `--dshv-font-xs/sm/md/lg` | 10.5 / 11.5 / 12.5 / 14px | 小标题 / 正文控件 / 强调 / 面板标题 |
| `--dshv-control-h` | 28px | 按钮、输入框、开关、标签统一高度 |
| `--dshv-shadow-1/2` | 2px / 32px 柔和阴影 | 浮起控件 / 卡片与弹窗 |
| `--dshv-accent` | `--dsw-alias-link`（DeepSeek 蓝 #4176E6） | 所有"蓝色"强调；**不要用 `brand-primary`**（它是中性近黑） |

强调色、主按钮文字（`--dsw-alias-label-on-color`）、焦点圈（统一 2px accent）都在同一处定义；新增控件先查 token，不够用再加，别写 `#fff`/`12px` 这类散值。

### 宿主主题隔离（重要）

DSH 的浅色主题会把 `--dsw-alias-border-l1/l2` 压到约 4% 透明度、`--dsw-alias-bg-layer-2` 压成近白、
`--dsw-alias-brand-primary` 变成中性近黑。**直接读这些 token，嵌入面板就会"被洗白"**（分栏线消失、主按钮变黑块）。

所以 `.dshv-root` **只继承三样**，其余全部本地派生：

| 继承 | 派生（`color-mix`） |
|---|---|
| `--dshv-paper` ← `--dsw-alias-bg-base` | `--dshv-border` = ink 14% + surface |
| `--dshv-surface` ← `--dsw-alias-bg-layer-1` | `--dshv-border-strong` = ink 24% + surface |
| `--dshv-ink` ← `--dsw-alias-label-primary` | `--dshv-surface-2` = ink 6.5% + surface |
| | `--dshv-sidebar` = ink 3.5% + surface |
| | `--dshv-ink-2/3` = ink 68% / 46% + paper |

配套约定：

- 主按钮与选中的文件行用 **`--dshv-accent`**（DeepSeek 蓝），不再用 `brand-primary`；
- 状态栏右侧留 46px 内边距，避开 DSH 自己的右下角浮标；
- `tests/test_client_contract.mjs` 有一条守卫：`client.js` 里再出现 `var(--dsw-alias-border-*)` / 
  `bg-layer-2` / `label-secondary` / `brand-primary` 就报错。

## 开发与测试

```bash
npm run check                        # 1 秒：JS 语法、py_compile、handler↔引擎对账、CLIENT_BUILD==版本、files[] 覆盖
npm test                             # 全量：引擎用例 + 工具端到端 + Host 契约 + 面板渲染 + 客户端契约
npm run e2e                          # 真 Host + 真引擎跑一遍（--selftest 自检）

python tests/test_engine.py          # 只跑引擎
node tests/test_host_contract.mjs    # 只跑 Host 契约
node tests/make_uicheck.mjs          # 生成右栏布局页，可在真浏览器里量尺寸
```

发布包包含 `tests/`，装到 `node_modules` 之后也能直接跑。

## 测试地图

| 测试 | 管什么 |
|---|---|
| `tests/test_engine.py` | 引擎：编辑、连线、撤销、导出、快照、颜色注入防护（40 例） |
| `tests/test_svg_raster.py` | PNG ↔ 面板同源：元素覆盖、旋转、虚线、箭头、尺寸 |
| `tests/test_tool_integration.mjs` | 用真实引擎跑工具端到端 |
| `tests/test_host_contract.mjs` | schema ↔ handler ↔ 引擎动作、路径守卫、指纹、真实桥往返 |
| `tests/test_user_scenarios.mjs` | 真实 HTTP + 真实引擎跑一遍用户操作：建图→连线→导出→撤销，Agent 工具链，以及粘贴乱字符、覆盖、导出到新目录这类真实场景 |
| `tests/test_client_render.mjs` | 无头渲染面板/检查器/弹窗（含新手指引卡与 `?` 按钮） |
| `tests/test_client_contract.mjs` | i18n 键对齐、无硬编码中文、无调试残留、版本一致 |
| `scripts/check.mjs` | 语法、py_compile、动作对账、发布清单覆盖 |

## 已知约束

- **`client.js` 不能拆文件**：宿主用 `window.__ModuleLoader__` 直接加载它，没有打包器，相对 `import` 不生效。可读性靠分区注释 + 把重复逻辑收敛成帮助函数（例如 `store`、`apiPath`、`fmtInches`）。
- **渲染测试是替身 React**：`useState` 会调用惰性初始化函数，状态按 hook 顺序 seed；在组件里新增 `useState` 会影响这个顺序。
- **路径守卫只防面板/agent 的写**，不防用户自己在文件管理器里改文件；预览靠 mtime 检测外部改动。

## CI

- `ci.yml`：push/PR 在 Linux + Windows 双矩阵跑 `npm run check`、引擎用例、客户端契约、Host 契约，通过后产出整包 zip 附件。
- `release.yml`：打 `v*` tag 自动发 Release；**tag 与 `package.json` 版本不一致直接失败**。
