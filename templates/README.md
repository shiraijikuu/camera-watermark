# Python 版内置文字模板预设（MIT）

`text_presets.json` 是 Camera-WaterMark Python/桌面版的内置文字模板预设数据，
按 MIT License 授权（见 [LICENSE](./LICENSE)）。

- `presets[].name`：界面显示的预设名（保持中文键名，兼容旧配置）。
- `presets[].template`：模板字符串；`null` 是“自定义（可保存）”特殊项，
  实际内容从用户配置读取。

`app.py` 的 `_load_builtin_text_presets()` 在启动时读取本文件，并继续与插件
预设（`PLUGIN_API.presets`）合并。加载、合并、持久化与渲染逻辑不属于本目录，
仍为 PolyForm Noncommercial 1.0.0（历史版本 MIT）。

v3 Web/Windows/Android/PWA 内核的模板数据位于 `app/templates/`（各分发仓的
`templates/` 或 `www/templates/`），授权策略相同。
