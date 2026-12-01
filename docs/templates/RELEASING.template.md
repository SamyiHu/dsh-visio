# 发布流程模板（可复用到其它 DSH 插件）

> 从 dsh-visio 的 `docs/RELEASING.md` 抽出来的骨架。把 `<...>` 换成你自己的，删掉用不到的段。
> 适用前提：Node 包 + 可选 Python 引擎 + GitHub Actions + npm 发布。

## 0. 一次性的前置

- npm 账号持有包名；**用 Classic → Automation token**（Granular token 即使勾了 publish 也会 403 要求 2FA bypass）。
- 仓库里配两个工作流：`ci.yml`（push 到主分支跑测试）和 `release.yml`（push tag 时校验、打包、建 GitHub Release）。
- `package.json` 里放 `engines`、`peerDependencies`、以及宿主需要的 manifest（如 `dsh.bundle` / `dsh.client`）。

## 1. 版本号（多处必须一致）

| 位置 | 说明 |
|---|---|
| `package.json` → `version` | 唯一真相 |
| 客户端/构建常量（如 `CLIENT_BUILD`） | 面板显示的版本，必须同步 |
| `CHANGELOG.md` | 加一节 `## x.y.z — YYYY-MM-DD` |
| README 里的版本字样 | **不要写死**，指到 npm 页面 |

在 `npm run check` 里加一条断言：构建常量 == `package.json.version`，否则每次都要靠人记。

## 2. 提交 → tag → 推

```bash
git add -A
git commit -m "chore(release): x.y.z"
git tag -a vx.y.z -m "vx.y.z"     # 必须等于 v + package.json.version
git push origin main && git push origin vx.y.z
```

## 3. CI / Release 要看什么

- `CI`：多系统矩阵跑测试，红了先修再发；
- `Release`：tag 校验 → 打包 → GitHub Release；
- 公开仓库可以直接查 API，不需要 `gh` 登录：

```bash
curl -s "https://api.github.com/repos/<owner>/<repo>/actions/runs?per_page=5"
```

## 4. npm

```bash
echo "//registry.npmjs.org/:_authToken=npm_xxx" > ~/.npmrc
npm whoami
npm publish
# registry 的 latest 约 2-3 分钟后才更新，别急着当失败
curl -s https://registry.npmjs.org/<pkg> | jq -r ".[\"dist-tags\"].latest"
rm ~/.npmrc      # 用完删掉，并到 npmjs 页面 revoke
```

## 5. 生态列表（如 awesome 类仓库）

- 先确认**上游仓库**（`GET /repos/<owner>/<repo>` 看 `fork` / `parent`），fork 上合并等于没做；
- 数据文件通常在 `data/` 下，README 多为脚本生成，**不要手改 README**；
- 分支要从**上游 main** 切：`git fetch --depth 1 upstream main` → `git checkout -B <branch> FETCH_HEAD`；
- push 到自己的 fork，向上游开 PR（`head=<you>:<branch>`，`base=main`）；
- 只提 PR，不自己合上游；列表仓库的 lint 常年红（全库拼写提示），看 diff 只有条目文件即可。

## 6. 收尾清单

- [ ] CI / Release 绿
- [ ] `npm view <pkg> version` == 新版本，`latest` 已更新
- [ ] 本机 token 已删 + 网站 revoke
- [ ] 应用内显示的版本号正确
- [ ] 生态列表 PR 已开（或已合并）
- [ ] CHANGELOG 已覆盖本次改动