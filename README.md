# dsh-visio

[![CI](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml/badge.svg)](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml)

**在 DeepSeek Harness（DSH）Web 界面里直接看和改 Visio 图纸（.vsdx）的插件**：实时预览、形状编辑，外加一个给 Agent 用的 `visio` 工具。

引擎主体（.vsdx 读写、渲染、编辑）只用 Python 标准库，**不需要装 Visio，也不依赖 Office**；PNG 导出、`snapshot` 快照和模具预览图额外需要 [Pillow](https://pillow.readthedocs.io/)（`engine/svg_raster.py`）。

[English](README.en.md) · 简体中文

![status](https://img.shields.io/badge/status-beta-yellow)
![license](https://img.shields.io/badge/license-MIT-blue)
![engine](https://img.shields.io/badge/engine-python--stdlib--%2B--Pillow--for--PNG-green)

## 截图

| 面板 | 选中形状（可编辑） |
|---|---|
| ![面板](docs/panel-showcase.png) | ![编辑形状](docs/editor-shape.png) |

选中连接线后，可调起点/终点方向与线型：

![编辑连接线](docs/editor-connector.png)

## 展示案例

| 案例 | 内容 | 语言 |
|---|---|---|
| [全球订单履约](examples/showcase/showcase-1-global-fulfilment.vsdx) | 4 泳道 / 15 节点 / 3 决策门 / 3 条退回线 | 中 · 英 · 日 |
| [平台逻辑架构](examples/showcase/showcase-2-platform-architecture.vsdx) | 接入/服务/数据三层容器 + 外部系统 | 中 · 英 · 俄 |

![全球订单履约](examples/showcase/showcase-1-global-fulfilment.png)

![平台逻辑架构](examples/showcase/showcase-2-platform-architecture.png)

## 功能

- **实时预览**：面板把 `.vsdx` 页面渲染成 SVG，每次改动后立即重绘。
- **就地编辑**：移动/缩放、文字、填充、线条、逐行文字颜色、形状数据。
- **形状库**：内置 16 种图形（流程、判定、起止……），支持导入 `.vssx` / `.vstx` 模具；内置图形写成 ShapeSheet 几何行（`RelMoveTo`/`RelLineTo` + `Rounding` 单元格），不是预览层画的线，所以 Visio 里打开也是同一个轮廓。
- **连接线**：新增、加标签、删除；线自己的颜色/线宽/箭头都保留，标签从 1-D 形状的文字里读。
- **关系检查**：`validate` 能找出空连接（没有 `Connect` 行的线）、悬空 ID、漂移端点、零尺寸形状。
- **多页、缩放、平移、网格、撤销/重做**，以及文件被外部修改时的自动检测。
- **Agent 工具**：同一套能力以 `visio` 工具暴露给模型，含模具发现（`stencil_info`、`stencil_sheet`）、整图快照（`snapshot`）和自描述的 `capabilities`。

## 五分钟上手

> 图文版新手教程：[docs/GETTING-STARTED.md](docs/GETTING-STARTED.md)（10 分钟，含真实面板截图与常见问题）。

第一次打开面板，空画布上会有一张四步指引卡；点标题栏的 **?** 可以随时重新打开（「不再显示」只关掉这张卡，不影响功能）。

1. **选文件夹** — 面板默认**跟随 Agent 的工作目录**，左侧直接列出里面的 `.vsdx`（换目录点「…」）。面板只允许写入你打开过 / 跟随过的目录，这是路径守卫的边界。
2. **打开或新建** — 点一个文件打开，或「新建」一张空白图纸；保存直接写回原文件，并在旁边留 `<文件名>.bak-<时间戳>`。
3. **直接改图** — 点选形状改文字、位置、填充；拖图形边上的圆点拉出连线；空格 + 拖动平移，滚轮缩放，Ctrl+Z / Ctrl+D / Delete 照常。
4. **让 Agent 画** — 直接说「画一张登录流程图」，模型调用的是同一个 `visio` 工具；标题栏的 **Agent** 开关可以随时收回这个权限（面板编辑不受影响）。

## 插件页里的两个组件

设置 → 插件 → dsh-visio 会列出**两个组件**（和串口插件一样）：

| 组件 | 内容 |
|---|---|
| `Visio 图纸`（local-visio） | 面板：画布、属性检查器、标签、悬浮球、`/dsh-visio/*` 路由 |
| `dsh-visio/tools`（local-visio-tools） | 四个分组工具 `visio_view` / `visio_draw` / `visio_connect` / `visio_export` |

两行共享同一个开关：面板头部的 Agent 开关写 `~/.dsh/visio-agent.json`，工具行订阅同一个事件总线，立刻注册/注销工具。

## 安装

**从插件市场安装（推荐）**：DSH 里打开 Settings → Plugins，搜 `dsh-visio` 点安装；或命令行：

```bash
dsh plugin --profile desktop add dsh-visio
```

npm 包：<https://www.npmjs.com/package/dsh-visio>（`latest` = 1.24.1）。

想在 **Plugins → Discover / 插件市场** 里看到它，需要先给 DSH 加一个索引源：

```
Settings → Plugins → Discover → Index sources
https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json
```

GitHub 源仍可直装（备用）：

```bash
dsh plugin --profile desktop add github:SamyiHu/dsh-visio
```

**本地开发**：在 profile 的 `package.json` 里加 `"dsh-visio": "link:/absolute/path/to/dsh-visio"`，执行 `pnpm install`，再重载应用。插件自带 `cordis.patch.yml`，会自动插入。

需要 `PATH` 里有 Python 3.9+（或在插件配置里设 `pythonPath`，或设环境变量 `DSH_VISIO_PYTHON`）；若要用 PNG 导出 / 快照 / 模具预览，还需为该解释器安装 Pillow：`python -m pip install Pillow`。

## 使用

- 侧栏 → **Visio 图纸** 打开面板；右下角的悬浮球（悬停展开成胶囊）把同一块面板放进可拖动的独立窗口。
- **多开像 VS Code 一样用标签**：点左侧文件列表里的 `.vsdx` 就多开一个标签，标签上可切换、`×` 关闭，状态会记住；侧栏和浮窗各有自己的标签，所以可以「侧栏看一张、浮窗看另一张」做对比。
- 选目录 → 点一个 `.vsdx`：左边树列页面和形状，右边改选中形状的属性。
- Agent 侧直接说需求即可。41 个动作按域拆成 **4 个工具**（和串口插件的 `uart_serial` / `uart_view` 一样分开显示）：`visio_view`（看/查/审）、`visio_draw`（画/改）、`visio_connect`（连线）、`visio_export`（导出）。每个动作：
  `open`、`text`、`get_shape`、`list`、`create`、`add_shape`、`add_freeform`、`move`、`align`、`swimlane`、
  `set_text`、`set_cell`、`set_prop`、`delete`、`duplicate`、`validate`、`audit_full`、
  `connect`、`connect_styled`、`probe`、`route_style`、`set_route`、`bend`、`clear_route`、
  `move_endpoint`、`set_end_direction`、`add_anchor`、`kinds`、`guide`、`shape_list`、`shape_save`、
  `stencils`、`stencil_info`、`stencil_sheet`、`stencil_add`、`snapshot`、`capabilities`、
  `undo`、`redo`、`normalize`、`export`。
  `examples/basic-shapes.vssx` 是测试用的三母版模具。

  工具 schema 的 `action` 枚举由实现表自动生成：**广告了就一定有实现，有实现就一定广告**；
  参数表与 handler 读取的参数由测试互相对齐（`tests/test_host_contract.mjs`）。任何失败都以
  **工具报错**返回，不再伪装成成功文本。

## 配置

| 键 | 默认值 | 含义 |
|---|---|---|
| `pythonPath` | `python` | 引擎使用的解释器 |
| `defaultFolder` | 工作目录 | 文件浏览器起始目录；不设时面板跟随 Agent 的工作目录（面板标题栏「✓ 跟随 Agent 目录」可切换为手动） |
| `agentTool` | `true` | 是否把 `visio` 工具注册给 Agent；面板头部的 Agent 开关可随时运行时切换（记忆在 `~/.dsh/visio-agent.json`），设为 `false` 则默认关闭 |

## 兼容性

| 组件 | 要求 | 说明 |
|---|---|---|
| Node.js | **≥ 18** | 宿主半 `index.js` 用 ESM + `node:` 前缀导入 + `import.meta.url`；CI 在 Node 20 上跑 |
| Python | **≥ 3.9** | 引擎解释器，默认 Windows 用 `python`、其他系统用 `python3`；可用 `pythonPath` / `DSH_VISIO_PYTHON` 指定。CI 在 3.12 上跑 |
| Pillow | 可选 | 仅 PNG 导出、`snapshot`、模具预览需要；核心读写与 SVG 渲染是标准库 |
| DSH 宿主 | `>=0.1.7-rc.2`（`dsh.engines.dsh`）；**保证 `0.2.2-rc.1`** | desktop profile / Web UI 插件。初制作期（2026-10-28 首版）的版本可用但仓库未记录确切号；更早的部分 0.2.x 之前版本可能可用、不保证。`peerDependencies["@deepseek-ai/dsh"]` 显式列出各预发布分支，避免 semver 静默排除 prerelease |

机器可读声明在 `package.json`：`engines.node`、`dsh.engines.dsh`（声明性，pnpm 默认只 WARN）与 `peerDependencies["@deepseek-ai/dsh"]`（npm/pnpm 真正校验的范围）。Python / Pillow 为插件自身运行前置，见上表。

## 结构

```
index.js                 Host 侧入口：装配路由与工具（约 150 行）
lib/bridge.js            Python 子进程池、引擎指纹、请求超时
lib/paths.js             写入守卫：只允许面板打开过的目录
lib/http.js              route() / JSON / 同源校验
lib/schema.js            工具参数表 + action 帮助文本
lib/actions.js           41 个 action 的 handler（schema 枚举由此生成）
lib/format.js            bridge state → 给模型读的文本
lib/agent-tool.js        `visio` 工具注册 + ~/.dsh 开关
client.js                Client 侧：面板、浮窗、属性检查器、i18n
scripts/check.mjs        零依赖结构检查（语法、py_compile、action 对账、版本一致）
engine/vsdx_core.py      读写渲染核心（OPC + XML，纯标准库）
engine/visio_bridge.py   Host 调用的 JSON 行协议
engine/blank_doc.py      从零生成最小可用 .vsdx
engine/kinds.py          16 种内置图形（ShapeSheet 几何行 + Rounding）
engine/stencil.py        .vssx/.vstx 导入
tests/                   引擎、工具端到端、客户端渲染、客户端契约、Host 契约
```

Host 按解释器各留一个引擎子进程，并**在任意 `engine/*.py` / `engine/*.json` 变化时重启**（mtime + size 指纹，文件列表用目录扫描得到，不再手工维护），避免改完还跑旧代码。

## 开发与测试

```bash
npm run check                        # 1 秒：JS 语法、py_compile、handler↔引擎对账、CLIENT_BUILD==版本、files[] 覆盖
npm test                             # 全量：引擎 40 例 + 工具端到端 + Host 契约 + 面板渲染 + 客户端契约

python tests/test_engine.py          # 引擎：编辑、连线、撤销、导出、快照、颜色注入防护
python tests/test_svg_raster.py      # PNG 与面板同源：元素覆盖、旋转、虚线、箭头、中文字体
node tests/test_tool_integration.mjs # 端到端：用真实引擎跑 visio 工具的建图→连线→检查→导出→撤销
node tests/test_host_contract.mjs    # 工具 schema ↔ 实现表 ↔ 桥动作、路径守卫、指纹覆盖、真实桥往返
node tests/test_client_contract.mjs  # 中英词条对齐、无硬编码中文、无调试残留、CLIENT_BUILD 与版本一致
node tests/test_client_render.mjs    # 无头渲染面板/检查器/新建对话框
node tests/make_uicheck.mjs          # 生成右栏布局页，可在真浏览器里量尺寸
```

发布包包含 `tests/`，装到 `node_modules` 之后也能直接跑。

## 已知限制

- SVG 预览对排版是近似（按宽度估算换行），和 Visio 不保证逐像素一致。
- **母版与编组**：现在都参与预览（下图为渲染结果）——

  | 母版实例（Rel 行 + Ellipse 行） | 编组旋转 30°（两个子形状） |
  |---|---|
  | ![母版实例](docs/preview-masters.png) | ![编组旋转](docs/preview-group.png) |

 —— 母版实例按模具自己的 `Geometry`（`Rel*` 行、`Ellipse` 行）缩放进实例框；编组成员按各自几何绘制，并把上级编组的旋转合成进去（`tests/test_master_geometry.py`、`tests/test_group_render.py` 盯着）。编组还会合成**缩放**（组比子形状的包围盒小时，子形状按比例收缩）和 **FlipX/FlipY** 镜像。仍不完整的：一个母版里含多级子形状时只取第一个形状；斜切（skew）在 ShapeSheet 里没有对应单元格，未实现。
- **PNG 导出和面板预览是同一张 SVG**：`engine/svg_raster.py` 解析 `to_svg()` 的输出（含 `transform`、`<line>`、`<marker>` 箭头、虚线、`fill-opacity`），2 倍超采样后缩放。`tests/test_svg_raster.py` 会走一遍真实图纸，生成新元素就报错。差异只剩字体：本机缺 `Segoe UI` / `微软雅黑` 时会回退 DejaVu，文字略宽。渐变/滤镜/图案填充未实现（生成器也不产出）。
- 预览文字按 8 行、每行 120 字符截断；`formatState` 只列前 60 个形状（超出会明确提示）。
- 主题/母版对几何和颜色的处理是有的，但不是每条样式继承规则都实现。
- `set_cell` 写入字面值时会**删除该单元格的公式**（`F` 属性），主题继承/几何约束因此断开；需要保留公式的图请在 Visio 里改。
- 撤销/重做栈在引擎进程内存里（25 步）：引擎重启（30s 超时、引擎文件改动、宿主重载）即清空，且面板与 agent 共用同一个栈。磁盘侧的回滚靠 `<文件>.bak-<时间戳>`（默认保留 20 份）。
- 每次保存都会整包重写 zip（entry 时间戳归零），并对 `.vsdm` 重打包——宏不执行，但数字签名会失效。
- Web 路由 `/dsh-visio/op` 做同源校验；写入受路径守卫约束（`guardRequest`）：`export` / `stencil_sheet` 的输出只能落在面板打开过的目录里且必须是 `.svg` / `.png`，读操作仍接受任意绝对路径（引擎只认 `.vsdx/.vsdm/.vssx/.vstx`）。引擎侧还有最后一道防线：`out` 指向图纸本身或后缀不对时直接报错。
- 没有文件锁：图正在 Visio 里开着也会被写，请避免两边同时改同一份文件。

## CI / CD

- `ci.yml`：push/PR 在 **Linux + Windows** 双矩阵跑语法检查、引擎 40 例、客户端契约、Host 契约，通过后产出整包 zip 附件。
- `release.yml`：打 `v*` tag 自动发 Release；**tag 与 `package.json` 版本不一致直接失败**。

## 许可

MIT，见 [LICENSE](LICENSE)。仓库不含第三方样例文件，测试自己生成文档。
