# 迁移到另一台机器 / 另一个 profile

> 目标：把 dsh-visio 从这台机器搬到新机器（或换一个 DSH profile），**图纸、配置、撤销历史**分别怎么处理。
> 2026-12 整理，对照 `C:\Users\SOC\.dsh\profiles\desktop` 的实际接线写的。

## 1. 前置环境

| 需要 | 版本 | 用途 |
|---|---|---|
| Node.js | ≥ 18 | Host 侧插件 |
| Python | ≥ 3.9 | 引擎（纯标准库） |
| Pillow | 任意近期版本 | 仅 PNG 导出 / 快照 / 模具预览 |
| DSH Desktop | ≥ 0.2.1-rc.1（保证 0.2.2-rc.1） | 插件宿主 |
| Git | 任意 | 只有开发/发布需要 |

```powershell
node -v; python --version; python -c "import PIL; print(PIL.__version__)"
```

## 2. 两种安装方式

**A. 正式安装（用户/新机器，推荐）**

```powershell
dsh plugin add dsh-visio        # 从 npm 拉最新版
```

**B. 本地开发接线（改代码的那台）**

编辑 `%USERPROFILE%\.dsh\profiles\<profile>\package.json`：

```jsonc
{
  "dependencies": {
    "dsh-visio": "link:C:/Users/<you>/Documents/visio-plugin"
  },
  "dsh": { "profile": { "bundles": [ /* ... */, "dsh-visio" ] } }
}
```

两处都要：`dependencies` 里的 link 让 Node 能解析，`dsh.profile.bundles` 让它真正加载。改完**完全退出桌面版再启动**（不是关窗口）。

## 3. 需要带走的东西

| 内容 | 位置 | 说明 |
|---|---|---|
| 插件代码 | 本仓库（`git clone` 或整目录拷贝） | `node_modules` 不用带，本项目无运行时依赖 |
| 图纸 | 你自己的 `.vsdx` 目录 | 每张图旁边的 `.bak` 是保险，建议一起带走 |
| 插件配置 | profile 的 `package.json`（见上） | `defaultFolder` / `pythonPath` / `agentTool` 三个键 |
| 撤销历史（可选） | `%TEMP%\dsh-visio-history\<sha1>` | 只是撤销栈，换机器后历史断了不影响使用，**一般不用带** |

## 4. 配置项

| 键 | 缺省 | 作用 |
|---|---|---|
| `defaultFolder` | 会话工作目录 | 面板文件浏览器的起始目录 |
| `pythonPath` | `python` | 用哪个解释器跑引擎（多 Python 环境时指定） |
| `agentTool` | `true` | 是否给 Agent 注册 `visio_*` 工具（面板里也能随时开关） |

## 5. 不要带的东西

- `%USERPROFILE%\.npmrc`、npm token：**不要复制**，新机器重新登录或重新建 token，用完就删。
- `%TEMP%` 下的引擎缓存：会自动重建。
- 任何 `.lock`（`*.dsh-visio.lock`）：那是"正在写"的标记，搬过去只会挡一次保存。

## 6. 迁移后的自检

```powershell
cd <仓库目录>
npm run check                    # 结构/版本/打包清单
npm test                         # 引擎 + 工具 + Host + 客户端
npm run e2e                      # 真 Host + 真引擎
```

然后在 DSH 里：

1. 打开面板，标题栏右侧应显示版本号（与 `package.json` 一致）；
2. 打开一张 `.vsdx`，画布有内容、属性面板可编辑；
3. 存一次盘，目录里应出现 `xxx.vsdx.bak`；
4. 让 Agent 调一次 `visio_view`（或面板按「检查关系」），确认引擎在跑。