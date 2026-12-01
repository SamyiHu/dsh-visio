# 工具与动作（Agent 侧）

面板和 Agent 用的是同一套能力：**42 个动作，按域拆成 4 个工具**。模型只看到自己那组动作，参数表也只带这些动作真正读到的参数。

分组表在 `lib/agent-tool.js#TOOL_GROUPS`，`npm run check` 会校验「每个动作恰好属于一个工具」。

## 选哪个工具

| 工具 | 面向 | 动作数 | 什么时候用 |
|---|---|---|---|
| `visio_view` | 看 / 查 / 审 | 13 | 先读再改：打开图纸、读文字大纲、查形状细节、做关系检查 |
| `visio_draw` | 画 / 改 | 17 | 新建图纸、加形状、改文字与单元格、移动对齐、撤销重做 |
| `visio_connect` | 连线 | 9 | 连两个形状、调走线和箭头、加汇合点 |
| `visio_export` | 导出 | 3 | 出 SVG / PNG、批量快照、模具缩略图 |

## visio_view（13）

| 动作 | 用途 |
|---|---|
| `open` | 打开图纸并返回页面 / 形状大纲 |
| `text` | 读整张图的文字大纲（模型先看这个再决定改哪里） |
| `get_shape` | 查单个形状的全部单元格与形状数据 |
| `list` | 列目录里的 `.vsdx` / `.vsdm` |
| `kinds` | 内置图形种类清单 |
| `capabilities` | 自描述：本工具支持什么、参数长什么样、有哪些限制 |
| `guide` | 按主题取内联用法指南 |
| `shape_list` | 形状库清单（内置 + 用户保存的） |
| `stencils` | 列出 `.vssx` / `.vstx` 里的母版 |
| `stencil_info` | 单个母版的尺寸、几何与文字 |
| `validate` | 关系检查：空连接、悬空 ID、漂移端点、零尺寸形状 |
| `audit_full` | 全量审计：几何、文字溢出、连通性、重叠 |
| `probe` | 探某个形状的连接点与接线状态 |

## visio_draw（17）

| 动作 | 用途 |
|---|---|
| `create` | 新建空白图纸（文件名、页面尺寸、标题） |
| `set_text` | 改形状文字 |
| `set_cell` | 写 ShapeSheet 单元格的值（公式单元格需显式 `force`） |
| `set_formula` | 写单元格公式，保留继承 |
| `set_prop` | 改形状数据（自定义属性） |
| `add_shape` | 加一个内置图形 |
| `add_freeform` | 加自由多边形 / 折线 |
| `move` | 移动 / 缩放 |
| `align` | 对齐与分布 |
| `swimlane` | 生成泳道容器 |
| `duplicate` | 复制形状 |
| `delete` | 删除形状 |
| `normalize` | 归一化：清理坐标与冗余点 |
| `shape_save` | 把当前形状存进形状库 |
| `stencil_add` | 从模具落一个母版实例 |
| `undo` / `redo` | 撤销 / 重做（引擎进程内存里，最多 25 步） |

## visio_connect（9）

| 动作 | 用途 |
|---|---|
| `connect` | 连两个形状（可指定两端端口） |
| `connect_styled` | 带样式的连线：颜色、线宽、箭头、虚线 |
| `add_anchor` | 在线上加汇合点 / 连接点 |
| `route_style` | 改走线风格：直线 / 直角 / 曲线 |
| `set_route` | 指定折线路径 |
| `bend` | 加拐点 |
| `clear_route` | 丢掉手绘路径，交回自动布线 |
| `move_endpoint` | 移动端点并重新胶合 |
| `set_end_direction` | 起点 / 终点箭头方向 |

## visio_export（3）

| 动作 | 用途 |
|---|---|
| `export` | 导出 SVG 或 PNG（`dpi` 默认 110，上限 400） |
| `snapshot` | 按页导出 PNG；`review=true` 附重叠 / 出界 / 文字溢出 / 连通性报告 |
| `stencil_sheet` | 生成模具缩略图总览（contact sheet） |

## schema 保证

工具 `action` 枚举由实现表生成，所以：

- **广告了就一定有实现，有实现就一定广告**；
- 参数表只带这一组 handler 真正读到的参数（从 handler 源码解析），`additionalProperties: false`，没声明的参数进不来；
- 这些都在测试里对账：`tests/test_host_contract.mjs`（schema ↔ handler ↔ 引擎动作）、`npm run check`（动作恰好属于一个工具）；
- 失败一律以**工具报错**返回，不会伪装成成功文本。

## 典型用法

```
「画一张登录流程图：输入账号 → 校验 → 失败回到输入，成功进首页」
→ create → add_shape × 3 → connect × 3 → validate

「检查这张图有没有重叠或出界的形状」
→ open → audit_full

「把这三张图都导成 PNG」
→ snapshot（all=true）
```

## 和面板的关系

工具改的是同一份文件：Agent 调完动作，面板按返回的 `state` 立即重绘。面板头部的 **Agent** 开关控制工具是否注册给模型（面板编辑不受影响），开关状态记在 `~/.dsh/visio-agent.json`。

面板里能做的事不止这 42 个动作（例如引导卡、标签页、导出对话框），那些走 `/dsh-visio/*` 路由，不暴露给模型。
