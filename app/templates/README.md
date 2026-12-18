# Camera-WaterMark 内置模板目录（MIT）

本目录存放 Camera-WaterMark v3 内核的**自有内置模板数据**，按 MIT License 授权（见 [LICENSE](./LICENSE)）。

## 文件

- `frames.js`
  - `FRAME_CATS`：画框模板分类。
  - `FRAMES`：声明式画框模板参数（留白、配色、信息栏位置、装饰开关等）。
- `text-presets.js`
  - `TEXT_TEMPLATE_PRESETS`：模板库中的一键文字模板条目，结构为
    `[名称, 模板字符串, 说明]`；模板字符串支持 `{make}`、`{model}`、`{focal}`、
    `{aperture}`、`{shutter}`、`{iso}`、`{date}`、`{time}`、`{camera}`、`{lens}` 等变量。

两个文件都是无渲染逻辑的纯数据脚本，通过普通 `<script>` 在主脚本之前加载，
并挂载到 `globalThis.CWM_FRAME_TEMPLATE_DATA` /
`globalThis.CWM_TEXT_TEMPLATE_PRESETS`；主程序仍可直接使用 `FRAME_CATS`、
`FRAMES`、`TEXT_TEMPLATE_PRESETS` 全局绑定。

## 边界

- 画框渲染、几何计算、装饰绘制、EXIF 读取、导出、插件加载、预设持久化等
  **逻辑代码不在本目录**，仍适用 PolyForm Noncommercial License 1.0.0；
  迁移前历史版本继续适用 MIT。
- 模板引用的相机/手机品牌 Logo、GIF、字体与示例素材属于第三方或商标资产，
  不随本目录 MIT 授权，详见根目录 `LICENSE-SCOPE.md`。
- 用户自定义模板与配置保存在本地（localStorage/IndexedDB），其权利归用户，
  不属于本目录分发内容。

## 公开模板规范

插件与自定义模板字段规范见仓库根目录 [`PLUGINS.md`](../../PLUGINS.md)（同样为 MIT）。
后续若把用户可分享的模板包（JSON/DLC）独立成目录，将在根 `LICENSE-SCOPE.md`
中以明确 glob 追加到本 MIT 范围。
