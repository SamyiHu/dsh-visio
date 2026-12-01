# 配置与兼容性

## 运行环境

| 组件 | 要求 | 说明 |
|---|---|---|
| Node.js | **≥ 18** | 宿主半 `index.js` 用 ESM、`node:` 前缀导入和 `import.meta.url` |
| Python | **≥ 3.9** | 引擎解释器；默认 Windows 用 `python`、其他系统用 `python3` |
| Pillow | 可选 | 只有 PNG 导出、`snapshot`、模具预览图需要；核心读写与 SVG 渲染是标准库 |
| DSH 宿主 | `>=0.2.1-rc.1 <0.3.0-0` | desktop profile / Web UI 插件 |

切换解释器有三种方式，优先级从高到低：插件配置里的 `pythonPath` → 环境变量 `DSH_VISIO_PYTHON` → `PATH` 里的 `python` / `python3`。

## 插件配置项

写在 DSH profile 的 `package.json` 里（desktop profile 默认在 `%USERPROFILE%\.dsh\profiles\desktop\package.json`）：

| 键 | 默认值 | 含义 |
|---|---|---|
| `pythonPath` | `python` | 引擎使用的解释器 |
| `defaultFolder` | 工作目录 | 文件浏览器起始目录；不设时面板跟随工作目录，标题栏可切为手动 |
| `agentTool` | `true` | 是否把 `visio` 工具注册给 Agent；面板头部的 Agent 开关可在运行时切换（记忆在 `~/.dsh/visio-agent.json`），设 `false` 则默认关闭 |

示例：

```jsonc
{
  "dsh-visio": {
    "pythonPath": "C:/Python312/python.exe",
    "defaultFolder": "C:/Users/me/Documents/drawings",
    "agentTool": true
  }
}
```

改完要**完全退出桌面版再启动**（不是关窗口）。

## 版本声明写在哪

机器可读的声明都在 `package.json`：

| 字段 | 作用 |
|---|---|
| `engines.node` | Node 版本下限（声明性） |
| `dsh.engines.dsh` | DSH 宿主范围（声明性，pnpm 默认只 WARN） |
| `peerDependencies["@deepseek-ai/dsh"]` | npm/pnpm 真正校验的范围；显式列出各预发布分支，否则 semver 会静默排除所有 prerelease 宿主 |

当前范围：`^0.1.7-rc.2 || ^0.2.0-rc.1 || ^0.2.1-rc.1 || ^0.2.2-rc.1`，保证可用的是 `0.2.2-rc.1`。更早的宿主版本可能可用，但不保证。

## 写入边界

面板和 Agent 都只能写**打开过 / 跟随过**的目录（路径守卫，`lib/paths.js#guardRequest`）；`export` 只接受 `.svg` / `.png`，且不能指向图纸本身。这条边界**是纵深防御，不是沙箱**：它拦的是「面板里的脚本随手写任意路径」，而一个能完全控制页面脚本的注入方仍然能伪造面板自己发的请求。真要隔离，得靠宿主对面板脚本的 CSP / 沙箱。

它也不防你自己在文件管理器里改文件——预览靠 mtime + 大小检测外部改动。
