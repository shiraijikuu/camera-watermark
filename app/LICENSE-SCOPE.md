# 授权范围与生效边界 / Licensing Scope

本文件是 camera-watermark 主仓库（经典 Python 桌面版 + `app/` 跨平台内核）的授权范围白名单与边界说明。

> 分发副本说明：本文件随 `app/` Web 内核分发；下列仓库路径以仓库根目录为准。在本分发目录内，v3 模板数据位于 `templates/`（对应根仓 `app/templates/`），Python 版模板位于根仓 `templates/`。

标准许可证全文见：

- [`LICENSE`](LICENSE)：PolyForm Noncommercial License 1.0.0（自研核心代码）
- [`LICENSE-MIT`](LICENSE-MIT)：MIT License（本文件列明的 MIT 部分，以及历史版本）
- [`COMMERCIAL-WORK-PERMISSION.md`](COMMERCIAL-WORK-PERMISSION.md)：使用本软件产出商业作品的额外许可
- [`NOTICE`](NOTICE)：PolyForm 要求传递的 Required Notice

版权主体：`Copyright (c) 2026 Shiraijikuu and OpenAI Codex`（沿用既有版权署名，不更改作者归属）。

## 1. 生效版本与 Commit 边界

- **历史 MIT 范围**：许可证迁移提交之前的全部 Git 提交、全部 Tag（含 `v1.4.0` 至 `v2.0.0` 及更早标签）与全部已发布 Release，继续按当时的 MIT License 授权。已授予的 MIT 权利不撤销、不追溯限制；不重写 Git 历史，不删除旧 Release、Tag 或 Commit。
- **新生效范围**：自许可证迁移提交 `304fc4c`（annotated tag `license-polyform-20261218`）起，新提交中的自研核心代码适用 PolyForm Noncommercial License 1.0.0 + 本文件与《商用作品额外许可》；其前一提交 `d06eae4` 为 build20 内核功能同步，不含许可迁移。
- **版本对应**：新许可自包含该迁移提交的下一个发布版本起在发布说明中明确标注；当前工作区版本号（Python 线 `v2.0.0`、`app/` 内核 build 12 之后的未发布改动）不单独构成发布承诺。
- 本地迁移前基线提交：`24d1d1efd6ad4a4942262fb4b7bfe2ffb9a8b1df`（2026-09-10）。2026-12-18 经临时 SOCKS 代理 fetch 核对，`origin/main` 与本地为 0/0；若正式提交前远端出现新提交，以实际合入的迁移提交父提交作为最终边界并在发布说明中登记。

## 2. 授权范围白名单（精确路径）

### 2.1 PolyForm Noncommercial 1.0.0：自研核心代码

除下方第 2.2–2.4 节列明的例外，本仓库当前被 Git 跟踪的自研代码与配置均适用 PolyForm Noncommercial License 1.0.0，包括但不限于：

- `*.py`（如 `app.py`、`photo.py`、`lang.py`、`make_version_info.py`、`validate_store.py` 等）与 `test_*.py`；
- `app/` 下的跨平台 Web 内核与清单（`app/index.html`、`app/manifest.json`、`app/update.json`）；
- `.github/workflows/`、启动脚本（`start.bat`、`start-debug.bat`）、`requirements*.txt`、`update.json`、`plugins.json`、`version_info.txt`；
- 自研文档与项目说明（`README.md`、`CHANGELOG.md`、`RELEASE*.md`、`PROJECT_OVERVIEW_FOR_AI.md`、`AGENTS.md` 等）。

`app/index.html` 内联打包的第三方库（如 JSZip、pako 等）**不适用**上述自研授权，仍按其在文件内保留的原始 MIT/其他许可与版权声明执行；不得删除这些内嵌版权块。

### 2.2 MIT：公开模板/插件规范

以下文件是对外公开的插件与模板变量扩展规范，单独按 MIT License（见 `LICENSE-MIT`）发布：

- `PLUGINS.md`

`PLUGINS.md` 文首同时保留 MIT 许可提示。该 MIT 授权不延伸到软件核心代码，也不延伸到第三方数据与素材。

以下目录中的**自有内置模板数据**同样按 MIT 授权（各模板目录自带 `LICENSE`）：

- `templates/text_presets.json`：Python/桌面版内置文字模板预设；其加载函数 `_load_builtin_text_presets()`、与插件预设合并及持久化逻辑仍属核心代码。
- `templates/LICENSE`、`templates/README.md`：Python 模板数据目录的 MIT 许可证文本与字段说明。
- `app/templates/frames.js`：v3 画框分类 `FRAME_CATS` 与声明式画框模板 `FRAMES`。
- `app/templates/text-presets.js`：v3 模板库一键文字预设 `TEXT_TEMPLATE_PRESETS`。
- `app/templates/LICENSE`、`app/templates/README.md`：v3 模板数据目录的 MIT 许可证文本与字段说明。

模板的渲染、几何计算、装饰绘制、事件、IndexedDB/localStorage 持久化、插件合并等**逻辑代码不在 MIT 数据范围内**，仍适用 PolyForm Noncommercial 1.0.0（历史版本 MIT）。模板引用的相机/手机品牌标识、GIF、字体、机型数据与其他第三方素材仍按第 2.3 节及商标条款处理。用户自行保存/导出的模板与配置位于用户数据目录，归用户所有，不属于本仓库分发范围。后续新增的官方模板包/模板 JSON 目录将在本节以精确 glob 追加并标 MIT。

### 2.3 第三方数据与素材：保留原许可

| 路径 | 内容 | 许可与义务 |
|---|---|---|
| `data/android_models.json`、`data/NOTICE_models_data.txt` | 机型名称对照数据（4307 条），衍生自 [KHwang9883/MobileModels](https://github.com/KHwang9883/MobileModels) `master`（抓取于 2026-08-30） | **CC BY-NC-SA 4.0**，非 MIT、非 PolyForm；须署名、保持相同许可、仅限非商业。详见 `data/NOTICE_models_data.txt` |
| `assets/cwm.ico` | 本项目自有图标 | 版权随项目；**商标权保留**，不因其版权许可而授予商标使用/背书权 |

`data/android_models.json` 的 CC BY-NC-SA 4.0 是第三方数据许可，**不受**《商用作品额外许可》覆盖：该额外许可只覆盖“用软件制作最终作品”，不能授权对 NC 数据本身的商业性使用、再分发或衍生库商业化。若未来需要闭源商业集成或商业数据服务，需另行取得数据权利人授权或替换数据源。

### 2.4 不在本仓库 Git 跟踪范围内的目录（各自独立许可）

`.gitignore` 排除的本地/分发目录不属于本仓库授权文本的覆盖范围，各自保留其 LICENSE：

- `plugins/*/`（已跟踪的目录说明 `plugins/README.md` 除外）与 `plugin-repos/`：独立插件仓库克隆，包括 `image-watermark`、`blur-card`、`theme-switcher`、`ui-booster`、`dlc-assets` 等；各插件/素材仓库适用其自身 LICENSE（例如 `plugin-repos/image-watermark/LICENSE` 与 `plugin-repos/dlc-assets/LICENSE`）。
- `open-source/`、`开源版/`：历史开源版打包暂存目录（如存在），其中的 MIT LICENSE 为历史分发副本；以对应发布版本为准。
- `fonts/`：本地字体目录（如存在），字体许可随各字体文件；未被 Git 跟踪，不构成默认再分发授权。
- `releases/`、`build/`、`dist/`、`_stage-dist/` 等构建产物目录。

`plugins.json` 中各插件条目的 `"license": "MIT"` 描述的是对应独立插件仓库的许可状态，不改变主仓库核心代码的新许可。

## 3. 商标

“Camera-WaterMark / camera-watermark”、本项目 Logo、图标，以及 EXIF/预设中出现的各相机、手机、无人机品牌名称与标识，均为各自权利人的商标或标识。代码与素材的版权许可（含 MIT）不构成商标授权；品牌标识仅用于 EXIF 识别、兼容性说明、摄影作品署名或用户自选水印，不代表权利人赞助或背书。

## 4. 商用作品的明确许可

使用者按《[COMMERCIAL-WORK-PERMISSION.md](COMMERCIAL-WORK-PERMISSION.md)》可以使用本软件处理、生成照片与作品并用于商业摄影、客户交付、自媒体、电商等商业活动；但该许可不覆盖软件核心代码本身的商业销售、SaaS/代处理、商业再分发与嵌入式集成，也不覆盖第三方数据、字体、素材与商标。

## 5. 关于页、版本信息与打包

- 软件“关于”界面、Python 语言表（`lang.py`）与 Windows 版本资源（`version_info.txt`、生成器 `make_version_info.py`）中的许可声明已同步为“核心 PolyForm NC 1.0.0 / 历史版本 MIT”。
- 安装包/可执行文件的 `LegalCopyright` 仅为元数据声明；完整授权以随包 LICENSE 文件与本文件为准。
- `app/` 内核运行目录同步放入 `LICENSE`、`LICENSE-MIT`、`LICENSE-SCOPE.md`、`COMMERCIAL-WORK-PERMISSION.md`、`NOTICE` 副本，供 Web/热更新分发随附。
- Python 版本地打包配置 `PhotoWatermark.spec`（被 `.gitignore` 忽略、不进入 Git diff）的 `datas` 已加入上述许可文件与 `templates/text_presets.json`；下次 PyInstaller 打包时随 onefile 解包目录分发。当前环境因缺少 PIL 未完成整包 PyInstaller 构建，已通过 `py_compile` 与真实加载函数对 JSON 的等值断言。
- 本迁移不修改任何水印渲染、EXIF、导出、插件加载等业务逻辑。
