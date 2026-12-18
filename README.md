# camera-watermark — 相机照片水印工具

> **官网 Website**：https://itangxs.top/camera-watermark/ （EXIF 相机水印 · 跨平台落地页）
> **在线试用 Try Online**：https://shiraijikuu.github.io/camera-watermark-pwa/
> **PWA 仓库 PWA Repository**：https://github.com/shiraijikuu/camera-watermark-pwa

[![官网 Website](https://img.shields.io/badge/官网-Website-blue?style=for-the-badge&logo=googlechrome&logoColor=white)](https://itangxs.top/camera-watermark/)
[![在线试用 Try Online](https://img.shields.io/badge/在线试用-Try%20Online-green?style=for-the-badge)](https://shiraijikuu.github.io/camera-watermark-pwa/)
[![GitHub](https://img.shields.io/badge/GitHub-源码-black?style=for-the-badge&logo=github&logoColor=white)](https://github.com/shiraijikuu/camera-watermark)

**EN:** camera-watermark is a friendly, open-source Windows helper for photographers. Pick a folder of camera photos, and it automatically reads the EXIF and stamps a clean watermark with your camera model, shutter, aperture and ISO. It handles RAW, lets you freely tweak position, size, color and font, exports in a click, supports plugins, and speaks 中文 / English / 繁體中文.

**中文：** 一个给摄影爱好者准备的 Windows 小工具。选中照片文件夹，它自动读出相机参数，帮你把相机型号、快门、光圈、ISO 整整齐齐地印在照片上。支持 RAW，位置、大小、颜色、字体随意调，一键批量导出，还能装插件，界面有中 / 英 / 繁三种语言。

> **v3.0（跨平台重写 / cross-platform rewrite）：** 同一份 HTML5 Canvas 内核，分别打包 Android（Capacitor）与 Windows（Electron），源码仓库：
> - **Android**：[shiraijikuu/camera-watermark-android](https://github.com/shiraijikuu/camera-watermark-android)
> - **Windows**：[shiraijikuu/camera-watermark-windows](https://github.com/shiraijikuu/camera-watermark-windows)
>
> 本仓库是经典 **v2.0 Python 桌面版**（Windows Tkinter，支持 RAW + 插件体系），继续维护。

- **Version / 版本：** v2.0.0
- **Author / 作者：** Shiraijikuu (GitHub)
- **AI assistance / AI 协助：** OpenAI Codex
- **License / 许可证：** 核心代码 PolyForm Noncommercial 1.0.0；`templates/`、`app/templates/` 自有模板数据、公开插件规范与列明素材为 MIT；历史版本继续 MIT。详见 [LICENSE-SCOPE.md](LICENSE-SCOPE.md)。使用本软件产出的商业作品不受核心代码非商业条款限制，见 [COMMERCIAL-WORK-PERMISSION.md](COMMERCIAL-WORK-PERMISSION.md)。
  EN: Core code under PolyForm Noncommercial 1.0.0; first-party template data under `templates/` and `app/templates/`, public specs and specified assets are MIT; historical releases remain MIT. See [LICENSE-SCOPE.md](LICENSE-SCOPE.md). Commercial works produced with the software are permitted under [COMMERCIAL-WORK-PERMISSION.md](COMMERCIAL-WORK-PERMISSION.md).

## Features / 特性

**EN**
- Auto-detect camera brand & model (SONY ILCE-7CM2 → "Sony A7C II"), with manual override
- Auto-detect shutter / aperture / ISO / focal length / lens / capture time
- RAW support (ARW/NEF/CR2/DNG…): uses embedded full-size preview, auto-rotates portrait shots
- Watermark position (9-grid + offsets + margin, bottom-aligned by default) / size / color / font / line spacing
- Semi-transparent background bar, text outline, text shadow
- Template presets + saveable custom templates
- Batch export to JPG / PNG / WebP / BMP, EXIF preserved for JPG
- 3 languages: 简体中文 / English / 繁體中文 (switch on the Export tab)
- Custom fonts (fonts/ folder or in-app)
- Plugin system: tokens / camera names / formats / presets / watermark styles / export hooks / settings / UI hooks
- Plugin Manager window (status / add .zip .py / refresh)
- Plugin Store: browse the catalog & one-click install/update plugins (version + checksum detection)
- Plugin UI hook (on_ui_ready): plugins can customize the main UI (e.g. dark/light theme)
- Photo list: search / sort / filter / thumbnails
- Preview: zoom (fit/100%/200%) + hold-to-compare original; drag watermark to position
- Export: per-file progress + result summary + open-output-folder
- Hot update with checksum detection (configure update_url in config.json; same-version rebuilds are detected)
- Settings auto-saved (config.json)

**中文**
- 自动识别相机品牌型号（SONY ILCE-7CM2 → "Sony A7C II"），可手动覆盖
- 自动检测快门 / 光圈 / ISO / 焦距 / 镜头 / 拍摄时间
- 支持 RAW（ARW/NEF/CR2/DNG 等，内嵌全尺寸预览，竖拍自动转正）
- 水印位置（九宫格 + 横/纵偏移 + 边距，默认贴底）/ 字号 / 颜色 / 字体 / 行距
- 半透明背景条、文字描边、文字阴影
- 模板预设 + 自定义模板（可保存）
- 批量导出 JPG / PNG / WebP / BMP，JPG 可保留 EXIF
- 三种语言：简体中文 / English / 繁體中文（「导出」页一键切换）
- 自定义字体（fonts/ 文件夹或界面添加）
- 插件系统：自定义变量 / 相机名 / 导出格式 / 模板预设 / 水印样式 / 导出钩子 / 设置项 / UI 扩展
- 插件管理窗口（查看状态 / 添加 .zip .py / 刷新）
- 插件商店：浏览目录、一键安装/更新插件（版本号 + 校验和检测）
- 插件 UI 扩展点 on_ui_ready：插件可定制主界面（如主题切换）
- 照片列表：搜索 / 排序 / 筛选 / 缩略图
- 预览：缩放（适应窗口/100%/200%）+ 按住对比原图；可拖拽水印定位
- 导出：逐文件进度 + 结果汇总 + 打开输出文件夹
- 热更新 + 校验和检测（config.json 配置 update_url；同版本号重新发布也能检测到）
- 设置自动保存（config.json）

## Repositories / 仓库

| 版本 / Version | 平台 / Platform | 仓库 / Repository |
|---|---|---|
| v3.0 | Android（Capacitor） | [shiraijikuu/camera-watermark-android](https://github.com/shiraijikuu/camera-watermark-android) |
| v3.0 | Windows（Electron） | [shiraijikuu/camera-watermark-windows](https://github.com/shiraijikuu/camera-watermark-windows) |
| v3.0 | PWA（GitHub Pages） | [shiraijikuu/camera-watermark-pwa](https://github.com/shiraijikuu/camera-watermark-pwa) |
| v2.0 | Windows（Python Tkinter） | 本仓库 / this repo |

- 官网 / Official website: https://itangxs.top/camera-watermark/

> v3.0 的更新清单在 `app/update.json`（`download_android` / `download_windows` 分别指向两端 release）。

## Quick Start / 快速开始

### Option 1: Run the packaged version (no Python needed) / 方式一：直接运行打包版（无需安装 Python）

Download camera-watermark-vX.Y.Z-分发包.zip from Releases, unzip and double-click camera-watermark.exe. 从 Releases 下载分发包，解压后双击 camera-watermark.exe 即可。

### Option 2: Run from source / 方式二：从源码运行

Requires Python 3.10+. 需要 Python 3.10+：

    pip install -r requirements.txt
    python app.py        # or double-click start.bat / 或双击 start.bat

## Usage / 使用步骤

1. Click "Select Photo Folder" and choose the folder (subfolders are scanned recursively). 点击「选择照片文件夹」，选择照片所在文件夹（递归扫描子文件夹）。
2. Wait for the list to load each photo's info (RAW shows [RAW]). 等待列表读取每张照片参数（RAW 显示 [RAW] 标记）。
3. Click a photo to preview; tweak the watermark on the right (Text / Style / Position / Background). 点击任意照片预览；在右侧「水印文字 / 样式 / 位置 / 背景描边」调整水印。
4. Choose the output folder & format, then click "Export Watermarked Photos". 选择输出文件夹和格式，点击「导出水印照片」。

> Safety / 安全：This app only READS your photos and never modifies or deletes originals; watermarked photos go to the output folder you choose. 本软件只读取原图，绝不修改或删除原图；水印照片全部输出到你选择的输出文件夹。

## Watermark Template Variables / 水印模板变量

| Variable / 变量 | Meaning / 含义 | Example / 示例 |
|------|------|------|
| {make} | Camera brand / 相机厂商 | SONY |
| {model} | Camera model / 相机型号 | ILCE-7CM2 |
| {camera} | Friendly name / override / 友好相机名 / 覆盖名 | Sony A7C II |
| {shutter} | Shutter speed / 快门 | 1/250s |
| {aperture} | Aperture / 光圈 | F5.6 |
| {iso} | ISO / ISO | ISO 100 |
| {focal} | Focal length / 焦距 | 60mm |
| {lens} | Lens / 镜头 | FE 28-60mm F4-5.6 |
| {date} / {time} | Date / Time / 日期 / 时间 | 2026-02-25 / 06:26 |

Default "Camera + Settings" template / 默认「相机 + 参数」模板：{make}  {model}   {focal}  {shutter}  {aperture}  {iso}

## Custom Fonts / 自定义字体

- Put .ttf/.otf/.ttc files into the fonts/ folder (restart to apply). 把 .ttf/.otf/.ttc 字体文件放进 fonts/ 文件夹（重启生效）。
- Or click "Add Font File" on the Style tab (applies immediately). 或「样式」页点「添加字体文件」直接选择（立即生效）。

## Plugin Development / 插件开发

See PLUGINS.md. A plugin is a folder inside plugins/ containing plugin.py with a register(api) function. 8 extension points: 见 PLUGINS.md。插件 = plugins/ 里的一个文件夹，内含 plugin.py，实现 register(api) 即可，共 8 种扩展点：

| API | What it does / 作用 |
|-----|------|
| add_token(name, func) | Add watermark variables / 新增水印模板变量 |
| add_camera_name(make, model, friendly) | Override camera name / 覆盖相机显示名 |
| add_format(name, ext, label, save_func) | Add export formats / 新增导出格式 |
| add_template_preset(name, template) | Add template presets / 新增模板预设 |
| add_watermark_style(name, label, renderer) | Custom watermark styles / 自定义水印样式 |
| on_export(func) | Pre-save hook / 导出前处理钩子 |
| add_setting(key, label, kind, default, options) | Plugin settings window / 插件设置项 |
| on_ui_ready(func) | Post-UI-build hook: add/change widgets (needs restart) / 主界面构建完成后回调（可加控件，需重启） |

The Plugin Manager window (Export tab) shows load status and lets you add (.zip/.py) or refresh. 「导出」页的「插件管理」窗口可查看加载状态 / 添加(.zip/.py) / 刷新。

> 🔒 **Security / 安全：** plugin_store_url / install_url only accept **HTTPS** (plugins are executed locally as Python code; plain HTTP allows code injection). Plugin archives are validated against Zip Slip (path traversal) on install. 插件商店地址仅支持 **HTTPS**（插件是本地执行的 Python 代码，HTTP 可被中间人注入代码）；安装时会校验压缩包路径，拒绝路径穿越（Zip Slip）。

## Hot Update / 热更新

Set update_url in config.json (JSON manifest URL), click "Check for Updates" to compare versions, download and auto-replace. The manifest supports an optional `checksum` (SHA-256 of the exe) so same-version rebuilds are also detected. 在 config.json 设置 update_url（更新清单 JSON 地址），点「检查更新」→ 比对版本 → 下载 → 自动替换并重启。清单支持可选 `checksum`（exe 的 SHA-256），同版本号重新发布也能检测到更新。

## Build from Source / 从源码打包 exe

    pip install -r requirements-dev.txt
    pyinstaller --noconfirm --clean --onefile --windowed --name "camera-watermark" --hidden-import "PIL._tkinter_finder" --hidden-import "windnd" --collect-all "tkinterdnd2" --version-file version_info.txt app.py

Put plugins/, fonts/ and USAGE.txt next to the exe in dist/ to distribute. 把 plugins/、fonts/、USAGE.txt 等放在 dist/ 的 exe 旁边即可分发。

## Tests / 测试

    python -m unittest test_photo -v

## Versioning (SemVer) / 版本规范

Strict semantic versioning x.y.z / 严格按照语义化版本 x.y.z 管理：
- Major X: breaking changes / 主版本 X：破坏性变更，不兼容旧版本
- Minor Y: new features, backward compatible / 次版本 Y：新增功能，向下兼容
- Patch Z: bug fixes only / 修订版本 Z：只修 bug / 安全修复，无新功能

See CHANGELOG.md; releases live in releases/vX.Y.Z/. 版本历史见 CHANGELOG.md；发布包按版本放在 releases/vX.Y.Z/ 目录。

## Antivirus False Positive / 杀毒软件误报

**EN:** Current camera-watermark source is source-available under PolyForm Noncommercial 1.0.0 (releases published before the license migration remain MIT); it is built with PyInstaller as an unsigned single-file exe. Some antivirus engines may flag it as a false positive (heuristics are sensitive to unsigned, self-extracting executables that also self-update). If your antivirus quarantines it:

1. **Unblock the downloaded file** (if it shows "Windows protected your PC"): right-click → Properties → Unblock; or run `Unblock-File .\camera-watermark.exe` in PowerShell.
2. **Add an exclusion**: Windows Security → Virus & threat protection → Manage settings → Exclusions → add the folder containing camera-watermark.exe.
3. **Report the false positive to Microsoft**: https://www.microsoft.com/en-us/wdsi/filesubmission (usually cleared within a few days).
4. Verify it yourself: the source is public under the license of each release (PolyForm NC 1.0.0 for current versions; MIT for older releases); build from source per RELEASE.md.

**中文：** 当前版本源码按 PolyForm Noncommercial 1.0.0 公开（许可证迁移前发布的旧版本仍为 MIT），用 PyInstaller 打包成无签名的单文件 exe。部分杀毒软件可能误报（启发式引擎对"无签名、自解压、还会自动更新"的程序比较敏感）。如果被杀软隔离：

1. **解除下载锁定**（提示"Windows 已保护你的电脑"时）：右键 → 属性 → 解除锁定；或在 PowerShell 执行 `Unblock-File .\camera-watermark.exe`。
2. **加入排除项**：Windows 安全中心 → 病毒和威胁防护 → 管理设置 → 排除项 → 添加包含 camera-watermark.exe 的文件夹。
3. **向微软提交误报**：https://www.microsoft.com/en-us/wdsi/filesubmission （通常几天内清除）。
4. 自行验证：源码按对应版本许可证公开（当前为 PolyForm NC 1.0.0，旧版本为 MIT），可按 RELEASE.md 从源码自行打包。

## Release Notes / 更新公告（v2.0.0）

**EN: 2.0 style engine.** New "Blur Card" style (blurred bg + clear photo + camera info bar); style API supports whole-image-redraw; Blur Card overlays brand-logo image watermarks; 10 camera-brand logo presets added.

**中文：2.0 样式引擎。** 新增「模糊卡片」样式；样式 API 支持整图重绘；模糊卡片可与品牌 logo 图片水印同屏叠加；新增 10 个相机品牌 logo 预设。

> ⚠️ **v1.2.0 / v1.3.0 users: please manually download v1.7.0 once** — the old auto-updater cannot upgrade to this version; after installing v1.7.0, auto-update works again.
> ⚠️ **v1.2.0 / v1.3.0 用户：请手动下载 v1.7.0 一次** — 旧版自动更新无法升级到本版；安装 v1.7.0 后自动更新恢复正常。

详见 / See CHANGELOG.md。
