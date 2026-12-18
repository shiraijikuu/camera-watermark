/*
 * Camera-WaterMark 内置文字模板预设（模板库一键套用条目）
 *
 * 许可证：MIT License，见同目录 LICENSE 与根目录 LICENSE-SCOPE.md。
 * 仅为 [名称, 模板字符串, 说明] 的声明数据；套用/持久化逻辑属于 PolyForm NC 核心。
 */
const TEXT_TEMPLATE_PRESETS = [['经典相机水印','{make}  {model}\n{focal}  {aperture}  {shutter}  {iso}','模糊卡片→左右分离'],
  ['极简白字底部','{aperture}  {shutter}  {iso}','文字水印→左下'],
  ['品牌标+参数（模糊卡）','{make} {model}','模糊卡片 + 字段模板「品牌标 / F / S / ISO」'],
  ['日期纪念','{camera}\n{date}','文字水印→右下']];

if (typeof globalThis !== 'undefined') {
  globalThis.CWM_TEXT_TEMPLATE_PRESETS = TEXT_TEMPLATE_PRESETS;
}
