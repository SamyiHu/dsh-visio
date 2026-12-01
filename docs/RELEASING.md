# 发布流程（Releasing）

> 这份文档就是"怎么把这个插件发出去"的固定流程，2026-12 按 v1.24.9 / v1.24.10 实操整理。
> 步骤之外还写了**踩过的坑**，照着做能少走弯路。

## 0. 前置检查

```powershell
cd C:\Users\SOC\Documents\visio-plugin
git status --short --branch      # 干净、且与 origin 同步
npm run check                    # JS 语法 / 引擎动作对齐 / 版本一致 / 打包文件
npm test                         # 100+ 个 Python 用例 + 工具 / Host / 客户端
npm run e2e                      # 真 Host + 真引擎跑一遍
```

## 1. 版本号（两处必须一致）

| 文件 | 字段 |
|---|---|
| `package.json` | `"version"` |
| `client.js` | `const CLIENT_BUILD = 'x.y.z'` |

`npm run check` 会校验两者相同，也会校验 tag 与 `package.json` 一致（发布流水线里再校验一次）。

其它要一起更新的：

- `CHANGELOG.md`：在 `## Unreleased` 下面加一节 `## x.y.z — YYYY-MM-DD`，写清 Fixed / Added / Changed；
- `README.md` / `README.en.md`：如果有写死的版本号，**别写死**，指到 npm 页面（曾经写死 `latest = 1.24.1` 过期很久）。

## 2. 提交与打 tag

```powershell
git add -A
git commit -m "chore(release): x.y.z"
git tag -a vx.y.z -m "vx.y.z"
git push origin master
git push origin vx.y.z
```

tag 形如 `v1.24.10`，**必须**等于 `v` + `package.json` 的版本，否则 `Release` 工作流会直接失败。

## 3. 看 CI

推送后 GitHub Actions 会跑两个：

| 工作流 | 触发 | 内容 |
|---|---|---|
| `CI` | push master | ubuntu + windows 矩阵：`npm run check`、全部 Python 用例、工具/Host/客户端测试 |
| `Release` | push tag | 复跑核心测试 → 校验 tag 与版本 → 打包 zip → 建 GitHub Release |

查状态（公开仓库不需要 gh 登录）：

```powershell
(Invoke-RestMethod https://api.github.com/repos/SamyiHu/dsh-visio/actions/runs?per_page=5).workflow_runs |
  Select-Object name, head_branch, status, conclusion
```

## 4. 发 npm

**必须用 Classic → Automation token**。Granular token 即使勾了 "Publish new versions directly"，也会被拒：

```
403 Forbidden - Two-factor authentication or granular access token with bypass 2fa enabled is required
```

```powershell
# 1) 写凭证（文件里只有这一行配置，不留在 shell 历史里）
"//registry.npmjs.org/:_authToken=npm_xxx" | Set-Content "$env:USERPROFILE\.npmrc"
npm whoami                       # 期望输出 npm 用户名

# 2) 发布（仓库根目录）
npm publish                      # 输出 "+ dsh-visio@x.y.z"
```

- registry 的 `latest` **大约 2–3 分钟**后才更新，别急着以为失败：
  `https://registry.npmjs.org/dsh-visio` 看 `dist-tags.latest`。
- 验证发布内容：`npm pack --dry-run` 的清单应与实际一致（约 39 个文件 / 200 KB）。
- 发完**删掉** `%USERPROFILE%\.npmrc`，并到 <https://www.npmjs.com/settings/~/tokens> revoke 掉 token。
- `npm login --auth-type=web` 在本机走不通（会卡在 `Username:`），别费时间，直接用 automation token。

## 5. 更新 awesome 列表

- 真正的仓库是 **`awesome-dsh-plugin/awesome-dsh-plugin`**；`SamyiHu/awesome-dsh-plugin` 只是 fork。
- 数据在 `data/plugins/<owner>__<repo>.yml`，README 由脚本生成，**不要手改 README**。
- 条目字段：`url` / `name` / `category` / `description{en,zh}` / `icon`（GitHub 托管的位图）。

```powershell
git remote add upstream https://github.com/awesome-dsh-plugin/awesome-dsh-plugin.git
git fetch --depth 1 upstream main
git checkout -B update/dsh-visio-x.y.z FETCH_HEAD
# 改 data/plugins/SamyiHu__dsh-visio.yml，然后
git commit -am "Update dsh-visio: ..."
git push -f origin update/dsh-visio-x.y.z
```

然后向上游开 PR：`head = SamyiHu:update/dsh-visio-x.y.z`，`base = main`。

**只提 PR，不自己合上游**；也**不要**把改动合并到自己的 fork main 就以为完事了（那次白做，因为 fork 落后上游 6000+ 提交）。

> PR 上的 `awesome-lint` 经常是红的：它挑的是整个 README 里几百条 `git→Git`、`sqlite→SQLite` 之类的拼写提示，
> 与新增条目无关。看 diff 只有 `data/plugins/*.yml` 就行。

## 6. 收尾清单

- [ ] `npm view dsh-visio version` == 新版本，`dist-tags.latest` 已更新，
- [ ] GitHub Release 里 zip 已生成，
- [ ] 本机 `%USERPROFILE%\.npmrc` 已删、npm token 已 revoke，
- [ ] awesome PR 已开（或已合并），
- [ ] 面板右下角版本号 = 新版本（重启 DSH 后确认）。