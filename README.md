# dsh-visio

[![CI](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml/badge.svg)](https://github.com/SamyiHu/dsh-visio/actions/workflows/ci.yml)
![status](https://img.shields.io/badge/status-beta-yellow)
![license](https://img.shields.io/badge/license-MIT-blue)

**在 DeepSeek Harness（DSH）Web 界面里直接看和改 Visio 图纸（.vsdx）的插件**：实时预览、形状编辑，外加四个给 Agent 用的工具（`visio_view` / `visio_draw` / `visio_connect` / `visio_export`）。

.vsdx 的读写、渲染、编辑只用 Python 标准库，**不需要装 Visio，也不依赖 Office**；只有 PNG 导出、`snapshot` 快照和模具预览图需要 [Pillow](https://pillow.readthedocs.io/)。

[English](README.en.md) · 简体中文

## ⚠️ 测试版本 · 请先备份

> 插件会**直接写入**你打开的图纸。每次保存前会在旁边留一份 `.bak`（保留最近 20 份），但它挡不住同时在 Visio 里编辑、断电崩溃、网盘同步冲突这些情况；**因使用本插件造成的文件损坏或数据丢失由使用者自行承担风险**（详见 MIT 许可证）。重要图纸请先复制一份再用。

## 截图

| 面板：图纸 + 属性检查器 | 多标签：两张图并排对比 |
|---|---|
| ![面板](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-panel.png) | ![多标签](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-tabs.png) |

| 浮动画布（右下悬浮球打开） | 首次打开：四步引导 |
|---|---|
| ![浮窗](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-float.png) | ![引导](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/docs/ui-empty.png) |

## 展示案例

| [全球订单履约](https://github.com/SamyiHu/dsh-visio/blob/master/examples/showcase/showcase-1-global-fulfilment.vsdx)<br>4 泳道 / 15 节点 / 3 决策门 / 3 条退回线 | [平台逻辑架构](https://github.com/SamyiHu/dsh-visio/blob/master/examples/showcase/showcase-2-platform-architecture.vsdx)<br>接入 / 服务 / 数据三层容器 + 外部系统 |
|---|---|
| ![全球订单履约](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/examples/showcase/showcase-1-global-fulfilment.png) | ![平台逻辑架构](https://raw.githubusercontent.com/SamyiHu/dsh-visio/master/examples/showcase/showcase-2-platform-architecture.png) |

## 功能

- **实时预览**：面板把 `.vsdx` 页面渲染成 SVG，每次改动后立即重绘；支持纯色、渐变、阴影、图案填充与圆角/端点平滑圆角渲染。
- **就地编辑**：移动/缩放/旋转、文字、预设色板与填充、线条、形状数据；右键拖动平移、Ctrl+滚轮缩放、画布左上角快速切换选择/连线/直线/抓手工具。
- **形状库与列表定位**：内置 16 种矢量形状（流程、圆角、端点、判定、三角、箭头……），支持 `.vssx` / `.vstx` 模具导入；左侧 `形状 / 图纸文件 / 页面` 三标签页支持形状搜索、双向悬停高亮及画布 `#编号` 显示开关。
- **智能连接线**：支持直角折线与直线斜线样式切换；拖拽起终点时沿外法线自动绕开形状（包括起止形状自身）、旋转形状端口精确对齐、悬空端保持正交走线，以及全段蓝色手柄实时预览拖拽。
- **关系检查**：`validate` 找出空连接、悬空 ID、漂移端点、零尺寸形状。
- **多页、多标签、悬浮画布、撤销/重做**，以及文件被外部修改时的自动检测。
- **Agent 工具**：同一套能力按域拆成四个工具，动作清单见 [docs/TOOLS.md](https://github.com/SamyiHu/dsh-visio/blob/master/docs/TOOLS.md)。

## 安装

**从插件市场安装（推荐）**：DSH 里打开 Settings → Plugins，搜 `dsh-visio` 点安装；或命令行：

```bash
dsh plugin --profile desktop add dsh-visio
```

npm 包：<https://www.npmjs.com/package/dsh-visio>（`latest` 以 npm 页面为准）。

要在 **Plugins → Discover / 插件市场** 里看到它，先给 DSH 加一个索引源：

```
Settings → Plugins → Discover → Index sources
https://cdn.jsdelivr.net/npm/dsh-plugin-catalog/index.json
```

GitHub 源仍可直装（备用）：`dsh plugin --profile desktop add github:SamyiHu/dsh-visio`

**本地开发**：在 profile 的 `package.json` 里加 `"dsh-visio": "link:/absolute/path/to/dsh-visio"`，执行 `pnpm install`，再重载应用。插件自带 `cordis.patch.yml`，会自动插入。

运行需要 `PATH` 里有 Python 3.9+（或在插件配置里设 `pythonPath`，或设环境变量 `DSH_VISIO_PYTHON`）；PNG 导出 / 快照 / 模具预览还要给该解释器装 Pillow：`python -m pip install Pillow`。完整配置项与版本要求见 [docs/CONFIGURATION.md](https://github.com/SamyiHu/dsh-visio/blob/master/docs/CONFIGURATION.md)。

## 五分钟上手

第一次打开面板，空画布上会有一张四步指引卡；点标题栏的 **?** 可以随时重新打开。

1. **选文件夹** — 面板默认**跟随工作目录**（Agent 正在用的那个），也可输入路径或点「…」手动切换。面板只允许写入你打开过 / 跟随过的目录。
2. **打开或新建** — 在左侧「图纸文件」标签页点开现有 `.vsdx`，或点右上角「新建」创建空白图纸；保存直接写回原文件，并在旁边留 `<文件名>.bak-<时间戳>`。
3. **直接改图** — 左侧添加形状（或从右上角进入「形状」列表搜索/悬停高亮定位，底部 `#编号` 开关可在画布直接标号）；右侧属性检查器改文字、配色与直角/直线样式；拖图形绿点拉出连线；右键拖动平移，Ctrl+滚轮缩放，Ctrl+Z / Ctrl+Y / Ctrl+D / Delete 照常。
4. **让 Agent 画** — 直接说「画一张登录流程图」，模型调用的是同一个 `visio` 工具；标题栏的 **Agent** 开关可以随时收回这个权限。

完整的图文教程（含真实截图与常见问题）：[docs/GETTING-STARTED.md](https://github.com/SamyiHu/dsh-visio/blob/master/docs/GETTING-STARTED.md)。

## 插件页里的两个组件

设置 → 插件 → dsh-visio 会列出**两个组件**：

| 组件 | 内容 |
|---|---|
| `Visio 图纸`（local-visio） | 面板：画布、属性检查器、标签、悬浮球、`/dsh-visio/*` 路由 |
| **Visio 工具**（`dsh-visio/tools`） | 四个分组工具 `visio_view` / `visio_draw` / `visio_connect` / `visio_export` |

两行共享同一个开关：面板头部的 Agent 开关写 `~/.dsh/visio-agent.json`，工具行订阅同一个事件总线，立刻注册/注销工具。

## 文档索引

| 我想… | 文档 |
|---|---|
| 十分钟画完第一张图 | [新手引导](https://github.com/SamyiHu/dsh-visio/blob/master/docs/GETTING-STARTED.md) |
| 查 42 个 Agent 动作分别做什么 | [工具与动作](https://github.com/SamyiHu/dsh-visio/blob/master/docs/TOOLS.md) |
| 配置项、运行环境、版本兼容 | [配置与兼容性](https://github.com/SamyiHu/dsh-visio/blob/master/docs/CONFIGURATION.md) |
| 架构、不变量、加一个 action、跑测试 | [架构与维护](https://github.com/SamyiHu/dsh-visio/blob/master/docs/ARCHITECTURE.md) |
| 换机器 / 换 DSH profile | [迁移](https://github.com/SamyiHu/dsh-visio/blob/master/docs/MIGRATION.md) |
| 每个版本改了什么 | [CHANGELOG](https://github.com/SamyiHu/dsh-visio/blob/master/CHANGELOG.md) |

## 已知限制

- **预览是 SVG 近似**：嵌入图片、渐变、阴影、竖排文字、图案填充都会画，但仍按近似处理，明细列在 `previewGaps` 里，面板底栏显示 `预览近似` 标签；文字换行按真实字体度量算，行距/断词仍和 Visio 排版引擎有差。
- **保存有协作锁**：写之前会在图纸旁建 `*.dsh-visio.lock`（120 秒超时自动失效），两个 DSH 窗口/Agent 同时写会被拒绝；但 Visio 不认这把锁，别在 Visio 里同时改同一张；`.vsdm` 宏不执行，数字签名会失效。
- **写入受路径守卫限制**：只能写面板打开过的目录，`export` 必须是 `.svg` / `.png` 且不能指向原图。

## 许可

MIT，见 [LICENSE](LICENSE)。仓库不含第三方样例文件，测试自己生成文档。
