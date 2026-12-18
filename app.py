# -*- coding: utf-8 -*-
"""app.py - camera-watermark - Tkinter 桌面版"""
import os
import sys
import json
import queue
import threading
import importlib.util
import shutil
import subprocess
import urllib.request
import zipfile
import posixpath
import hashlib
import math
import time

import tkinter as tk
from tkinter import ttk, filedialog, colorchooser, messagebox

from PIL import Image, ImageTk, ImageOps, ImageEnhance   # ImageEnhance 供插件宿主使用（打包需含）
import photo
from lang import tr, LANGS, set_lang, get_lang

if getattr(sys, 'frozen', False):
    APP_DIR = os.path.dirname(sys.executable)   # 打包后：exe 所在目录（插件/配置都放这里）
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, 'config.json')
PLUGINS_DIR = os.path.join(APP_DIR, 'plugins')
FONTS_DIR = os.path.join(APP_DIR, 'fonts')
INSTALLED_META_PATH = os.path.join(PLUGINS_DIR, '.installed.json')  # 插件安装记录（版本/校验和/更新时间）


def _resource_path(rel):
    """内置只读资源路径：打包后在 PyInstaller 临时目录 _MEIPASS，开发时在源码目录。"""
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)
MAX_EXTRACT_TOTAL = 300 * 1024 * 1024   # 单次解压总量上限 300MB（zip 炸弹防护）
MAX_EXTRACT_FILES = 2000                # 单次解压文件数量上限

# 窗口尺寸
WINDOW_MANAGER_SIZE = '640x360'
WINDOW_SETTINGS_SIZE = '560x460'
WINDOW_STORE_SIZE = '680x460'
WINDOW_MAIN_SIZE = '1440x900'
WINDOW_MAIN_MIN = (1180, 720)

# 网络超时（秒）
TIMEOUT_STORE_LOAD = 25
TIMEOUT_PLUGIN_DOWNLOAD = 180
TIMEOUT_UPDATE_CHECK = 20
TIMEOUT_UPDATE_DOWNLOAD = 180


def _log(msg):
    """写日志：输出到控制台并追加到 APP_DIR/pwm.log（自身异常静默）。"""
    try:
        print('[camera-watermark]', msg)
        with open(os.path.join(APP_DIR, 'camera-watermark.log'), 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' ' + str(msg) + '\n')
    except Exception:
        pass


def _clean_pyi_env():
    """清掉 PyInstaller onefile 运行时环境变量。
    否则子进程（重启/热更新启动的新 exe）继承后会被引导器误判为 onefile 子进程，
    父进程校验失败，报 "Failed to start embedded python interpreter!"。"""
    for _k in ('_PYI_PARENT_PROCESS_LEVEL', '_PYI_ARCHIVE_FILE', '_PYI_APPLICATION_HOME_DIR'):
        os.environ.pop(_k, None)
APP_VERSION = '2.0.0'

# ==================== 插件系统 ====================
class PluginAPI:
    def __init__(self):
        self.tokens = {}          # name -> func(meta, settings) -> str
        self.formats = {}         # name -> {ext,label,save}
        self.camera_names = []    # [(make, model, friendly)]
        self.presets = {}         # name -> template（模板预设）
        self.styles = {}          # name -> (label, renderer)（自定义水印样式）
        self.style_rects = {}     # name -> func(settings, values, size) -> rect|None（插件文字水印矩形）
        self.style_plugin = {}    # name -> 插件名（样式所属，用于读叠加开关设置）
        self.style_overlay = {}   # name -> 叠加开关设置键 | None（None=总是叠加）
        self.dlc_sources = {}     # plugin_name -> {label, manifest_url, subdir}（DLC 素材源）
        self.export_hooks = []    # [func(img, meta, settings) -> img|None]（导出前处理）
        self.setting_specs = []   # [(plugin_name, key, spec)]（插件设置项）
        self.ui_ready_hooks = []  # [func(app)] 主界面构建完成后回调，插件可向界面添加任意控件
        self.window_created_hooks = []  # [func(win)] 动态 Toplevel（插件设置/管理/商店等）创建完成后回调
        self.plugin_name = ''     # 当前加载的插件名

    def add_setting(self, key, label, kind='text', default='', options=None, min=0, max=100, step=1):
        """注册插件设置项（在「插件设置」窗口显示并保存到 config.json）。
        kind: 'text' | 'file' | 'number' | 'select' | 'bool' | 'range'（滑块）| 'header'（分组标题，不存值）"""
        spec = {'label': label, 'kind': kind, 'default': default,
                'options': list(options or []), 'min': min, 'max': max, 'step': step}
        self.setting_specs.append((self.plugin_name, key, spec))

    def add_token(self, name, func):
        if isinstance(name, str) and callable(func):
            self.tokens[name] = func

    def add_format(self, name, ext, label, save_func):
        self.formats[name] = {'ext': ext, 'label': label, 'save': save_func}

    def add_camera_name(self, make, model, friendly):
        self.camera_names.append((make, model, friendly))

    def add_template_preset(self, name, template):
        """新增模板预设（显示在「模板预设」下拉框）"""
        if name and isinstance(template, str):
            self.presets[name] = template

    def add_watermark_style(self, name, label, renderer, replaces_watermark=False,
                            rect_func=None, overlay_setting=None):
        """新增水印样式。
        renderer(img, settings, values, source=None) 返回绘制后的 PIL 图像。
          - replaces_watermark=False（默认）：兼容型。先画默认文字水印，
            renderer 在带文字水印的图上叠加（图片水印插件即此类，行为不变）。
          - replaces_watermark=True：整图重绘型。跳过默认文字水印，
            renderer 直接收到无水印原图，水印由插件全权绘制（模糊卡片即此类）。
          - rect_func(settings, values, size) -> (x0,y0,x1,y1)|None 可选：返回该样式
            文字水印矩形（图像坐标，应含当前 offset），供主程序拖拽命中检测；
            未提供时主程序回退 photo.watermark_rect（默认文字水印布局）。
          - overlay_setting: 整图重绘型主样式可选。声明"是否叠加兼容型叠加样式"
            由 plugin_values[本插件][该键]（bool）控制；None=总是叠加（现状）。
        兼容旧插件：3 参调用时 replaces 默认 False、rect_func 缺省 None，行为不变。"""
        if name and callable(renderer):
            # 关键：统一存三元组，避免旧插件二元组导致 _render_with_style 解包崩溃
            self.styles[name] = (label, renderer, bool(replaces_watermark))
            self.style_rects[name] = rect_func if callable(rect_func) else None
            self.style_plugin[name] = getattr(self, 'plugin_name', '')
            self.style_overlay[name] = overlay_setting if isinstance(overlay_setting, str) else None

    def on_export(self, func):
        """导出钩子：水印绘制后、保存前调用 func(img, meta, settings)，可返回修改后的图像。"""
        if callable(func):
            self.export_hooks.append(func)

    def http_get_json(self, url, timeout=15):
        """下载 JSON（复用 urllib，带 UA 与超时）。供插件拉取 DLC 清单等。"""
        import urllib.request
        import json
        req = urllib.request.Request(url, headers={'User-Agent': 'camera-watermark'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))

    def download_file(self, url, save_path, timeout=30):
        """下载二进制文件到指定路径：先下 .tmp 再原子替换，避免留下半截文件。"""
        import urllib.request
        import os as _os
        _os.makedirs(_os.path.dirname(save_path), exist_ok=True)
        tmp = save_path + '.tmp'
        req = urllib.request.Request(url, headers={'User-Agent': 'camera-watermark'})
        with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, 'wb') as f:
            f.write(r.read())
        _os.replace(tmp, save_path)
        return save_path

    def add_dlc_source(self, plugin_name, label, manifest_url, subdir=''):
        """插件声明 DLC 素材源：插件设置 gallery 下方出现「下载更多素材」按钮，
        主程序打开 DLC 素材库窗口（拉清单、按需下载到 plugins/<plugin>/presets/<subdir>/）。"""
        if plugin_name and manifest_url:
            self.dlc_sources[plugin_name] = {'label': label or '下载更多素材…',
                                             'manifest_url': manifest_url,
                                             'subdir': subdir or ''}

    def on_ui_ready(self, func):
        """注册 UI 就绪回调：主程序主界面构建完成后调用 func(app)。
        app 是主窗口（App 实例），插件可自由向界面添加/修改任何控件。
        注意：UI 改动需重启软件生效；回调内请用 try/except 防护，避免主程序结构
        变化导致插件崩溃。"""
        if callable(func):
            self.ui_ready_hooks.append(func)

    def on_window_created(self, func):
        """注册窗口创建回调：每次动态 Toplevel（插件设置 / 插件管理 / 商店等）
        创建完成后调用 func(win)。插件可用它对新建窗口上色或加控件。
        回调内请用 try/except 防护。"""
        if callable(func):
            self.window_created_hooks.append(func)


def _call_style_renderer(renderer, out, settings, values, source):
    """调用插件水印样式 renderer，按参数个数决定是否传 source（兼容旧 3 参 renderer）。
    source 为无水印原图：整图重绘型样式（如模糊卡片）用它做清晰前景。"""
    try:
        import inspect
        try:
            n = len(inspect.signature(renderer).parameters)
        except (TypeError, ValueError):
            n = 3
    except Exception:
        n = 3
    try:
        if n >= 4:
            return renderer(out, settings, values, source)
        return renderer(out, settings, values)
    except TypeError:
        # 兜底：签名检测失败/不一致时回退尝试另一种调用
        try:
            return renderer(out, settings, values, source)
        except TypeError:
            return renderer(out, settings, values)


def load_plugins():
    api = PluginAPI()
    loaded = []      # [(name, version)]
    errors = []
    if not os.path.isdir(PLUGINS_DIR):
        return api, loaded, errors
    for name in sorted(os.listdir(PLUGINS_DIR)):
        d = os.path.join(PLUGINS_DIR, name)
        if not os.path.isdir(d) or name.startswith('_') or name.startswith('.'):
            continue
        main_py = os.path.join(d, 'plugin.py')
        if not os.path.isfile(main_py):
            continue
        try:
            api.plugin_name = name
            spec = importlib.util.spec_from_file_location('cwm_plugin_' + name, main_py)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _pv = getattr(mod, 'PLUGIN_VERSION', '')
            if hasattr(mod, 'register'):
                mod.register(api)
                loaded.append((name, str(_pv)))
        except Exception as e:
            errors.append((name, str(e)))
            print(tr('插件加载失败 [%s]: %s') % (name, e))
    return api, loaded, errors


def reload_plugins():
    """重新扫描并加载插件（插件管理窗口用），返回 (api, names, errors)。"""
    global PLUGIN_API, PLUGIN_NAMES, PLUGIN_ERRORS, PLUGIN_VERSIONS, FORMAT_CHOICES
    for m in list(sys.modules):
        if m.startswith('cwm_plugin_'):
            del sys.modules[m]
    PLUGIN_API, PLUGIN_LOADED, PLUGIN_ERRORS = load_plugins()
    PLUGIN_NAMES = [n for n, _v in PLUGIN_LOADED]
    PLUGIN_VERSIONS = dict(PLUGIN_LOADED)
    FORMAT_CHOICES = [('jpg', 'JPG（可保留EXIF）'), ('png', 'PNG（无损）'), ('webp', 'WebP'), ('bmp', 'BMP')]
    for fname, fspec in PLUGIN_API.formats.items():
        FORMAT_CHOICES.append((fname, fspec['label']))
    _rebuild_presets()
    _rebuild_plugin_settings()
    return PLUGIN_API, PLUGIN_NAMES, PLUGIN_ERRORS


# ==================== 全局 ====================
PLUGIN_API, PLUGIN_LOADED, PLUGIN_ERRORS = load_plugins()
PLUGIN_NAMES = [n for n, _v in PLUGIN_LOADED]
PLUGIN_VERSIONS = dict(PLUGIN_LOADED)

def _rebuild_plugin_settings():
    global PLUGIN_SETTINGS
    PLUGIN_SETTINGS = {}
    for pname, key, spec in PLUGIN_API.setting_specs:
        PLUGIN_SETTINGS.setdefault(pname, {})[key] = spec

PLUGIN_SETTINGS = {}
_rebuild_plugin_settings()

FORMAT_CHOICES = [('jpg', 'JPG（可保留EXIF）'), ('png', 'PNG（无损）'), ('webp', 'WebP'), ('bmp', 'BMP')]
for fname, fspec in PLUGIN_API.formats.items():
    FORMAT_CHOICES.append((fname, fspec['label']))

# 导出画幅比例：original=不改变；其余为目标 宽/高，居中裁剪（预览与导出共用同一纯函数）
EXPORT_RATIO_CHOICES = [('original', '原比例'), ('1:1', '1:1'), ('4:5', '4:5'), ('3:4', '3:4'),
                        ('2:3', '2:3'), ('3:2', '3:2'), ('16:9', '16:9'), ('9:16', '9:16')]
EXPORT_RATIO_MAP = {'1:1': 1.0, '4:5': 4 / 5, '3:4': 3 / 4, '2:3': 2 / 3,
                    '3:2': 3 / 2, '16:9': 16 / 9, '9:16': 9 / 16}


def crop_to_export_ratio(img, key):
    """按目标宽高比(宽/高)居中裁剪返回新图；'original'/未知/已一致时原样返回（纯函数，便于单测）。"""
    if not key or key == 'original':
        return img
    target = EXPORT_RATIO_MAP.get(str(key))
    if not target:
        return img
    w, h = img.size
    if w < 2 or h < 2:
        return img
    cur = w / h
    if abs(cur - target) < 1e-3:
        return img
    if cur > target:                       # 画面偏宽：裁左右
        nw = max(1, int(round(h * target)))
        x0 = (w - nw) // 2
        return img.crop((x0, 0, x0 + nw, h))
    nh = max(1, int(round(w / target)))    # 画面偏高：裁上下
    y0 = (h - nh) // 2
    return img.crop((0, y0, w, y0 + nh))


def _load_builtin_text_presets():
    """从 MIT 模板目录 templates/text_presets.json 加载内置文字模板预设。

    模板数据单独以 MIT 授权（见 templates/LICENSE 与 LICENSE-SCOPE.md）；
    加载、与插件预设合并、配置持久化和渲染逻辑仍属于核心代码。
    JSON 中 template 为 null 的项表示特殊占位（自定义内容从用户配置恢复）。
    """
    path = _resource_path(os.path.join('templates', 'text_presets.json'))
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    presets = {}
    for item in data.get('presets', []):
        name = item.get('name')
        if not name:
            continue
        tpl = item.get('template')
        presets[name] = None if tpl is None else str(tpl)
    return presets


BASE_TEMPLATE_PRESETS = _load_builtin_text_presets()

def _rebuild_presets():
    global TEMPLATE_PRESETS
    TEMPLATE_PRESETS = dict(BASE_TEMPLATE_PRESETS)
    TEMPLATE_PRESETS.update(PLUGIN_API.presets)

TEMPLATE_PRESETS = dict(BASE_TEMPLATE_PRESETS)
_rebuild_presets()


_NUM_KEYS = ('font_size_pct', 'line_spacing', 'word_spacing', 'text_opacity', 'offset_x_pct', 'offset_y_pct',
              'margin_pct', 'bg_opacity', 'bg_padding', 'outline_width', 'shadow_blur', 'jpeg_quality')

def load_config():
    cfg = dict(photo.DEFAULT_SETTINGS)
    cfg['plugin_values'] = {}
    try:
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k == 'plugin_values':
                    if isinstance(v, dict):
                        cfg['plugin_values'] = dict(v)
                    continue
                if k not in cfg:
                    continue
                if k == 'update_url' and not v:
                    continue  # 空值用默认更新地址
                if k in _NUM_KEYS:
                    try:
                        v = float(v)
                        if k == 'jpeg_quality':
                            v = int(v)
                        if v <= 0:
                            continue
                    except Exception:
                        continue
                cfg[k] = v
    except Exception as e:
        if os.path.isfile(CONFIG_PATH):
            _log('配置加载失败: %s' % e)
    # 旧版默认 raw 地址迁移到 jsDelivr：raw 的 CDN 缓存会导致更新/插件商店检测延迟
    _RAW_U = 'https://raw.githubusercontent.com/shiraijikuu/camera-watermark/main/update.json'
    _RAW_P = 'https://raw.githubusercontent.com/shiraijikuu/camera-watermark/main/plugins.json'
    if cfg.get('update_url') == _RAW_U:
        cfg['update_url'] = 'https://cdn.jsdelivr.net/gh/shiraijikuu/camera-watermark@main/update.json'
    if cfg.get('plugin_store_url') == _RAW_P:
        cfg['plugin_store_url'] = 'https://cdn.jsdelivr.net/gh/shiraijikuu/camera-watermark@main/plugins.json'
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception as e:
        _log('配置保存失败: %s' % e)


def camera_name_for(meta):
    """插件可覆盖相机名，其次自动识别。"""
    if not meta:
        return ''
    for make, model, friendly in PLUGIN_API.camera_names:
        if meta.get('make') == make and meta.get('model') == model:
            return friendly
    return meta.get('camera_text', '')


def build_values(meta, settings):
    values = photo.values_for(meta, settings)
    values['camera'] = (settings.get('camera_override') or '').strip() or camera_name_for(meta)
    values['raw'] = bool((meta or {}).get('raw'))
    for name, func in PLUGIN_API.tokens.items():
        try:
            v = func(meta, settings)
            if v is not None:
                values[name] = str(v)
        except Exception as e:
            print(tr('插件 token 出错 [%s]: %s') % (name, e))
    return values


def _version_newer(a, b):
    """比较版本号，a > b 返回 True。支持 v 前缀（如 v1.2.0）。"""
    def parse(v):
        out = []
        v = str(v).lstrip('vV').replace('-', '.')
        for part in v.split('.'):
            try:
                out.append(int(part))
            except ValueError:
                out.append(0)
        return out
    return parse(a) > parse(b)


PREVIEW_OVERSCAN = 1.25   # 预览渲染输出过扫描系数（画布 x 此值 = 输出上限）


def _pick_resize_method(scale):
    """预览底图缩放算法（性能优先）：
    - 缩小（scale<1）：BOX，快 3-4 倍，缩到屏宽后质量足够；
    - 放大（scale>=1）：BILINEAR，比 LANCZOS 快约 2 倍，预览叠加水印后质量可接受。
    大图滑块/滚轮缩放由此显著提速。纯逻辑便于测试。"""
    return Image.BILINEAR if scale >= 1.0 else Image.BOX


def _jsdelivr_to_raw(url):
    """jsDelivr @main URL → 对应 GitHub raw URL；非 jsDelivr @main 返回 None。

    用于绕过 jsDelivr 的 @main 分支解析缓存（它可能长时间滞后于最新提交）。
    例：https://cdn.jsdelivr.net/gh/u/repo@main/update.json
      → https://raw.githubusercontent.com/u/repo/main/update.json
    """
    marker = 'cdn.jsdelivr.net/gh/'
    if marker not in url or '@main' not in url:
        return None
    rest = url.split(marker, 1)[1]            # 'user/repo@main/path...'
    repo, sep, path = rest.partition('@main/')
    if not sep or not path:
        return None
    return 'https://raw.githubusercontent.com/' + repo + '/main/' + path


def _fetch_json_best(url, timeout):
    """拉取 JSON 清单（主程序更新检测）。

    jsDelivr @main 存在分支解析缓存，可能滞后于最新提交：额外请求 GitHub raw
    权威源，若 raw 版本号更高则采用 raw 数据；raw 失败时回退 jsDelivr 结果。
    非 jsDelivr @main 的 URL 只请求单源（用户自定义源自行负责）。
    """
    def fetch(u):
        with urllib.request.urlopen(u, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    data = fetch(url)
    raw = _jsdelivr_to_raw(url)
    if raw:
        try:
            raw_data = fetch(raw)
            if _version_newer(str(raw_data.get('version', '')), str(data.get('version', ''))):
                data = raw_data
        except Exception:
            pass   # raw 不可用时仍用 jsDelivr 结果
    return data


def _fetch_json_store(url, timeout):
    """拉取插件商店清单。商店要的是最新列表，jsDelivr @main 缓存滞后时优先
    raw 权威源；raw 失败回退 jsDelivr。非 jsDelivr @main 单源。"""
    def fetch(u):
        with urllib.request.urlopen(u, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    raw = _jsdelivr_to_raw(url)
    if raw:
        try:
            return fetch(raw)
        except Exception:
            pass
    return fetch(url)


def _read_installed_meta():
    """读取插件安装记录 plugins/.installed.json（不存在则返回 {}）。"""
    if not os.path.isfile(INSTALLED_META_PATH):
        return {}   # 首次运行/尚无记录：正常，不视为错误
    try:
        with open(INSTALLED_META_PATH, 'r', encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception as e:
        _log('插件安装记录读取失败: %s' % e)
        return {}


def _write_installed_meta(meta):
    """写插件安装记录。"""
    try:
        with open(INSTALLED_META_PATH, 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
    except Exception as e:
        _log('插件安装记录写入失败: %s' % e)


def _find_plugin_py(tmp):
    """在解压目录中递归查找 plugin.py，返回其完整路径；找不到返回 None。"""
    for root, dirs, files in os.walk(tmp):
        if 'plugin.py' in files:
            return os.path.join(root, 'plugin.py')
    return None


def _safe_extract_zip(zip_path, dest):
    """安全解压：拒绝 Zip Slip（路径穿越 / 绝对路径 / 盘符 / 符号链接逃逸），
    并限制解压总量与文件数量（zip 炸弹防护）。"""
    real_dest = os.path.realpath(dest)
    total = 0
    count = 0
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            name = m.filename.replace('\\', '/')
            parts = posixpath.normpath(name).split('/')
            if name.startswith('/') or '..' in parts or ':' in name:
                raise ValueError(tr('非法路径: %s') % name)
            if m.is_dir() or not name:
                continue
            count += 1
            total += m.file_size
            if count > MAX_EXTRACT_FILES:
                raise ValueError(tr('压缩包内文件过多'))
            if total > MAX_EXTRACT_TOTAL:
                raise ValueError(tr('解压文件过大（超过 %d MB 限制）') % (MAX_EXTRACT_TOTAL // (1024 * 1024)))
            target = os.path.join(real_dest, *parts)
            if os.path.realpath(target) != os.path.join(real_dest, *parts):
                raise ValueError(tr('非法路径: %s') % name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(m) as src_f, open(target, 'wb') as dst_f:
                shutil.copyfileobj(src_f, dst_f)


def _local_exe_checksum():
    """当前运行程序 exe 的 SHA-256（仅打包模式；源码模式返回空字符串）。"""
    if not getattr(sys, 'frozen', False):
        return ''
    try:
        with open(sys.executable, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()
    except Exception:
        return ''


def _check_update_state(latest, current, mchecksum='', lchecksum=''):
    """主程序更新检测：
    - 'newer':        清单版本号更高
    - 'same_content': 版本号相同但发布内容已变化（checksum 不同）
    - None:           无更新（或清单版本更低 / 未提供清单版本）
    """
    if not latest:
        return None
    if _version_newer(latest, current):
        return 'newer'
    if _version_newer(current, latest):
        return None
    m = str(mchecksum or '').strip().lower()
    l = str(lchecksum or '').strip().lower()
    if m and l and m != l:
        return 'same_content'
    return None


def _plugin_update_available(p, installed_meta=None):
    """判断商店里的插件 p 是否有更新。
    "已安装" = 已加载插件(PLUGIN_NAMES) ∪ 安装记录(plugins/.installed.json)。
    本地版本号优先取已加载插件的 PLUGIN_VERSIONS，回退到安装记录。
    触发条件：
    1) 商店版本号 > 本地已装版本号；
    2) 或商店 checksum（zip 的 SHA-256）与本地安装记录不一致（版本号不变也能检测内容更新）。
    未安装则返回 False。"""
    pid = str(p.get('id', ''))
    if installed_meta is None:
        installed_meta = _read_installed_meta()
    rec = installed_meta.get(pid, {}) if isinstance(installed_meta, dict) else {}
    if pid not in PLUGIN_NAMES and not rec:
        return False
    mver = str(p.get('version', '') or '')
    lver = str(PLUGIN_VERSIONS.get(pid, '') or rec.get('version', '') or '')
    if mver and lver and _version_newer(mver, lver):
        return True
    msum = str(p.get('checksum', '') or '').strip().lower()
    lsum = str(rec.get('checksum', '') or '').strip().lower()
    if msum and lsum and msum != lsum:
        return True
    return False


# ==================== 插件管理窗口 ====================
class PluginManagerWindow:
    def __init__(self, parent):
        self.parent = parent
        self.win = tk.Toplevel(parent.root)
        self.win.title(tr('插件管理'))
        self.win.geometry(WINDOW_MANAGER_SIZE)
        self.win.transient(parent.root)
        self.win.grab_set()
        self.parent._notify_window_created(self.win)
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self.win, padding=6)
        top.pack(fill='x')
        ttk.Button(top, text=tr('打开插件文件夹'), command=self.open_dir).pack(side='left')
        ttk.Button(top, text=tr('添加插件(.zip/.py)'), command=self.add_plugin).pack(side='left', padx=6)
        ttk.Button(top, text=tr('刷新'), command=self.refresh).pack(side='left', padx=6)
        ttk.Label(top, text=tr('插件 = plugins 里的一个文件夹，内含 plugin.py'),
                  foreground='#888').pack(side='left', padx=10)

        cols = ('name', 'version', 'status', 'error')
        self.tree = ttk.Treeview(self.win, columns=cols, show='headings')
        self.tree.heading('name', text=tr('插件名'))
        self.tree.heading('version', text=tr('版本'))
        self.tree.heading('status', text=tr('状态'))
        self.tree.heading('error', text=tr('错误信息'))
        self.tree.column('name', width=150)
        self.tree.column('version', width=70)
        self.tree.column('status', width=70)
        self.tree.column('error', width=260)
        sb = ttk.Scrollbar(self.win, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side='left', fill='both', expand=True, padx=(6, 0), pady=(0, 6))
        sb.pack(side='left', fill='y', pady=(0, 6))

        bottom = ttk.Frame(self.win, padding=6)
        bottom.pack(fill='x')
        ttk.Button(bottom, text=tr('关闭'), command=self.win.destroy).pack(side='right')

    def refresh(self):
        _api, names, errors = self.parent.refresh_plugin_ui()
        self.tree.delete(*self.tree.get_children())
        for name in names:
            self.tree.insert('', 'end', values=(name, PLUGIN_VERSIONS.get(name, ''), tr('已加载'), ''))
        for name, err in errors:
            self.tree.insert('', 'end', values=(name, '', tr('加载失败'), err))
        if not names and not errors:
            self.tree.insert('', 'end', values=(tr('（无插件）'), '', '-', ''))

    def open_dir(self):
        try:
            os.makedirs(PLUGINS_DIR, exist_ok=True)
            os.startfile(PLUGINS_DIR)
        except Exception as e:
            messagebox.showerror(tr('无法打开'), str(e))

    def add_plugin(self):
        path = filedialog.askopenfilename(title=tr('选择插件（.zip 或 .py）'),
                                          filetypes=[(tr('插件'), '*.zip *.py'), (tr('所有文件'), '*.*')])
        if not path:
            return
        try:
            os.makedirs(PLUGINS_DIR, exist_ok=True)
            if path.lower().endswith('.zip'):
                with zipfile.ZipFile(path) as z:
                    tmp = os.path.join(PLUGINS_DIR, '__tmp_import__')
                    if os.path.isdir(tmp):
                        shutil.rmtree(tmp)
                    os.makedirs(tmp, exist_ok=True)
                    _safe_extract_zip(path, tmp)
                    plugin_py = _find_plugin_py(tmp)
                    if not plugin_py:
                        shutil.rmtree(tmp, ignore_errors=True)
                        messagebox.showerror(tr('添加失败'), tr('压缩包里找不到 plugin.py'))
                        return
                    folder_name = os.path.basename(os.path.dirname(plugin_py))
                    target = os.path.join(PLUGINS_DIR, folder_name)
                    if os.path.isdir(target):
                        shutil.rmtree(tmp, ignore_errors=True)
                        messagebox.showinfo(tr('提示'), tr('插件已存在：') + folder_name)
                        return
                    shutil.copytree(os.path.dirname(plugin_py), target)
                    shutil.rmtree(tmp, ignore_errors=True)
            else:
                stem = os.path.splitext(os.path.basename(path))[0]
                target = os.path.join(PLUGINS_DIR, stem)
                os.makedirs(target, exist_ok=True)
                shutil.copy(path, os.path.join(target, 'plugin.py'))
            self.refresh()
            self.parent.status_var.set('插件已添加')
        except Exception as e:
            messagebox.showerror(tr('添加插件失败'), str(e))


# ==================== 插件设置窗口 ====================
class PluginSettingsWindow:
    def __init__(self, parent, only=None):
        """only: 只渲染指定插件（独立设置窗口用）；None=渲染全部插件（原统一窗口）。"""
        self.parent = parent
        self.only = only
        self.win = tk.Toplevel(parent.root)
        self.win.title(tr('插件设置') if only is None else ('%s · 设置' % only))
        self.win.geometry(WINDOW_SETTINGS_SIZE)
        self.win.transient(parent.root)
        if only is None:
            self.win.grab_set()
        self.parent._notify_window_created(self.win)
        self.widgets = {}
        self._settings_inner = None
        self._build()

    def _build(self):
        ttk.Label(self.win, text=tr('改动即时生效并自动保存（无需点保存）'),
                  foreground='#888').pack(anchor='w', padx=8, pady=(6, 2))
        body = ttk.Frame(self.win)
        body.pack(fill='both', expand=True, padx=8, pady=4)
        canvas = tk.Canvas(body, highlightthickness=0)
        sb = ttk.Scrollbar(body, orient='vertical', command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        _win_id = canvas.create_window((0, 0), window=inner, anchor='nw')

        def _sync_inner_width(_e=None):
            # 让 inner 铺满 canvas 可视宽，避免右侧留一大截空白（滚轮/控件都够不到）
            cw = canvas.winfo_width()
            if cw > 20:
                canvas.itemconfigure(_win_id, width=cw)
        canvas.bind('<Configure>', _sync_inner_width)
        canvas.after_idle(_sync_inner_width)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self._settings_inner = inner
        self._fill(inner)
        self._bind_wheel(canvas, inner)   # 补滚轮滚动（此前只能拖滚动条）

        bottom = ttk.Frame(self.win)
        bottom.pack(fill='x', padx=8, pady=6)
        ttk.Button(bottom, text=tr('关闭'), command=self.win.destroy).pack(side='right')

    def _bind_wheel(self, canvas, inner):
        """设置面板滚轮滚动。tkinter 的 <MouseWheel> 事件只发给鼠标悬停的控件
        （子控件不会冒泡到 canvas），因此需对 inner 全部后代递归绑定。
        Windows 用 <MouseWheel>(delta)，Linux 用 <Button-4/5>。"""

        def _on_mw(e):
            num = getattr(e, 'num', None)
            delta = getattr(e, 'delta', 0)
            if num == 4:
                canvas.yview_scroll(-1, 'units')
            elif num == 5:
                canvas.yview_scroll(1, 'units')
            elif delta:
                canvas.yview_scroll(-1 * int(delta / 120), 'units')

        def _bind(w):
            if getattr(w, '_is_gallery', False):
                return  # 横向画廊自行处理滚轮，跳过外层竖向绑定
            w.bind('<MouseWheel>', _on_mw)
            w.bind('<Button-4>', _on_mw)
            w.bind('<Button-5>', _on_mw)
            for c in w.winfo_children():
                _bind(c)

        _bind(inner)
        # canvas 本身也绑：鼠标停在右侧/内容下方空白区时滚轮同样生效
        canvas.bind('<MouseWheel>', _on_mw)
        canvas.bind('<Button-4>', _on_mw)
        canvas.bind('<Button-5>', _on_mw)

    def _fill(self, inner):
        vals = self.parent.settings.get('plugin_values', {})
        for pname in PLUGIN_SETTINGS:
            if self.only is not None and pname != self.only:
                continue
            grp = ttk.LabelFrame(inner, text=pname)
            grp.pack(fill='x', padx=4, pady=4)
            pvals = vals.get(pname, {})
            self.widgets[pname] = {}
            for key, spec in PLUGIN_SETTINGS[pname].items():
                row = ttk.Frame(grp)
                row.pack(fill='x', padx=6, pady=3)
                ttk.Label(row, text=spec['label'], width=18).pack(side='left')
                cur = pvals.get(key, spec['default'])
                kind = spec['kind']
                if kind == 'header':
                    # 分组标题：蓝色标题条，不生成控件、不存值
                    hdr = tk.Label(grp, text=spec['label'], bg='#3b82f6', fg='white',
                                   font=('Microsoft YaHei', 9, 'bold'), anchor='w', padx=8, pady=4)
                    hdr.pack(fill='x', padx=2, pady=(6, 2))
                    hdr._wm_keep_bg = True
                    continue
                if kind == 'file':
                    var = tk.StringVar(value=str(cur))
                    ent = ttk.Entry(row, textvariable=var)
                    ent.pack(side='left', fill='x', expand=True)
                    ttk.Button(row, text=tr('浏览'), command=lambda pn=pname, k=key, v=var: (self._browse(v), self._live(pn, k, v))).pack(side='left', padx=4)
                    self.widgets[pname][key] = ('var', var)
                elif kind == 'select':
                    var = tk.StringVar(value=str(cur))
                    cb = ttk.Combobox(row, textvariable=var, values=spec['options'], state='readonly', width=18)
                    cb.pack(side='left')
                    cb.bind('<<ComboboxSelected>>', lambda _e, pn=pname, k=key, vv=var: self._live(pn, k, vv))
                    self.widgets[pname][key] = ('var', var)
                elif kind == 'bool':
                    var = tk.BooleanVar(value=bool(cur))
                    ttk.Checkbutton(row, variable=var).pack(side='left')
                    # 勾选即时生效（trace 同时捕获鼠标点击与键盘空格）
                    var.trace_add('write', lambda *a, pn=pname, k=key, vv=var: self._live(pn, k, vv))
                    self.widgets[pname][key] = ('var', var)
                elif kind == 'gallery':
                    opts = spec.get('options') or []
                    cur = str(pvals.get(key, spec.get('default', '')))
                    gal = ttk.Frame(row)
                    gal.pack(side='left', fill='x', expand=True)
                    # canvas 与 hsb 直接放 gal（去掉中间 hb 嵌套），side top/bottom 明确上下
                    canvas = tk.Canvas(gal, height=104, highlightthickness=0)
                    canvas._is_gallery = True  # 横向画廊标记：外层竖向滚轮跳过此子树
                    hsb = ttk.Scrollbar(gal, orient='horizontal', command=canvas.xview)
                    inner = ttk.Frame(canvas)
                    _win_id = canvas.create_window((0, 0), window=inner, anchor='nw')
                    def _update_scroll(_c=canvas, _i=inner, _wid=_win_id):
                        # 用实际请求宽度更新 window item 与 scrollregion，
                        # 确保 30 个缩略图都算进滚动范围（否则滚动条滑块占满、像没有滚动条）
                        try:
                            _i.update_idletasks()   # 确保 tile 布局完成后再取宽度
                        except Exception:
                            pass
                        req_w = _i.winfo_reqwidth()
                        req_h = _i.winfo_reqheight()
                        if req_w > 0:
                            _c.itemconfigure(_wid, width=req_w)
                            _c.configure(scrollregion=(0, 0, req_w, req_h))
                    inner.bind('<Configure>', lambda e: _update_scroll())
                    canvas.configure(xscrollcommand=hsb.set)
                    # 先让横向滚动条占住底部再放画布，否则 expand 画布会把滚动条挤到不可见
                    hsb.pack(side='bottom', fill='x')
                    canvas.pack(side='top', fill='x')
                    tiles = []
                    for it in opts:
                        lbl = str(it.get('label', ''))
                        ipath = it.get('image')
                        # 选中判断：优先用 value（相对路径），兼容旧 label
                        selected = ((it.get('value') or lbl) == cur)
                        tile = tk.Frame(inner, bd=2, relief='solid',
                                        bg='#3b82f6' if selected else '#2a2d3a')
                        tile._wm_keep_bg = True   # 主题插件应保留手动背景（选中态蓝色）
                        tile.pack(side='left', padx=3, pady=2)
                        th = tk.Label(tile, text=lbl[:8], fg='#eee', bg=tile['bg'])
                        th._wm_keep_bg = True
                        if ipath and os.path.exists(str(ipath)):
                            try:
                                # 缩略图进程内缓存：5 个槽位画廊复用、重复打开设置窗不再重复解码 2048px 原图
                                ph = self._gallery_thumb(ipath)
                                th.config(image=ph, compound='top')
                            except Exception:
                                pass
                        th.pack(padx=2, pady=2)
                        th.bind('<Button-1>', lambda e, pn=pname, k=key, it=it, t=tile: self._gallery_pick(pn, k, it, t))
                        tile.bind('<Button-1>', lambda e, pn=pname, k=key, it=it, t=tile: self._gallery_pick(pn, k, it, t))
                        tiles.append((tile, it))
                    # 所有 tile pack 完后延迟一帧更新 scrollregion（确保 inner 宽度已算好）
                    canvas.after_idle(_update_scroll)
                    # 画廊区域内滚轮=横向浏览预设（替代外层竖向），递归绑到画布与每个缩略图
                    def _gal_wheel(e, _gc=canvas):
                        _num = getattr(e, 'num', None)
                        _d = getattr(e, 'delta', 0)
                        if _num == 4:
                            _steps = -1
                        elif _num == 5:
                            _steps = 1
                        elif _d:
                            _steps = -1 * int(_d / 120)
                        else:
                            _steps = 0
                        if _steps:
                            _gc.xview_scroll(_steps, 'units')
                            return 'break'
                    def _bind_gal(w):
                        w.bind('<MouseWheel>', _gal_wheel)
                        w.bind('<Button-4>', _gal_wheel)
                        w.bind('<Button-5>', _gal_wheel)
                        for _c in w.winfo_children():
                            _bind_gal(_c)
                    _bind_gal(inner)
                    canvas.bind('<MouseWheel>', _gal_wheel)
                    canvas.bind('<Button-4>', _gal_wheel)
                    canvas.bind('<Button-5>', _gal_wheel)
                    self.widgets[pname][key] = ('gallery', {'tiles': tiles})
                    # 插件声明了 DLC 素材源 -> gallery 下方加「下载更多素材」按钮
                    _dlc = PLUGIN_API.dlc_sources.get(pname)
                    if _dlc:
                        ttk.Button(gal, text=_dlc.get('label', '下载更多素材…'),
                                   command=lambda pn=pname, src=_dlc: self._open_dlc_window(pn, src)
                                   ).pack(side='bottom', pady=4)
                elif kind == 'range':
                    try:
                        cur_f = float(cur)
                    except (TypeError, ValueError):
                        cur_f = float(spec.get('default', 0))
                    var = tk.DoubleVar(value=cur_f)
                    ttk.Scale(row, from_=float(spec.get('min', 0)), to=float(spec.get('max', 100)),
                              variable=var,
                              command=lambda v, pn=pname, k=key, vv=var: self._live(pn, k, vv)).pack(side='left', fill='x', expand=True, padx=6)
                    _add_scale_entry(row, var, float(spec.get('min', 0)), float(spec.get('max', 100)),
                                     lambda v, pn=pname, k=key, vv=var: self._live(pn, k, vv),
                                     fmt='%.1f', width=6).pack(side='left', padx=(0, 4))
                    vlab = ttk.Label(row, text='%.1f' % cur_f, width=6)
                    vlab.pack(side='left')
                    var.trace_add('write', lambda *a, l=vlab, v=var: l.config(text='%.1f' % float(v.get())))
                    self.widgets[pname][key] = ('var', var)
                elif kind == 'number':
                    var = tk.StringVar(value=str(cur))
                    ent = ttk.Entry(row, textvariable=var, width=12)
                    ent.pack(side='left')
                    ent.bind('<KeyRelease>', lambda _e, pn=pname, k=key, vv=var: self._live(pn, k, vv))
                    self.widgets[pname][key] = ('var', var)
                else:
                    var = tk.StringVar(value=str(cur))
                    ent = ttk.Entry(row, textvariable=var)
                    ent.pack(side='left', fill='x', expand=True)
                    ent.bind('<KeyRelease>', lambda _e, pn=pname, k=key, vv=var: self._live(pn, k, vv))
                    self.widgets[pname][key] = ('var', var)

    def _browse(self, var):
        path = filedialog.askopenfilename(title=tr('选择文件'))
        if path:
            var.set(path)

    def _live(self, pname, key, var):
        """设置变化时立即更新内存值并刷新预览（实时预览，无需点保存）"""
        vals = self.parent.settings.setdefault('plugin_values', {}).setdefault(pname, {})
        spec = PLUGIN_SETTINGS[pname][key]
        try:
            if spec['kind'] == 'bool':
                vals[key] = bool(var.get())
            elif spec['kind'] in ('number', 'range'):
                vals[key] = float(var.get())
            else:
                vals[key] = str(var.get())
        except Exception:
            return
        save_config(self.parent.settings)   # 实时落盘，无需点「保存」
        self.parent._schedule_preview()

    def _gallery_thumb(self, ipath, size=(56, 56)):
        """预设缩略图（进程内缓存）。图片水印有 5 个槽位画廊、每个画廊几十张 2048px 原图，
        每次打开设置窗都全尺寸 convert + LANCZOS 缩放会明显卡顿；这里按绝对路径缓存缩小后的
        PIL 图，多个画廊/重复开窗共用、仅首次解码；每个 Tk 控件仍单独建 PhotoImage（由 56px 小图
        创建，开销极小），并统一保引用防 GC 图裂。"""
        cache = getattr(self, '_gal_thumb_cache', None)
        if cache is None:
            cache = self._gal_thumb_cache = {}
        photos = getattr(self, '_gal_photos', None)
        if photos is None:
            photos = self._gal_photos = []
        ap = os.path.abspath(str(ipath))
        thumb = cache.get(ap)
        if thumb is None:
            im = Image.open(ap)
            im.seek(0)
            if im.mode != 'RGBA':                  # 本身已带透明通道的 logo 不再重复全尺寸 convert
                im = im.convert('RGBA')
            im.thumbnail(size, Image.BILINEAR)     # 56px 小图双线性足够、远快于 LANCZOS
            thumb = im
            cache[ap] = thumb
        ph = ImageTk.PhotoImage(thumb)
        photos.append(ph)
        return ph

    def _gallery_pick(self, pname, key, item, tile):
        """点击预设缩略图：高亮选中项 + 实时更新预览"""
        meta = self.widgets[pname][key][1]
        for t, it in meta['tiles']:
            selected = (it is item)
            bg = '#3b82f6' if selected else '#2a2d3a'
            t.config(bg=bg)
            t._wm_keep_bg = True  # 标记：主题插件应保留此手动背景（选中态蓝色）
            for ch in t.winfo_children():
                ch.config(bg=bg)
                ch._wm_keep_bg = True
        lbl = str(item.get('label', ''))
        # 存 value（相对路径）优先；无 value 时回退 label（兼容旧插件）
        val = item.get('value') or ('' if not item.get('image') else lbl)
        self.parent.settings.setdefault('plugin_values', {}).setdefault(pname, {})[key] = val
        self.parent._schedule_preview()

    # ---------- DLC 素材库 ----------
    def _dlc_record_path(self, pname):
        return os.path.join(PLUGINS_DIR, pname, 'downloaded.json')

    def _dlc_load_downloaded(self, pname):
        try:
            with open(self._dlc_record_path(pname), 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def _dlc_save_downloaded(self, pname, data):
        try:
            p = self._dlc_record_path(pname)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _open_dlc_window(self, pname, source):
        """打开 DLC 素材库窗口：拉清单、分类/搜索、按需下载（后台线程）。"""
        win = tk.Toplevel(self.win)
        win.title(tr('DLC 素材库'))
        win.geometry('620x520')
        self.parent._notify_window_created(win)

        top = ttk.Frame(win); top.pack(fill='x', padx=8, pady=6)
        ttk.Label(top, text=source.get('brand', '素材库')).pack(side='left')
        cat_var = tk.StringVar(value='全部')
        cat_combo = ttk.Combobox(top, textvariable=cat_var, state='readonly', width=8)
        cat_combo.pack(side='left', padx=6)
        search_var = tk.StringVar()
        ttk.Entry(top, textvariable=search_var, width=18).pack(side='left', padx=6)

        body = ttk.Frame(win); body.pack(fill='both', expand=True, padx=8, pady=4)
        canvas = tk.Canvas(body, highlightthickness=0)
        sb = ttk.Scrollbar(body, orient='vertical', command=canvas.yview)
        inner = ttk.Frame(canvas)
        _wid = canvas.create_window((0, 0), window=inner, anchor='nw')
        def _upd():
            try:
                inner.update_idletasks()
            except Exception:
                pass
            rw, rh = inner.winfo_reqwidth(), inner.winfo_reqheight()
            if rw > 0:
                canvas.itemconfigure(_wid, width=rw)
                canvas.configure(scrollregion=(0, 0, rw, rh))
        inner.bind('<Configure>', lambda e: _upd())
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')

        status = ttk.Label(win, text=tr('加载中…'))
        status.pack(fill='x', padx=8, pady=4)
        state = {'data': None}

        def _render_list(*_a):
            if not state['data']:
                return
            for w in inner.winfo_children():
                w.destroy()
            cat = cat_var.get()
            q = search_var.get().strip().lower()
            for m in state['data'].get('models', []):
                if cat != '全部' and m.get('category') != cat:
                    continue
                if q and q not in m.get('name', '').lower() and q not in m.get('id', '').lower():
                    continue
                self._render_dlc_item(inner, pname, source, m, state['data'].get('base_url', ''),
                                       state['data'].get('brand', ''), win, status)
            canvas.after_idle(_upd)

        def _load():
            try:
                data = PLUGIN_API.http_get_json(source['manifest_url'], timeout=15)
            except Exception as e:
                win.after(0, lambda: status.config(text=tr('加载失败: ') + str(e)))
                return
            state['data'] = data
            win.after(0, lambda: (cat_combo.configure(
                values=data.get('categories') or ['全部']), _render_list()))

        threading.Thread(target=_load, daemon=True).start()
        cat_var.trace_add('write', _render_list)
        search_var.trace_add('write', _render_list)

    def _render_dlc_item(self, parent, pname, source, model, base_url, brand, win, status):
        """渲染单个 DLC 机型行：已下载打勾 + 名称/分类/大小 + 下载按钮。"""
        fid = str(model.get('id', ''))
        rec = self._dlc_load_downloaded(pname)
        downloaded = fid in rec.get(brand, {})
        row = ttk.Frame(parent); row.pack(fill='x', padx=4, pady=2)
        ttk.Checkbutton(row, variable=tk.BooleanVar(value=downloaded), state='disabled').pack(side='left')
        ttk.Label(row, text=str(model.get('name', fid)), width=24).pack(side='left')
        ttk.Label(row, text=str(model.get('category', '')), width=8, foreground='#888').pack(side='left')
        size_kb = int(model.get('size', 0)) // 1024
        ttk.Label(row, text='%d KB' % size_kb, width=8, foreground='#888').pack(side='left')

        if downloaded:
            ttk.Label(row, text=tr('已下载'), foreground='#2e7d32').pack(side='right', padx=6)
        else:
            btn = ttk.Button(row, text=tr('下载'), width=6,
                             command=lambda: self._dlc_download(pname, source, model, base_url, brand, btn, win, status))
            btn.pack(side='right', padx=6)

    def _dlc_download(self, pname, source, model, base_url, brand, btn, win, status):
        """后台线程下载单个 DLC 素材，完成后记录并刷新（下载过程不卡 UI）。"""
        fid = str(model.get('id', ''))
        fname = str(model.get('file', ''))
        save_dir = os.path.join(PLUGINS_DIR, pname, 'presets', source.get('subdir', ''))
        save_path = os.path.join(save_dir, fname)
        btn.config(state='disabled', text=tr('下载中…'))

        def _do():
            try:
                PLUGIN_API.download_file(base_url + fname, save_path, timeout=30)
            except Exception as e:
                win.after(0, lambda: (status.config(text=tr('下载失败: ') + str(e)),
                                      btn.config(state='normal', text=tr('下载'))))
                return
            rec = self._dlc_load_downloaded(pname)
            rec.setdefault(brand, {})[fid] = {'name': model.get('name', fid), 'file': fname}
            self._dlc_save_downloaded(pname, rec)
            win.after(0, lambda: (status.config(text=tr('已下载: ') + str(model.get('name', fid))),
                                  btn.config(state='disabled', text=tr('已下载'))))
            # 下载完成后刷新插件设置窗口的 gallery（新预设立即出现，不用重启）
            if getattr(self, '_settings_inner', None):
                try:
                    win.after(100, lambda: self._fill(self._settings_inner))
                except Exception:
                    pass

        threading.Thread(target=_do, daemon=True).start()

    def save(self):
        vals = self.parent.settings.setdefault('plugin_values', {})
        for pname, keys in self.widgets.items():
            pvals = vals.setdefault(pname, {})
            for key, (_kind, var) in keys.items():
                spec = PLUGIN_SETTINGS[pname][key]
                if spec['kind'] == 'gallery':
                    continue  # 值在点击缩略图时已实时更新
                if spec['kind'] == 'bool':
                    pvals[key] = bool(var.get())
                elif spec['kind'] in ('number', 'range'):
                    try:
                        pvals[key] = float(var.get())
                    except Exception:
                        pvals[key] = spec['default']
                else:
                    pvals[key] = str(var.get())
        save_config(self.parent.settings)
        self.parent.status_var.set(tr('插件设置已保存'))
        self.parent._schedule_preview()

# ==================== 插件商店窗口 ====================
class PluginStoreWindow:
    def __init__(self, parent):
        self.parent = parent
        self.win = tk.Toplevel(parent.root)
        self.win.title(tr('插件商店'))
        self.win.geometry(WINDOW_STORE_SIZE)
        self.win.transient(parent.root)
        self.win.grab_set()
        self.parent._notify_window_created(self.win)
        self.plugins = []
        self._installing = False       # 防重复点击安装（并发冲突）
        self._installing_pid = ''
        ttk.Label(self.win, text=tr('从插件商店下载并安装插件（安装到 plugins/ 目录，重启或刷新后生效）'),
                  foreground='#888').pack(anchor='w', padx=8, pady=(6, 2))
        self.status = tk.StringVar(value=tr('正在加载插件列表…'))
        ttk.Label(self.win, textvariable=self.status, foreground='#666').pack(anchor='w', padx=8)
        self.box = ttk.Frame(self.win)
        self.box.pack(fill='both', expand=True, padx=8, pady=4)
        bottom = ttk.Frame(self.win)
        bottom.pack(fill='x', padx=8, pady=6)
        ttk.Button(bottom, text=tr('刷新'), command=self.load).pack(side='right')
        ttk.Button(bottom, text=tr('关闭'), command=self.win.destroy).pack(side='right', padx=6)
        self.load()

    def load(self):
        self.status.set(tr('正在加载插件列表…'))
        url = (self.parent.settings.get('plugin_store_url') or '').strip()
        if not url:
            self.status.set(tr('未配置插件商店地址（config.json 的 plugin_store_url）'))
            return
        if url.startswith('http://'):
            self.status.set(tr('仅支持 HTTPS 插件商店地址（plugin_store_url 必须使用 https://）'))
            return
        threading.Thread(target=self._load_worker, args=(url,), daemon=True).start()

    def _load_worker(self, url):
        try:
            data = _fetch_json_store(url, TIMEOUT_STORE_LOAD)
            self.plugins = data.get('plugins', []) if isinstance(data, dict) else []
            self.parent.root.after(0, self._render)
        except Exception as e:
            self.parent.root.after(0, lambda e=e: self.status.set(tr('加载失败：') + str(e)))

    def _render(self):
        for w in self.box.winfo_children():
            w.destroy()
        if not self.plugins:
            self.status.set(tr('商店里暂无插件'))
            return
        self.status.set(tr('共 %d 个插件') % len(self.plugins))
        meta = _read_installed_meta()
        installed = set(PLUGIN_NAMES) | set(meta.keys())   # 已安装 = 已加载 ∪ 安装记录
        for p in self.plugins:
            pid = str(p.get('id', ''))
            row = ttk.LabelFrame(self.box, text=str(p.get('name', pid)))
            row.pack(fill='x', padx=2, pady=3)
            info = 'v%s · %s · %s' % (p.get('version', '?'), p.get('author', ''), p.get('license', ''))
            if p.get('updated_at'):
                info += ' · ' + tr('更新于 ') + str(p['updated_at'])
            ttk.Label(row, text=info, foreground='#888').pack(anchor='w', padx=6)
            ttk.Label(row, text=str(p.get('description', '')), wraplength=560,
                      justify='left').pack(anchor='w', padx=6)
            bar = ttk.Frame(row)
            bar.pack(fill='x', padx=6, pady=2)
            if pid in installed:
                load_failed = pid not in PLUGIN_NAMES          # 有记录但未加载成功
                lver = str(PLUGIN_VERSIONS.get(pid, '') or meta.get(pid, {}).get('version', '') or '')
                if _plugin_update_available(p, meta):
                    if load_failed:
                        ttk.Label(bar, text=(tr('已安装 v%s（加载失败）→ v%s') % (lver, p.get('version', ''))),
                                  foreground='#e23636').pack(side='left')
                    else:
                        ttk.Label(bar, text=(tr('已安装 v%s → v%s') % (lver, p.get('version', ''))),
                                  foreground='#3b82f6').pack(side='left')
                    self._install_button(bar, p, tr('更新'))
                else:
                    if load_failed:
                        ttk.Label(bar, text=(tr('已安装 v%s · 加载失败') % lver) if lver else tr('已安装 · 加载失败'),
                                  foreground='#e23636').pack(side='left')
                        self._install_button(bar, p, tr('重装'))
                    else:
                        ttk.Label(bar, text=(tr('已安装 v%s · 最新') % lver) if lver else tr('已安装 · 最新'),
                                  foreground='#3b82f6').pack(side='left')
            else:
                self._install_button(bar, p, tr('安装'))
            repo = str(p.get('repo', ''))
            if repo:
                ttk.Button(bar, text=tr('打开仓库'), command=lambda pp=repo: os.startfile('https://github.com/' + pp)).pack(side='left', padx=6)

    def _install_button(self, bar, p, text):
        """安装/更新/重装按钮：安装中禁用，当前安装中的插件显示「安装中…」。"""
        if self._installing and self._installing_pid == str(p.get('id', '')):
            ttk.Button(bar, text=tr('安装中…'), state='disabled').pack(side='left', padx=6)
        else:
            ttk.Button(bar, text=text, state='disabled' if self._installing else 'normal',
                       command=lambda pp=p: self.install(pp)).pack(side='left', padx=6)

    def install(self, p):
        if self._installing:
            return
        # 清单未提供 checksum：向后兼容 + 安全提示（主线程弹窗）
        if not str(p.get('checksum', '') or '').strip():
            if not messagebox.askyesno(tr('安装插件'), tr('该插件未提供校验和，来源可信度未知，仍要安装吗？')):
                return
        self._installing = True
        self._installing_pid = str(p.get('id', ''))
        self.status.set(tr('正在下载并安装…'))
        self._render()
        threading.Thread(target=self._install_worker, args=(p,), daemon=True).start()

    def _install_worker(self, p):
        pid = str(p.get('id', ''))
        url = str(p.get('install_url', ''))
        tmp = os.path.join(APP_DIR, '_plugin_tmp')
        staging = None
        bak = None
        try:
            if not url:
                raise ValueError('no install_url')
            if url.startswith('http://'):
                raise ValueError(tr('仅支持 HTTPS 下载地址（install_url 必须使用 https://）'))
            with urllib.request.urlopen(url, timeout=TIMEOUT_PLUGIN_DOWNLOAD) as r:
                data = r.read()
            # 1) 下载校验：与清单 checksum 比对，不一致拒绝安装
            try:
                checksum = hashlib.sha256(data).hexdigest().lower()
            except Exception:
                checksum = ''
            msum = str(p.get('checksum', '') or '').strip().lower()
            if msum and checksum != msum:
                raise ValueError(tr('下载文件校验失败（checksum 不匹配）'))
            if os.path.isdir(tmp):
                shutil.rmtree(tmp)
            os.makedirs(tmp, exist_ok=True)
            zip_path = os.path.join(tmp, 'plugin.zip')
            with open(zip_path, 'wb') as f:
                f.write(data)
            # 2) 解压暂存（含 Zip Slip + 大小/数量防护）
            _safe_extract_zip(zip_path, tmp)
            plugin_py = _find_plugin_py(tmp)
            if not plugin_py:
                raise ValueError(tr('压缩包里没有 plugin.py'))
            folder = os.path.dirname(plugin_py)
            # 3) 原子提交：staging → 旧目录 .bak → 新目录 → 删 .bak（失败恢复 .bak）
            target = os.path.join(PLUGINS_DIR, pid)
            staging = os.path.join(PLUGINS_DIR, '_staging_' + pid)
            bak = os.path.join(PLUGINS_DIR, '_bak_' + pid)
            for d in (staging, bak):
                if os.path.isdir(d):
                    shutil.rmtree(d)
            shutil.copytree(folder, staging)
            try:
                if os.path.isdir(target):
                    os.rename(target, bak)
                os.rename(staging, target)
                if os.path.isdir(bak):
                    shutil.rmtree(bak)
            except Exception:
                if os.path.isdir(bak) and not os.path.isdir(target):
                    try:
                        os.rename(bak, target)
                    except Exception as e2:
                        _log('恢复旧插件目录失败: %s' % e2)
                raise
            # 记录安装信息（版本 / zip 校验和 / 更新时间），用于商店“更新检测”
            meta = _read_installed_meta()
            meta[pid] = {
                'version': str(p.get('version', '') or ''),
                'checksum': checksum,
                'updated_at': str(p.get('updated_at', '') or ''),
                'installed_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            }
            _write_installed_meta(meta)
            shutil.rmtree(tmp, ignore_errors=True)
            self.parent.root.after(0, self._install_done)
        except Exception as e:
            shutil.rmtree(tmp, ignore_errors=True)
            for d in (staging, bak):
                if d and os.path.isdir(d):
                    shutil.rmtree(d, ignore_errors=True)
            self.parent.root.after(0, lambda e=e: self._install_failed(str(e)))

    def _install_done(self):
        self.parent.refresh_plugin_ui()
        self.status.set(tr('安装完成，已刷新插件列表'))
        self._installing = False
        self._installing_pid = ''
        self._render()

    def _install_failed(self, msg):
        self._installing = False
        self._installing_pid = ''
        self.status.set(tr('安装失败：') + msg)
        self._render()


# ==================== 主界面 ====================
def _add_scale_entry(parent, var, lo, hi, cmd, fmt='%.2f', width=6):
    """滑块 + 手动输入框：滑块保留，输入框可精确输入。
    cmd(value) 在滑块拖动或输入提交时调用。防循环：var 变化(trace)更新输入框文本；
    用户输入(Return/FocusOut)反写 var 并钳制到 [lo, hi]。"""
    ent = ttk.Entry(parent, width=width, justify='center')

    def _sync(*_a):                      # var -> entry（滑块/代码改动时回显）
        try:
            txt = fmt % float(var.get())
        except Exception:
            txt = ''
        if ent.get() != txt:
            ent.delete(0, 'end')
            ent.insert(0, txt)

    var.trace_add('write', _sync)

    def _commit(_e=None):                # entry -> var（用户输入提交）
        try:
            v = float(ent.get())
        except (TypeError, ValueError):
            v = float(var.get())
        v = max(float(lo), min(float(hi), v))   # 范围钳制
        if abs(float(var.get()) - v) > 1e-9:
            var.set(v)                    # 触发 _sync 归一化回显
        try:
            cmd(v)
        except Exception:
            pass

    ent.bind('<Return>', _commit)
    ent.bind('<FocusOut>', _commit)
    _sync()   # 初始化回显 var 当前值
    return ent


class App:
    def __init__(self, root):
        self.root = root
        self.settings = load_config()
        set_lang(self.settings.get('language', 'zh'))
        self.photos = []            # [{path,name,raw,checked,meta}]
        self.current_index = None
        self.preview_img = None     # PhotoImage 引用
        self.busy = False
        self.cancel = False
        self.msg_q = queue.Queue()
        self.preview_timer = None
        self.drag_enabled = True   # 拖拽是否可用（_setup_drop 根据实际结果更新）
        try:
            os.makedirs(FONTS_DIR, exist_ok=True)
            os.makedirs(PLUGINS_DIR, exist_ok=True)
        except Exception:
            pass
        self.fonts = photo.available_fonts(FONTS_DIR)

        root.title('camera-watermark v' + APP_VERSION)
        root.geometry(WINDOW_MAIN_SIZE)
        root.minsize(*WINDOW_MAIN_MIN)
        self._build_ui()
        self._bind_settings()
        self._loading = True          # 初始化控件值时不触发保存/重绘
        self._apply_settings_to_widgets()
        self._loading = False
        self._setup_drop()          # 先启用拖拽（更新 drag_enabled），再刷新界面
        self._on_change()
        self.root.after(100, self._poll_queue)
        self._notify_ui_ready()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        root = self.root

        # ===== 菜单栏（保存 self.menubar，供主题插件深色化，修复 P1）=====
        try:
            menubar = tk.Menu(root)
            self.menubar = menubar
            plugin_menu = tk.Menu(menubar, tearoff=0)
            for _pn in sorted(PLUGIN_SETTINGS):
                plugin_menu.add_command(label='%s 设置…' % _pn,
                                        command=lambda pn=_pn: self.open_plugin_settings_one(pn))
            plugin_menu.add_separator()
            plugin_menu.add_command(label=tr('插件商店…'), command=self.open_plugin_store)
            menubar.add_cascade(label=tr('插件'), menu=plugin_menu)
            root.config(menu=menubar)
        except Exception:
            self.menubar = None

        # ===== 顶部工具栏：输入组 / 输出组（分组、间距统一）=====
        toolbar = ttk.Frame(root, padding=(10, 8, 10, 6))
        toolbar.pack(fill='x')
        in_group = ttk.Frame(toolbar)
        in_group.pack(side='left')
        ttk.Button(in_group, text=tr('选择照片文件夹'), command=self.choose_input).pack(side='left')
        self.folder_var = tk.StringVar(value=tr('未选择文件夹'))
        ttk.Label(in_group, textvariable=self.folder_var, foreground='#8a91ad',
                  width=16, anchor='w').pack(side='left', padx=8)
        ttk.Button(in_group, text=tr('选择输出文件夹'), command=self.choose_output).pack(side='left', padx=(8, 2))
        self.output_var = tk.StringVar(value='')
        ttk.Label(in_group, textvariable=self.output_var, foreground='#8a91ad',
                  width=14, anchor='w').pack(side='left', padx=6)
        ttk.Button(in_group, text=tr('打开输出文件夹'), command=self.open_output).pack(side='left')

        # ===== 三栏：左=照片列表 / 中=预览 / 右=水印参数 =====
        paned = ttk.Panedwindow(root, orient='horizontal')
        paned.pack(fill='both', expand=True, padx=10, pady=(0, 6))

        # ---------- 左栏：照片列表（固定初始宽，可拖拽）----------
        left = ttk.Frame(paned, width=490)
        left.pack_propagate(False)          # 锁定固定宽，不被内部 Treeview 撑大
        paned.add(left, weight=0)

        head = ttk.Frame(left)
        head.pack(fill='x', pady=(0, 4))
        self.count_var = tk.StringVar(value=tr('0 张'))
        ttk.Label(head, textvariable=self.count_var).pack(side='left')
        ttk.Button(head, text=tr('全选'), command=lambda: self.set_all_checked(True)).pack(side='right', padx=2)
        ttk.Button(head, text=tr('全不选'), command=lambda: self.set_all_checked(False)).pack(side='right', padx=2)

        fbar = ttk.Frame(left)
        fbar.pack(fill='x', pady=(0, 4))
        self.search_var = tk.StringVar()
        self.search_var.trace_add('write', lambda *a: self._rebuild_list())
        ttk.Entry(fbar, textvariable=self.search_var).pack(side='left', fill='x', expand=True)
        self.sort_var = tk.StringVar(value=tr('文件名'))
        self.sort_var.trace_add('write', lambda *a: self._rebuild_list())
        ttk.Combobox(fbar, textvariable=self.sort_var,
                     values=[tr('文件名'), tr('拍摄时间'), tr('相机')],
                     state='readonly', width=8).pack(side='left', padx=(4, 2))
        self.filter_var = tk.StringVar(value=tr('全部'))
        self.filter_var.trace_add('write', lambda *a: self._rebuild_list())
        ttk.Combobox(fbar, textvariable=self.filter_var, values=[tr('全部'), 'RAW', 'JPG'],
                     state='readonly', width=5).pack(side='left')

        tree_wrap = ttk.Frame(left)
        tree_wrap.pack(fill='both', expand=True)
        self._thumbs = {}
        self._thumb_placeholder = None
        cols = ('check', 'name', 'camera', 'shutter', 'aperture', 'iso', 'size')
        self.tree = ttk.Treeview(tree_wrap, columns=cols, show='tree headings', selectmode='browse')
        heads = {'check': '✓', 'name': '文件名', 'camera': '相机', 'shutter': '快门',
                 'aperture': '光圈', 'iso': 'ISO', 'size': '尺寸'}
        widths = {'check': 32, 'name': 118, 'camera': 78, 'shutter': 50,
                  'aperture': 46, 'iso': 46, 'size': 58}
        minws = {'check': 32, 'name': 90, 'camera': 60, 'shutter': 44,
                 'aperture': 40, 'iso': 40, 'size': 50}
        self.tree.heading('#0', text=tr('缩略图'))
        self.tree.column('#0', width=32, minwidth=32, stretch=False, anchor='center')
        for c in cols:
            self.tree.heading(c, text=tr(heads[c]))
            self.tree.column(c, width=widths[c], minwidth=minws[c],
                             anchor=('center' if c == 'check' else 'w'),
                             stretch=(c == 'name'))
        sb = ttk.Scrollbar(tree_wrap, orient='vertical', command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_wrap, orient='horizontal', command=self.tree.xview)

        def _auto_hsb(lo, hi):
            """横向滚动条仅在列超出可视宽度时出现；全列可见时自动隐藏，不占底部空间。"""
            hsb.set(lo, hi)
            need = float(lo) > 0.0 or float(hi) < 1.0
            mapped = bool(hsb.winfo_ismapped())
            if need and not mapped:
                hsb.pack(side='bottom', fill='x', before=self.tree)   # 恢复到底部
            elif not need and mapped:
                hsb.pack_forget()

        self.tree.configure(yscrollcommand=sb.set, xscrollcommand=_auto_hsb)
        sb.pack(side='right', fill='y')
        hsb.pack(side='bottom', fill='x')
        self.tree.pack(side='left', fill='both', expand=True)
        self.tree.bind('<<TreeviewSelect>>', self._on_select)
        self.tree.bind('<Button-1>', self._on_tree_click)

        # ---------- 中栏：预览（最大化）----------
        center = ttk.Frame(paned)
        paned.add(center, weight=1)
        self.preview_scale = 'fit'
        self._view_x = 0
        self._view_y = 0
        self.compare_mode = False

        # 底部信息条先 pack(side=bottom)，避免被 expand 的 canvas 挤掉
        infobar = ttk.Frame(center)
        infobar.pack(side='bottom', fill='x')
        self.meta_var = tk.StringVar(value='')
        ttk.Label(infobar, textvariable=self.meta_var, foreground='#8a91ad').pack(side='left')

        self.canvas = tk.Canvas(center, bg='#12131b', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<ButtonPress-1>', self._wm_press)
        self.canvas.bind('<B1-Motion>', self._wm_drag)
        self.canvas.bind('<ButtonRelease-1>', self._wm_release)
        self.canvas.bind('<MouseWheel>', self._on_wheel)
        self._dragging = False
        self._drag_mode = None
        self._drag_last_render = 0
        self._pan_x = 0
        self._pan_y = 0
        self._drag_start = (0, 0)
        self._pan_start = (0, 0)

        # 浮动缩放工具条：place 叠在预览顶部居中（不占整行高度）
        zoom_bar = ttk.Frame(center)
        zoom_bar.place(relx=0.5, rely=0.0, y=8, anchor='n')
        ttk.Button(zoom_bar, text=tr('适应窗口'), command=lambda: self._set_zoom('fit')).pack(side='left')
        ttk.Button(zoom_bar, text='100%', command=lambda: self._set_zoom(1.0)).pack(side='left', padx=2)
        ttk.Button(zoom_bar, text='200%', command=lambda: self._set_zoom(2.0)).pack(side='left', padx=2)
        self.zoom_var = tk.DoubleVar(value=100.0)
        self._zoom_slider_guard = False
        ttk.Scale(zoom_bar, from_=25, to=400, variable=self.zoom_var,
                  command=self._on_zoom_slider, length=120).pack(side='left', padx=(8, 2))
        self.zoom_label = ttk.Label(zoom_bar, text='100%', width=6)
        self.zoom_label.pack(side='left')
        self.compare_btn = ttk.Button(zoom_bar, text=tr('按住对比原图'))
        self.compare_btn.pack(side='left', padx=8)
        self.compare_btn.bind('<ButtonPress-1>', lambda e: self._set_compare(True))
        self.compare_btn.bind('<ButtonRelease-1>', lambda e: self._set_compare(False))

        # ---------- 右栏：水印参数（竖排 Notebook；无主题插件时自动回退为顶部横排）----------
        right = ttk.Frame(paned, width=288)
        right.pack_propagate(False)         # 锁定固定宽，不被内部控件撑大
        paned.add(right, weight=0)
        try:
            nb = ttk.Notebook(right, style='Vertical.TNotebook')
        except Exception:
            nb = ttk.Notebook(right)
        nb.pack(fill='both', expand=True)
        self._build_text_tab(nb)
        self._build_style_tab(nb)
        self._build_position_tab(nb)
        self._build_bg_tab(nb)
        self._build_export_tab(nb)
        self._build_plugin_tab(nb)
        # 切换 tab 时刷新插件设置下拉（新装插件即时出现，无需重启）
        nb.bind('<<NotebookTabChanged>>', lambda e: self._rebuild_plugin_settings_menu())
        self.nb = nb

        # ===== 底部状态栏：左侧操作 | 进度 | 右侧(状态 + 检查更新 + 语言 + 主题挂载位) =====
        bottom = ttk.Frame(root, padding=(10, 6))
        bottom.pack(fill='x')
        self.btn_export = ttk.Button(bottom, text=tr('导出水印照片'), command=self.do_export)
        self.btn_export.pack(side='left')
        self.btn_cancel = ttk.Button(bottom, text=tr('取消'), command=self.request_cancel, state='disabled')
        self.btn_cancel.pack(side='left', padx=6)
        self.btn_open_out = ttk.Button(bottom, text=tr('打开输出文件夹'), command=self.open_output, state='disabled')
        self.btn_open_out.pack(side='left', padx=6)

        # 右侧工具区（pack side=right：先放者最靠右）：主题槽 | 语言 | 检查更新
        right_bar = ttk.Frame(bottom)
        right_bar.pack(side='right')
        self.theme_slot = ttk.Frame(right_bar)
        self.theme_slot.pack(side='right', padx=(8, 0))
        # 语言设置（从「导出」tab 移到底部栏）
        langrow = ttk.Frame(right_bar)
        langrow.pack(side='right', padx=8)
        ttk.Label(langrow, text=tr('语言')).pack(side='left', padx=(0, 4))
        self.lang_var = tk.StringVar()
        self.lang_combo = ttk.Combobox(langrow, textvariable=self.lang_var,
                                       values=list(LANGS.values()), state='readonly', width=10)
        self.lang_combo.pack(side='left')
        self.lang_combo.set(LANGS[get_lang()])
        self.lang_combo.bind('<<ComboboxSelected>>', self._on_language_change)
        # 检查更新（从「导出」tab 移来；插件管理/设置/商店在侧边栏「插件」tab）
        ttk.Button(right_bar, text=tr('检查更新'), width=8, command=self.check_update).pack(side='right', padx=2)

        # 状态文字（工具区左侧）
        self.status_var = tk.StringVar(value=tr('就绪'))
        ttk.Label(bottom, textvariable=self.status_var).pack(side='right', padx=10)

        self.progress = ttk.Progressbar(bottom, mode='determinate')
        self.progress.pack(side='left', fill='x', expand=True, padx=8)

    def _build_plugin_tab(self, nb):
        """右栏「插件」tab：插件管理 / 插件设置 / 插件商店（从原导出 tab 迁入，独立成栏）。"""
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text=tr('插件'))
        ttk.Label(f, text=tr('插件已加载: %s') % (', '.join(PLUGIN_NAMES) if PLUGIN_NAMES else '无'),
                  foreground='#888', wraplength=232).pack(anchor='w', pady=(0, 6))
        ttk.Button(f, text=tr('插件管理'), command=self.open_plugin_manager).pack(fill='x', pady=3)
        self.plugin_settings_mb = ttk.Menubutton(f, text=tr('插件设置 ▾'))
        self.plugin_settings_mb.pack(fill='x', pady=3)
        self.plugin_settings_mb.menu = tk.Menu(self.plugin_settings_mb, tearoff=0)
        self.plugin_settings_mb['menu'] = self.plugin_settings_mb.menu
        self._rebuild_plugin_settings_menu()
        ttk.Button(f, text=tr('插件商店'), command=self.open_plugin_store).pack(fill='x', pady=3)
        ttk.Label(f, text=tr('当前版本 v') + APP_VERSION, foreground='#888').pack(anchor='w', pady=(10, 2))
        ttk.Label(f, text=tr('作者：Shiraijikuu　·　AI 协助：OpenAI Codex　·　许可：核心 PolyForm NC 1.0.0；历史版本 MIT'),
                  foreground='#aaa', wraplength=232).pack(anchor='w', pady=2)
    def _build_text_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text=tr('文字'))
        ttk.Label(f, text=tr('模板预设')).pack(anchor='w')
        self.preset_var = tk.StringVar()
        self.preset_combo = ttk.Combobox(f, textvariable=self.preset_var, values=[tr(k) for k in TEMPLATE_PRESETS.keys()], state='readonly')
        self.preset_combo.pack(fill='x', pady=(2, 2))
        self.save_custom_btn = ttk.Button(f, text=tr('保存为自定义模板'), command=self.save_custom_template)
        self.save_custom_btn.pack(anchor='w', pady=(2, 0))
        ttk.Label(f, text=tr('保存后可在预设里选“自定义（可保存）”恢复'), foreground='#888',
                  wraplength=232).pack(anchor='w', pady=(2, 6))
        ttk.Label(f, text=tr('模板（可编辑，换行=多行）')).pack(anchor='w')
        self.template_text = tk.Text(f, height=4, font=('Microsoft YaHei', 10))
        self.template_text.pack(fill='x', pady=(2, 4))
        hint = tr('可用变量：{make} {model} {camera} {shutter} {aperture} {iso} {focal} {lens} {date} {time}')
        extra = ''
        if PLUGIN_API.tokens:
            extra = tr('   插件变量: ') + ' '.join('{%s}' % k for k in PLUGIN_API.tokens)
        ttk.Label(f, text=hint + extra, foreground='#888', wraplength=232).pack(anchor='w')
        ttk.Label(f, text=tr('相机名覆盖（留空=自动识别品牌型号）'),
                  wraplength=232).pack(anchor='w', pady=(6, 2))
        self.override_var = tk.StringVar()
        ttk.Entry(f, textvariable=self.override_var).pack(fill='x')

    def _build_style_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text=tr('样式'))
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('字体')).pack(side='left')
        self.font_var = tk.StringVar()
        names = [n for n, _ in self.fonts]
        if self.settings.get('font_family') not in names and names:
            self.settings['font_family'] = names[0]
        self.font_combo = ttk.Combobox(row, textvariable=self.font_var, values=names, state='readonly')
        self.font_combo.pack(side='left', fill='x', expand=True, padx=6)
        self.font_combo.bind('<Button-1>', lambda _e: self.refresh_fonts())
        frow = ttk.Frame(f)
        frow.pack(fill='x', pady=(2, 0))
        ttk.Button(frow, text=tr('添加字体'), command=self.add_font).pack(side='left')
        ttk.Button(frow, text=tr('字体文件夹'), command=self.open_fonts_dir).pack(side='left', padx=6)
        ttk.Button(f, text=tr('刷新字体'), command=self.refresh_fonts).pack(anchor='w', pady=(4, 0))
        ttk.Label(f, text=tr('放好后点刷新或重启，无需重启也支持子文件夹'), foreground='#888',
                  wraplength=232).pack(anchor='w', pady=(2, 2))
        self.bold_var = tk.BooleanVar()
        ttk.Checkbutton(f, text=tr('加粗'), variable=self.bold_var).pack(anchor='w', pady=4)

        srow = ttk.Frame(f); srow.pack(fill='x', pady=(2, 0))
        ttk.Label(srow, text=tr('水印样式')).pack(side='left')
        self.style_var = tk.StringVar()
        self.style_combo = ttk.Combobox(srow, textvariable=self.style_var, state='readonly')
        self.style_combo.pack(side='left', fill='x', expand=True, padx=6)
        self._refresh_style_choices()
        ttk.Label(f, text=tr('选择插件样式后会叠加在文字水印之上（文字+图片可同时显示）'),
                  foreground='#888', wraplength=232).pack(anchor='w', pady=(2, 0))

        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('字号(%宽)')).pack(side='left')
        self.size_var = tk.DoubleVar()
        ttk.Scale(row, from_=0.5, to=8, variable=self.size_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.size_var, 0.5, 8, lambda v: self._on_change(), fmt='%.1f').pack(side='left', padx=(0, 4))
        self.size_label = ttk.Label(row, text='', width=5)
        self.size_label.pack(side='left')

        row = ttk.Frame(f); row.pack(fill='x', pady=2)
        ttk.Label(row, text=tr('行距')).pack(side='left')
        self.spacing_var = tk.DoubleVar()
        ttk.Scale(row, from_=0, to=1, variable=self.spacing_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.spacing_var, 0, 1, lambda v: self._on_change(), fmt='%.2f').pack(side='left', padx=(0, 4))
        self.spacing_label = ttk.Label(row, text='', width=5)
        self.spacing_label.pack(side='left')

        row = ttk.Frame(f); row.pack(fill='x', pady=2)
        ttk.Label(row, text=tr('参数间距')).pack(side='left')
        self.word_spacing_var = tk.DoubleVar()
        ttk.Scale(row, from_=0, to=3, variable=self.word_spacing_var,
                  command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.word_spacing_var, 0, 3,
                         lambda v: self._on_change(), fmt='%.2f').pack(side='left', padx=(0, 4))
        self.word_spacing_label = ttk.Label(row, text='', width=5)
        self.word_spacing_label.pack(side='left')

        row = ttk.Frame(f); row.pack(fill='x', pady=(4, 0))
        ttk.Label(row, text=tr('文字颜色')).pack(side='left')
        self.text_color_btn = ttk.Button(row, text=tr('选择颜色'), command=self.pick_text_color)
        self.text_color_btn.pack(side='left', padx=6)
        self.text_color_sw = tk.Canvas(row, width=24, height=18, highlightthickness=1, highlightbackground='#999')
        self.text_color_sw.pack(side='left')
        row = ttk.Frame(f); row.pack(fill='x', pady=2)
        ttk.Label(row, text=tr('透明度')).pack(side='left')
        self.text_opacity_var = tk.DoubleVar()
        ttk.Scale(row, from_=0, to=1, variable=self.text_opacity_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.text_opacity_var, 0, 1, lambda v: self._on_change(), fmt='%.2f').pack(side='left', padx=(0, 4))
        self.opacity_label = ttk.Label(row, text='', width=5)
        self.opacity_label.pack(side='left')

    def _build_position_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text=tr('位置'))
        self.anchor_var = tk.IntVar()
        grid = ttk.Frame(f)
        grid.pack(pady=4)
        syms = ['↖', '↑', '↗', '←', '＋', '→', '↙', '↓', '↘']
        self.anchor_btns = []
        for i, s in enumerate(syms):
            b = ttk.Button(grid, text=s, width=4, command=lambda idx=i: self._set_anchor(idx))
            b.grid(row=i // 3, column=i % 3, padx=2, pady=2)
            self.anchor_btns.append(b)

        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('横向偏移%')).pack(side='left')
        self.ox_var = tk.DoubleVar()
        ttk.Scale(row, from_=-50, to=50, variable=self.ox_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.ox_var, -50, 50, lambda v: self._on_change(), fmt='%+.1f').pack(side='left', padx=(0, 4))
        self.ox_label = ttk.Label(row, text='', width=6)
        self.ox_label.pack(side='left')
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('纵向偏移%')).pack(side='left')
        self.oy_var = tk.DoubleVar()
        ttk.Scale(row, from_=-50, to=50, variable=self.oy_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.oy_var, -50, 50, lambda v: self._on_change(), fmt='%+.1f').pack(side='left', padx=(0, 4))
        self.oy_label = ttk.Label(row, text='', width=6)
        self.oy_label.pack(side='left')
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('边距%')).pack(side='left')
        self.margin_var = tk.DoubleVar()
        ttk.Scale(row, from_=0, to=15, variable=self.margin_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.margin_var, 0, 15, lambda v: self._on_change(), fmt='%.1f').pack(side='left', padx=(0, 4))
        self.margin_label = ttk.Label(row, text='', width=6)
        self.margin_label.pack(side='left')

        ttk.Label(f, text=tr('提示：边距=0 时贴底；纵向偏移为正值可把水印推向/超出底边'),
                  foreground='#888', wraplength=232).pack(anchor='w', pady=(4, 0))


    def _build_bg_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text=tr('背景'))
        self.bg_enabled_var = tk.BooleanVar()
        ttk.Checkbutton(f, text=tr('半透明背景条'), variable=self.bg_enabled_var, command=self._on_change).pack(anchor='w')
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('背景颜色')).pack(side='left')
        ttk.Button(row, text=tr('选择'), command=self.pick_bg_color).pack(side='left', padx=6)
        self.bg_color_sw = tk.Canvas(row, width=24, height=18, highlightthickness=1, highlightbackground='#999')
        self.bg_color_sw.pack(side='left')
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('不透明度')).pack(side='left')
        self.bg_opacity_var = tk.DoubleVar()
        ttk.Scale(row, from_=0, to=1, variable=self.bg_opacity_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.bg_opacity_var, 0, 1, lambda v: self._on_change(), fmt='%.2f').pack(side='left', padx=(0, 4))
        self.bg_opacity_label = ttk.Label(row, text='', width=5)
        self.bg_opacity_label.pack(side='left')
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('内边距(×字号)')).pack(side='left')
        self.bg_padding_var = tk.DoubleVar()
        ttk.Scale(row, from_=0, to=2, variable=self.bg_padding_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.bg_padding_var, 0, 2, lambda v: self._on_change(), fmt='%.2f').pack(side='left', padx=(0, 4))
        self.bg_padding_label = ttk.Label(row, text='', width=5)
        self.bg_padding_label.pack(side='left')

        self.outline_var = tk.BooleanVar()
        ttk.Checkbutton(f, text=tr('文字描边'), variable=self.outline_var, command=self._on_change).pack(anchor='w', pady=(8, 0))
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('描边颜色')).pack(side='left')
        ttk.Button(row, text=tr('选择'), command=self.pick_outline_color).pack(side='left', padx=6)
        self.outline_color_sw = tk.Canvas(row, width=24, height=18, highlightthickness=1, highlightbackground='#999')
        self.outline_color_sw.pack(side='left')
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('粗细')).pack(side='left')
        self.outline_width_var = tk.DoubleVar()
        ttk.Scale(row, from_=0.02, to=0.3, variable=self.outline_width_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.outline_width_var, 0.02, 0.3, lambda v: self._on_change(), fmt='%.3f').pack(side='left', padx=(0, 4))
        self.outline_width_label = ttk.Label(row, text='', width=5)
        self.outline_width_label.pack(side='left')

        self.shadow_var = tk.BooleanVar()
        ttk.Checkbutton(f, text=tr('文字阴影'), variable=self.shadow_var, command=self._on_change).pack(anchor='w', pady=(8, 0))
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('阴影强度')).pack(side='left')
        self.shadow_blur_var = tk.DoubleVar()
        ttk.Scale(row, from_=0, to=0.5, variable=self.shadow_blur_var, command=lambda v: self._on_change()).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.shadow_blur_var, 0, 0.5, lambda v: self._on_change(), fmt='%.3f').pack(side='left', padx=(0, 4))
        self.shadow_blur_label = ttk.Label(row, text='', width=5)
        self.shadow_blur_label.pack(side='left')

    def _build_export_tab(self, nb):
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text=tr('导出'))
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('输出格式')).pack(side='left')
        self.format_var = tk.StringVar()
        self.format_combo = ttk.Combobox(row, textvariable=self.format_var, values=[tr(v) for _, v in FORMAT_CHOICES], state='readonly')
        self.format_combo.pack(side='left', fill='x', expand=True, padx=6)
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('JPG质量')).pack(side='left')
        self.quality_var = tk.IntVar()
        ttk.Scale(row, from_=50, to=100, variable=self.quality_var, command=lambda v: None).pack(side='left', fill='x', expand=True, padx=6)
        _add_scale_entry(row, self.quality_var, 50, 100, lambda v: None, fmt='%.0f').pack(side='left', padx=(0, 4))
        self.quality_label = ttk.Label(row, text='', width=5)
        self.quality_label.pack(side='left')
        row = ttk.Frame(f); row.pack(fill='x', pady=(4, 0))
        ttk.Label(row, text=tr('导出比例')).pack(side='left')
        self.export_ratio_var = tk.StringVar()
        self.export_ratio_combo = ttk.Combobox(
            row, textvariable=self.export_ratio_var,
            values=[tr(v) for _k, v in EXPORT_RATIO_CHOICES], state='readonly')
        self.export_ratio_combo.pack(side='left', fill='x', expand=True, padx=6)
        self.preserve_exif_var = tk.BooleanVar()
        ttk.Checkbutton(f, text=tr('导出 JPG 时保留 EXIF 信息'), variable=self.preserve_exif_var).pack(anchor='w', pady=4)
        row = ttk.Frame(f); row.pack(fill='x')
        ttk.Label(row, text=tr('文件名后缀')).pack(side='left')
        self.suffix_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.suffix_var, width=12).pack(side='left', padx=6)
        self.overwrite_var = tk.BooleanVar()
        ttk.Checkbutton(f, text=tr('覆盖已存在文件'), variable=self.overwrite_var).pack(anchor='w', pady=(4, 0))
        ttk.Label(f, text=tr('不覆盖时自动加 (1)(2) 编号'),
                  foreground='#888', wraplength=232).pack(anchor='w', pady=(0, 4))


    # ---------- 设置绑定 ----------
    def _apply_settings_to_widgets(self):
        s = self.settings
        self.template_text.delete('1.0', 'end')
        self.template_text.insert('1.0', s.get('template', ''))
        self.preset_combo.set('')
        self.override_var.set(s.get('camera_override', ''))
        self.font_var.set(s.get('font_family', '微软雅黑'))
        self.bold_var.set(bool(s.get('bold')))
        self.size_var.set(s.get('font_size_pct', 2.2))
        self.spacing_var.set(s.get('line_spacing', 0.35))
        self.word_spacing_var.set(s.get('word_spacing', 0.0))
        self.text_opacity_var.set(s.get('text_opacity', 1.0))
        self.anchor_var.set(s.get('anchor', 7))
        self.ox_var.set(s.get('offset_x_pct', 0))
        self.oy_var.set(s.get('offset_y_pct', 0))
        self.margin_var.set(s.get('margin_pct', 3))
        self.bg_enabled_var.set(bool(s.get('bg_enabled')))
        self.bg_opacity_var.set(s.get('bg_opacity', 0.45))
        self.bg_padding_var.set(s.get('bg_padding', 0.6))
        self.outline_var.set(bool(s.get('outline_enabled')))
        self.outline_width_var.set(s.get('outline_width', 0.06))
        self.shadow_var.set(bool(s.get('shadow_enabled')))
        self.shadow_blur_var.set(s.get('shadow_blur', 0.15))
        fmt = s.get('format', 'jpg')
        labels = dict((tr(v), k) for k, v in FORMAT_CHOICES)
        self.format_var.set(labels.get(fmt, labels.get('jpg', tr('JPG（可保留EXIF）'))))
        ratio_labels = dict((tr(v), k) for k, v in EXPORT_RATIO_CHOICES)
        self.export_ratio_var.set(ratio_labels.get(s.get('export_ratio', 'original'), tr('原比例')))
        self.style_var.set(self._style_labels().get(s.get('style', 'default'), tr('默认')))
        self.quality_var.set(s.get('jpeg_quality', 95))
        self.preserve_exif_var.set(bool(s.get('preserve_exif')))
        self.suffix_var.set(s.get('suffix', '_wm'))
        self.overwrite_var.set(bool(s.get('overwrite')))
        self._update_labels()
        self._update_anchor_buttons()

    def _bind_settings(self):
        self.preset_combo.bind('<<ComboboxSelected>>', self._on_preset)
        # 样式下拉：选择即更新 settings['style'] + 重渲染（与其它下拉一致）
        self.style_combo.bind('<<ComboboxSelected>>', lambda _e: self._on_change())
        self.template_text.bind('<<Modified>>', self._on_template_modified)
        self.override_var.trace_add('write', lambda *a: self._on_change())
        self.font_var.trace_add('write', lambda *a: self._on_change())
        self.bold_var.trace_add('write', lambda *a: self._on_change())
        self.size_var.trace_add('write', lambda *a: self._on_change())
        self.spacing_var.trace_add('write', lambda *a: self._on_change())
        self.text_opacity_var.trace_add('write', lambda *a: self._on_change())
        self.ox_var.trace_add('write', lambda *a: self._on_change())
        self.oy_var.trace_add('write', lambda *a: self._on_change())
        self.margin_var.trace_add('write', lambda *a: self._on_change())
        self.bg_enabled_var.trace_add('write', lambda *a: self._on_change())
        self.bg_opacity_var.trace_add('write', lambda *a: self._on_change())
        self.bg_padding_var.trace_add('write', lambda *a: self._on_change())
        self.outline_var.trace_add('write', lambda *a: self._on_change())
        self.outline_width_var.trace_add('write', lambda *a: self._on_change())
        self.shadow_var.trace_add('write', lambda *a: self._on_change())
        self.shadow_blur_var.trace_add('write', lambda *a: self._on_change())
        self.format_var.trace_add('write', lambda *a: self._on_change())
        self.quality_var.trace_add('write', lambda *a: self._on_change())
        self.preserve_exif_var.trace_add('write', lambda *a: self._on_change())
        self.suffix_var.trace_add('write', lambda *a: self._on_change())
        self.overwrite_var.trace_add('write', lambda *a: self._on_change())
        self.export_ratio_var.trace_add('write', lambda *a: self._on_change())

    def _on_preset(self, _evt=None):
        disp = self.preset_var.get()
        name = disp
        for k in TEMPLATE_PRESETS:
            if tr(k) == disp:
                name = k
                break
        t = TEMPLATE_PRESETS.get(name)
        if name == '自定义（可保存）':
            t = self.settings.get('custom_template', '')
            if not t:
                self.status_var.set('还没有保存过自定义模板：先编辑模板，再点“保存为自定义模板”')
                return
        if t:
            self.template_text.delete('1.0', 'end')
            self.template_text.insert('1.0', t)
            self._on_change()

    def save_custom_template(self):
        t = self.template_text.get('1.0', 'end').strip()
        if not t:
            messagebox.showwarning(tr('提示'), tr('模板不能为空'))
            return
        self.settings['custom_template'] = t
        save_config(self.settings)
        self.status_var.set('已保存自定义模板（可在预设里选“自定义（可保存）”恢复）')

    def _on_template_modified(self, _evt=None):
        if self.template_text.edit_modified():
            self.template_text.edit_modified(False)
            self._on_change()

    def _on_change(self, *_):
        if getattr(self, '_loading', False):
            return
        self._update_labels()
        self._collect_settings()
        save_config(self.settings)
        self._schedule_preview()

    def _collect_settings(self):
        s = self.settings
        s['template'] = self.template_text.get('1.0', 'end').strip()
        s['camera_override'] = self.override_var.get().strip()
        s['font_family'] = self.font_var.get()
        s['bold'] = bool(self.bold_var.get())
        s['font_size_pct'] = float(self.size_var.get())
        s['line_spacing'] = float(self.spacing_var.get())
        s['word_spacing'] = float(self.word_spacing_var.get())
        s['text_opacity'] = float(self.text_opacity_var.get())
        s['anchor'] = int(self.anchor_var.get())
        s['offset_x_pct'] = float(self.ox_var.get())
        s['offset_y_pct'] = float(self.oy_var.get())
        s['margin_pct'] = float(self.margin_var.get())
        s['bg_enabled'] = bool(self.bg_enabled_var.get())
        s['bg_opacity'] = float(self.bg_opacity_var.get())
        s['bg_padding'] = float(self.bg_padding_var.get())
        s['outline_enabled'] = bool(self.outline_var.get())
        s['outline_width'] = float(self.outline_width_var.get())
        s['shadow_enabled'] = bool(self.shadow_var.get())
        s['shadow_blur'] = float(self.shadow_blur_var.get())
        style_labels = self._style_labels()
        s['style'] = style_labels.get(self.style_var.get(), 'default')
        labels = dict((tr(v), k) for k, v in FORMAT_CHOICES)
        s['format'] = labels.get(self.format_var.get(), 'jpg')
        s['jpeg_quality'] = int(self.quality_var.get())
        s['preserve_exif'] = bool(self.preserve_exif_var.get())
        s['suffix'] = self.suffix_var.get().strip()
        s['overwrite'] = bool(self.overwrite_var.get())
        ratio_labels = dict((tr(v), k) for k, v in EXPORT_RATIO_CHOICES)
        s['export_ratio'] = ratio_labels.get(self.export_ratio_var.get(), 'original')


    def _update_labels(self):
        self.size_label.config(text='%.1f' % float(self.size_var.get()))
        self.spacing_label.config(text='%.2f' % float(self.spacing_var.get()))
        self.word_spacing_label.config(text='%.2f' % float(self.word_spacing_var.get()))
        self.opacity_label.config(text='%.2f' % float(self.text_opacity_var.get()))
        self.ox_label.config(text='%+.1f' % float(self.ox_var.get()))
        self.oy_label.config(text='%+.1f' % float(self.oy_var.get()))
        self.margin_label.config(text='%.1f' % float(self.margin_var.get()))
        self.bg_opacity_label.config(text='%.2f' % float(self.bg_opacity_var.get()))
        self.bg_padding_label.config(text='%.1f' % float(self.bg_padding_var.get()))
        self.outline_width_label.config(text='%.2f' % float(self.outline_width_var.get()))
        self.shadow_blur_label.config(text='%.2f' % float(self.shadow_blur_var.get()))
        self.quality_label.config(text='%d' % int(self.quality_var.get()))
        self.text_color_sw.config(bg=self.settings.get('text_color', '#ffffff'))
        self.bg_color_sw.config(bg=self.settings.get('bg_color', '#000000'))
        self.outline_color_sw.config(bg=self.settings.get('outline_color', '#000000'))

    def _update_anchor_buttons(self):
        a = int(self.anchor_var.get())
        for i, b in enumerate(self.anchor_btns):
            b.state(['pressed'] if i == a else ['!pressed'])

    def _set_anchor(self, idx):
        self.anchor_var.set(idx)
        self._on_change()

    def pick_text_color(self):
        c = colorchooser.askcolor(self.settings.get('text_color', '#ffffff'), title=tr('文字颜色'))
        if c and c[1]:
            self.settings['text_color'] = c[1]
            self._update_labels()
            self._schedule_preview()

    def pick_bg_color(self):
        c = colorchooser.askcolor(self.settings.get('bg_color', '#000000'), title=tr('背景颜色'))
        if c and c[1]:
            self.settings['bg_color'] = c[1]
            self._update_labels()
            self._schedule_preview()

    def pick_outline_color(self):
        c = colorchooser.askcolor(self.settings.get('outline_color', '#000000'), title=tr('描边颜色'))
        if c and c[1]:
            self.settings['outline_color'] = c[1]
            self._update_labels()
            self._schedule_preview()

    # ---------- 字体 ----------
    def add_font(self):
        # Tk separates multiple globs with SPACE ('*.ttf *.otf'); semicolon would match nothing
        path = filedialog.askopenfilename(
            title=tr('选择字体文件'),
            filetypes=[('Font files (*.ttf, *.otf, *.ttc)', '*.ttf *.otf *.ttc'),
                       ('TrueType (*.ttf)', '*.ttf'),
                       ('OpenType (*.otf)', '*.otf'),
                       ('Collection (*.ttc)', '*.ttc'),
                       ('All files (*.*)', '*.*')])
        if not path:
            _log('添加字体：取消（未选择文件）')
            return
        try:
            os.makedirs(FONTS_DIR, exist_ok=True)
            name = os.path.basename(path)
            dst = os.path.join(FONTS_DIR, name)
            _log('添加字体：源=%s -> 目标=%s' % (path, dst))
            if os.path.abspath(path) != os.path.abspath(dst):
                shutil.copy(path, dst)                       # 源不是目标才复制（避免 SameFileError）
            if not (os.path.exists(dst) and os.path.getsize(dst) > 0):   # 复制后校验
                raise OSError('字体复制后校验失败（文件不存在或为空）：%s' % dst)
            self.fonts = photo.available_fonts(FONTS_DIR)
            names = [n for n, _ in self.fonts]
            self.font_combo['values'] = names
            self.update_idletasks()
            stem = os.path.splitext(name)[0]                 # 按文件名精确选中，而非盲目取最后一项
            target = next((n for n in names if n.endswith(stem)), None) or (names[-1] if names else None)
            if target:
                self.font_var.set(target)
            self.status_var.set(tr('已添加字体：') + name)
            _log('添加字体成功：%s，列表共 %d 个，选中=%s' % (name, len(names), target))
            self._on_change()
        except Exception as e:
            _log('添加字体失败：%r' % (e,))
            messagebox.showerror(tr('添加字体失败'), str(e))

    def open_fonts_dir(self):
        try:
            os.makedirs(FONTS_DIR, exist_ok=True)
            os.startfile(FONTS_DIR)
        except Exception as e:
            messagebox.showerror(tr('无法打开'), str(e))

    def refresh_fonts(self):
        self.fonts = photo.available_fonts(FONTS_DIR)
        names = [n for n, _ in self.fonts]
        self.font_combo['values'] = names
        if self.font_var.get() not in names and names:
            self.font_var.set(names[0])
        self.status_var.set(tr('字体列表已刷新，共 %d 个') % len(self.fonts))

    # ---------- 插件管理 ----------
    def open_plugin_manager(self):
        PluginManagerWindow(self)

    def open_plugin_settings(self):
        if not PLUGIN_SETTINGS:
            messagebox.showinfo(tr('插件设置'), tr('当前没有插件注册设置项'))
            return
        PluginSettingsWindow(self)

    def _rebuild_plugin_settings_menu(self):
        """重建「导出」tab 的插件设置下拉：逐插件开独立窗 + 汇总窗兜底。"""
        mb = getattr(self, 'plugin_settings_mb', None)
        if mb is None:
            return
        m = mb.menu
        try:
            m.delete(0, 'end')
            for pn in sorted(PLUGIN_SETTINGS):
                m.add_command(label='%s 设置…' % pn,
                              command=lambda x=pn: self.open_plugin_settings_one(x))  # x=pn 闭包绑定
            if PLUGIN_SETTINGS:
                m.add_separator()
            m.add_command(label=tr('全部插件设置（汇总）'), command=self.open_plugin_settings)
        except Exception:
            pass

    def _init_setting_windows(self):
        if not hasattr(self, '_setting_windows'):
            self._setting_windows = {}

    def open_plugin_settings_one(self, pname):
        """独立打开单个插件设置窗口（单例：已打开则提到最前）。"""
        if pname not in PLUGIN_SETTINGS:
            return
        self._init_setting_windows()
        w = self._setting_windows.get(pname)
        if w is not None:
            try:
                if w.winfo_exists():
                    w.lift()
                    w.focus_force()
                    return
            except Exception:
                pass
        PluginSettingsWindow(self, only=pname)
        # 记录窗口：找到刚创建的（最新 Toplevel）
        import tkinter as _tk
        tops = [x for x in self.root.winfo_children() if isinstance(x, _tk.Toplevel)]
        if tops:
            self._setting_windows[pname] = tops[-1]

    def open_plugin_store(self):
        PluginStoreWindow(self)

    def _style_labels(self):
        """返回 {显示名: 样式键}"""
        d = {tr('默认'): 'default'}
        for name, (label, _r, _replaces) in PLUGIN_API.styles.items():
            d[label] = name
        return d

    def _refresh_style_choices(self):
        opts = [tr('默认')] + [label for _n, (label, _r, _replaces) in PLUGIN_API.styles.items()]
        self.style_combo['values'] = opts
        self.style_var.set(self._style_labels().get(self.settings.get('style', 'default'), tr('默认')))

    def _render_with_style(self, img, settings, values, full_size=None, origin=(0, 0), apply_style=True):
        """渲染文字水印 + 插件水印样式。
        - 整图重绘型（replaces=True）：跳过默认文字水印，renderer 直接拿无水印原图
          （如模糊卡片：水印由插件独占绘制，保证前景区域干净）。
        - 兼容型（replaces=False）：先画默认文字水印，renderer 在带水印图上叠加
          （图片水印插件即此类，行为不变）。
        裁剪预览模式（apply_style=False）下跳过插件样式，与现有图片水印一致。"""
        style = settings.get('style', 'default')
        replaces = False
        if style != 'default' and style in PLUGIN_API.styles:
            _label, _renderer, replaces = PLUGIN_API.styles[style]
        # 1) 默认文字水印（整图重绘型跳过，避免重复画默认水印）
        if not (apply_style and replaces):
            out = photo.render_watermark(img, settings, values, fonts_dir=FONTS_DIR,
                                         full_size=full_size, origin=origin)
        else:
            out = img
        # 2) 插件水印样式
        if apply_style and style != 'default' and style in PLUGIN_API.styles:
            _label, renderer, replaces2 = PLUGIN_API.styles[style]
            if replaces2:
                # 整图重绘型主样式（如模糊卡片）：单个插件崩溃不得拖垮整张预览，
                # 回退为仅默认文字水印并提示（避免"水印莫名消失"）。
                try:
                    res = _call_style_renderer(renderer, img, settings, values, img)
                except Exception as e:
                    print('插件样式渲染出错: %s' % e)
                    res = None
            else:
                # 兼容型：renderer 需要带文字水印的图（与旧版一致），此处重新渲染
                wm = photo.render_watermark(img, settings, values, fonts_dir=FONTS_DIR,
                                            full_size=full_size, origin=origin)
                res = _call_style_renderer(renderer, wm, settings, values, img)
            if res is not None:
                out = res
            # 整图重绘型主样式（如模糊卡片）：按插件声明决定是否叠加兼容型叠加样式
            #（如图片水印/品牌 logo）。插件可提供 overlay_setting 开关（默认关），
            # 让"模糊卡片 + logo"变成可选；未声明的旧插件总是叠加（兼容）。
            if replaces2 and apply_style:
                ov_on = True
                ovkey = PLUGIN_API.style_overlay.get(style)
                if ovkey:
                    _pn = PLUGIN_API.style_plugin.get(style, '')
                    ov_on = bool((settings.get('plugin_values') or {}).get(_pn, {})
                                 .get(ovkey, True))
                if ov_on:
                    for _sname, (_l2, _r2, _rep2) in PLUGIN_API.styles.items():
                        if not _rep2:
                            try:
                                _res = _call_style_renderer(_r2, out, settings, values, out)
                                if _res is not None:
                                    out = _res
                            except Exception:
                                pass
        return out

    def _apply_export_hooks(self, img, meta, settings):
        for hook in PLUGIN_API.export_hooks:
            try:
                res = hook(img, meta, settings)
                if res is not None:
                    img = res
            except Exception as e:
                print('插件导出钩子出错: %s' % e)
        return img

    def _refresh_format_choices(self):
        self.format_combo['values'] = [v for _, v in FORMAT_CHOICES]
        cur = self.settings.get('format', 'jpg')
        labels = dict((tr(v), k) for k, v in FORMAT_CHOICES)
        self.format_var.set(labels.get(cur, labels.get('jpg', tr('JPG（可保留EXIF）'))))

    def refresh_plugin_ui(self):
        """插件刷新三连：重载插件 + 刷新样式/格式下拉。返回 (api, names, errors)。"""
        api, names, errors = reload_plugins()
        self._refresh_style_choices()
        self._refresh_format_choices()
        return api, names, errors

    def _notify_ui_ready(self):
        """主界面构建完成后，把 App 实例交给注册了 on_ui_ready 的插件。
        只在启动时调用一次；插件 UI 改动需重启生效。单个插件异常不阻断其余插件。"""
        for hook in list(PLUGIN_API.ui_ready_hooks):
            try:
                hook(self)
            except Exception as e:
                _log('插件 UI 初始化失败: %s' % e)

    def _setup_drop(self):
        """启用把照片文件夹/图片拖进主窗口即可扫描。
        首选 tkinterdnd2（64 位稳定、自带 tkdnd 原生库、打包可靠）；
        失败再回退 windnd（32 位 Python 可用；64 位 windnd 回调可能访问冲突）。"""
        self.drag_enabled = False
        try:
            from tkinterdnd2 import DND_FILES
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind('<<Drop>>', self._on_dnd2_drop)
            self.drag_enabled = True
            _log('拖拽支持已启用（tkinterdnd2）')
            return
        except Exception as e:
            _log('tkinterdnd2 拖拽初始化失败: %s' % e)
        try:
            import windnd
            windnd.hook_dropfiles(self.root, func=self._on_drop)
            self.drag_enabled = True
            _log('拖拽支持已启用（windnd）')
        except Exception as e:
            _log('拖拽支持初始化失败: %s' % e)

    def _on_drop(self, *paths):
        folder = self._resolve_drop_folder(paths)
        if folder:
            self._start_scan(folder)

    def _on_dnd2_drop(self, event):
        """tkinterdnd2 拖放回调：event.data 为路径列表（含空格路径用 {} 包裹）。"""
        data = getattr(event, 'data', '') or ''
        paths = self._parse_dnd_paths(data)
        folder = self._resolve_drop_folder(paths)
        if folder:
            self._start_scan(folder)

    def _parse_dnd_paths(self, data):
        """解析 tkdnd 的路径字符串：普通路径空格分隔，含空格路径用 {} 包裹（纯逻辑，便于测试）。"""
        paths = []
        i = 0
        n = len(data)
        while i < n:
            if data[i] == '{':
                j = data.find('}', i)
                if j == -1:
                    break
                paths.append(data[i + 1:j])
                i = j + 1
            else:
                j = i
                while j < n and data[j] != ' ':
                    j += 1
                if j > i:
                    paths.append(data[i:j])
                i = j + 1
        return [p for p in paths if p]

    def _resolve_drop_folder(self, paths):
        """从拖入路径中解析要扫描的文件夹（纯逻辑，便于测试）。"""
        for p in paths or []:
            if not p:
                continue
            p = str(p).strip('\"').strip()
            if os.path.isdir(p):
                return p
            if os.path.isfile(p):
                return os.path.dirname(p)
        return None

    def _notify_window_created(self, win):
        """动态 Toplevel（插件设置/管理/商店等）创建完成后，把窗口交给注册了
        on_window_created 的插件（如上色）。单个插件异常不阻断其余插件。
        用 after(0) 延迟到 __init__ 返回、窗口内容（_build 等）创建完成后再通知，
        避免窗口还是空壳时就上色（否则内部控件残留默认白底）。"""
        def _dispatch():
            for hook in list(PLUGIN_API.window_created_hooks):
                try:
                    hook(win)
                except Exception as e:
                    _log('插件窗口初始化失败: %s' % e)
        try:
            win.after(0, _dispatch)
        except Exception:
            _dispatch()

    # ---------- 语言切换 ----------
    def _on_language_change(self, _evt=None):
        disp = self.lang_var.get()
        code = None
        for c, d in LANGS.items():
            if d == disp:
                code = c
                break
        if code is None or code == get_lang():
            return
        self.settings['language'] = code
        save_config(self.settings)
        self._relaunch()

    def _relaunch(self):
        try:
            # 关键修复：清掉 PyInstaller onefile 运行时环境变量，否则新 exe 继承后
            # 会被引导器误判为 onefile 子进程，父进程校验失败，报
            # "Failed to start embedded python interpreter!"
            _clean_pyi_env()
            if getattr(sys, 'frozen', False):
                subprocess.Popen([sys.executable])
            else:
                subprocess.Popen([sys.executable, os.path.abspath(__file__)])
        except Exception as e:
            _log('重启程序失败: %s' % e)
        self.root.destroy()

    # ---------- 热更新 ----------
    def check_update(self):
        url = (self.settings.get('update_url') or '').strip()
        if not url:
            messagebox.showinfo(tr('检查更新'),
                                tr('未配置更新地址。\n\n'
                                   '在 config.json 中设置 update_url，例如：\n'
                                   'https://example.com/update.json\n\n'
                                   '清单格式（JSON）：\n'
                                   '{"version":"1.1.0","url":"https://example.com/app.exe","note":"更新说明","checksum":"sha256..."}'))
            return
        self.status_var.set('正在检查更新…')
        threading.Thread(target=self._check_update_worker, args=(url,), daemon=True).start()

    def _check_update_worker(self, url):
        try:
            data = _fetch_json_best(url, TIMEOUT_UPDATE_CHECK)
            latest = str(data.get('version', ''))
            dl_url = data.get('url', '')
            note = data.get('note', '')
            mchecksum = str(data.get('checksum', '') or '').strip().lower()
            self.msg_q.put(('update_result', (latest, dl_url, note, mchecksum)))
        except Exception as e:
            self.msg_q.put(('update_result', (None, None, str(e), '')))

    def _download_update(self, dl_url, version, expected_checksum=''):
        try:
            upd_dir = os.path.join(APP_DIR, 'updates')
            os.makedirs(upd_dir, exist_ok=True)
            target = os.path.join(upd_dir, 'new_version.exe')
            with urllib.request.urlopen(dl_url, timeout=TIMEOUT_UPDATE_DOWNLOAD) as r, open(target, 'wb') as f:
                shutil.copyfileobj(r, f)
            # 下载后校验：清单若带 checksum，则验证下载文件是否一致，避免坏文件覆盖 exe
            if expected_checksum:
                try:
                    with open(target, 'rb') as f:
                        actual = hashlib.sha256(f.read()).hexdigest()
                except Exception:
                    actual = ''
                if actual.lower() != str(expected_checksum).lower():
                    raise ValueError(tr('下载文件校验失败（checksum 不匹配）'))
            self.msg_q.put(('update_downloaded', (version, target)))
        except Exception as e:
            self.msg_q.put(('update_downloaded', (None, str(e))))

    def _apply_update(self, new_exe):
        if not getattr(sys, 'frozen', False):
            messagebox.showinfo(tr('更新'), tr('源码模式：请用新版本文件替换 app.py / photo.py'))
            return
        exe = os.path.join(APP_DIR, os.path.basename(sys.executable))
        if not os.path.exists(exe):
            messagebox.showerror(tr('更新'), tr('找不到当前程序文件：') + exe)
            return
        updater = os.path.join(APP_DIR, 'update.vbs')
        name = os.path.basename(exe)

        def vq(s):
            return '"' + s.replace('"', '""') + '"'

        # VBS：等待 → 结束旧进程 → 复制新 exe → 清掉 PyInstaller 环境变量 →
        #      启动新程序 → 删除脚本
        # 注意：必须清掉 _PYI_* 环境变量，否则新 exe（onefile 引导器）会把自己
        # 当成 PyInstaller 子进程，去校验父进程（wscript.exe）的路径而报
        # "Security validation failure: parent process has different executable"
        log = os.path.join(APP_DIR, 'update_error.log')
        vbs = ('Set fso = CreateObject("Scripting.FileSystemObject")\r\n'
               'Set objShell = CreateObject("WScript.Shell")\r\n'
               'Set logFile = fso.CreateTextFile(' + vq(log) + ', True)\r\n'
               'On Error Resume Next\r\n'
               'WScript.Sleep 1500\r\n'
               'objShell.Run "taskkill /IM ' + name + ' /F", 0, True\r\n'
               'If Err.Number <> 0 Then logFile.WriteLine "taskkill: " & Err.Description : Err.Clear\r\n'
               'fso.CopyFile ' + vq(new_exe) + ', ' + vq(exe) + ', True\r\n'
               'If Err.Number <> 0 Then logFile.WriteLine "copy: " & Err.Description : Err.Clear\r\n'
               'fso.DeleteFile ' + vq(new_exe) + '\r\n'
               'objShell.Environment("PROCESS").Remove("_PYI_PARENT_PROCESS_LEVEL")\r\n'
               'objShell.Environment("PROCESS").Remove("_PYI_ARCHIVE_FILE")\r\n'
               'objShell.Environment("PROCESS").Remove("_PYI_APPLICATION_HOME_DIR")\r\n'
               'logFile.WriteLine "launching: " & ' + vq(exe) + '\r\n'
               'objShell.Run ' + vq(exe) + '\r\n'
               'If Err.Number <> 0 Then logFile.WriteLine "run: " & Err.Description\r\n'
               'logFile.Close\r\n'
               'fso.DeleteFile WScript.ScriptFullName\r\n')
        try:
            with open(updater, 'w', encoding='gbk') as f:
                f.write(vbs)
        except Exception as e:
            messagebox.showerror(tr('更新失败'), str(e))
            return
        # 关键修复：清掉 PyInstaller 运行时环境变量，避免被 wscript 继承后再传给
        # 新 exe，导致新 exe 误以为自己是 onefile 子进程而做父进程校验报错。
        _clean_pyi_env()
        try:
            os.startfile(updater)
        except Exception as e:
            messagebox.showerror(tr('更新失败'), str(e))
            return
        # 给 VBS 一点启动时间再退出本程序
        self.root.after(800, self.root.destroy)

    # ---------- 照片列表 ----------
    def choose_input(self):
        if self.busy:
            return
        folder = filedialog.askdirectory(title=tr('选择包含相机照片的文件夹'))
        if folder:
            self._start_scan(folder)

    def _start_scan(self, folder):
        self.folder_var.set(folder)
        self.photos = []
        self.tree.delete(*self.tree.get_children())
        self.count_var.set('0 张')
        self.busy = True
        self.btn_export.config(state='disabled')
        threading.Thread(target=self._scan_worker, args=(folder,), daemon=True).start()

    def _scan_worker(self, folder):
        found = []
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('$RECYCLE.BIN', 'System Volume Information')]
            for fn in files:
                if photo.is_supported_name(fn):
                    found.append(os.path.join(root, fn))
        found.sort()
        for i, p in enumerate(found):
            meta = photo.read_meta(p)
            self.msg_q.put(('scan_item', (p, meta)))
            if i % 5 == 0:
                self.msg_q.put(('scan_progress', (i + 1, len(found))))
        self.msg_q.put(('scan_done', len(found)))

    def _on_scan_item(self, item):
        path, meta = item
        idx = len(self.photos)
        self.photos.append({'path': path, 'name': os.path.basename(path),
                            'raw': meta.get('raw', False), 'checked': True, 'meta': meta})
        self._insert_row(idx)

    def _on_scan_done(self, total):
        self.busy = False
        self.btn_export.config(state='normal')
        self.count_var.set('%d 张' % len(self.photos))
        self.status_var.set('扫描完成，共 %d 张照片' % total)
        self._start_thumbnails()
        self._rebuild_list()
        if self.photos:
            self.tree.selection_set('0')
            self._on_select()

    def _on_tree_click(self, evt):
        region = self.tree.identify('region', evt.x, evt.y)
        if region == 'cell':
            col = self.tree.identify_column(evt.x)
            if col == '#1':
                iid = self.tree.identify_row(evt.y)
                if iid:
                    idx = int(iid)
                    self.photos[idx]['checked'] = not self.photos[idx]['checked']
                    self.tree.set(iid, 'check', '☑' if self.photos[idx]['checked'] else '☐')

    def _on_select(self, _evt=None):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        self.current_index = idx
        self._load_preview(idx)

    def set_all_checked(self, val):
        for i, ph in enumerate(self.photos):
            ph['checked'] = val
            self.tree.set(str(i), 'check', '☑' if val else '☐')

    # ---------- 列表：搜索 / 排序 / 筛选 / 缩略图 ----------
    def _matches_filters(self, idx, search_text, filter_type):
        """照片 idx 是否通过 搜索+类型筛选（纯逻辑，便于测试）。"""
        ph = self.photos[idx]
        q = (search_text or '').strip().lower()
        if q and q not in ph['name'].lower():
            return False
        if filter_type == 'RAW' and not ph['raw']:
            return False
        if filter_type == 'JPG' and ph['raw']:
            return False
        return True

    def _sorted_indexes(self, indexes, sort_key):
        """按 sort_key（文件名/拍摄时间/相机）排序（纯逻辑）。"""
        if sort_key == '拍摄时间':
            return sorted(indexes, key=lambda i: (self.photos[i]['meta'].get('date_text', ''),
                                                  self.photos[i]['meta'].get('time_text', '')))
        if sort_key == '相机':
            return sorted(indexes, key=lambda i: self.photos[i]['meta'].get('camera_text', ''))
        return sorted(indexes, key=lambda i: self.photos[i]['name'].lower())

    def _rebuild_list(self):
        shown = [i for i in range(len(self.photos))
                 if self._matches_filters(i, self.search_var.get(), self.filter_var.get())]
        shown = self._sorted_indexes(shown, self.sort_var.get())
        self.tree.delete(*self.tree.get_children())
        for idx in shown:
            self._insert_row(idx)
        self.count_var.set('%d / %d 张' % (len(shown), len(self.photos)))
        if self.current_index is not None and self.tree.exists(str(self.current_index)):
            self.tree.selection_set(str(self.current_index))

    def _insert_row(self, idx):
        ph = self.photos[idx]
        check = '☑' if ph['checked'] else '☐'
        size = '%dx%d' % (ph['meta'].get('width', 0), ph['meta'].get('height', 0)) if ph['meta'].get('width') else ''
        name = ('[RAW] ' if ph['raw'] else '') + ph['name']
        self.tree.insert('', 'end', iid=str(idx), image=self._thumbs.get(idx) or self._get_thumb_placeholder(),
                         values=(check, name, ph['meta'].get('camera_text', ''),
                                 ph['meta'].get('shutter_text', ''), ph['meta'].get('aperture_text', ''),
                                 ph['meta'].get('iso_text', ''), size))

    def _get_thumb_placeholder(self):
        if self._thumb_placeholder is None:
            try:
                im = Image.new('RGB', (24, 20), (150, 150, 150))
                self._thumb_placeholder = ImageTk.PhotoImage(im)
            except Exception:
                self._thumb_placeholder = None
        return self._thumb_placeholder

    def _start_thumbnails(self):
        self._thumbs = {}
        if not self.photos:
            return
        snapshot = [(i, ph['path'], (ph.get('meta') or {}).get('orientation')) for i, ph in enumerate(self.photos)]
        threading.Thread(target=self._thumb_worker, args=(snapshot,), daemon=True).start()

    def _thumb_worker(self, snapshot):
        for n, (idx, path, orient) in enumerate(snapshot):
            try:
                img = self._open_oriented(path, orient)
                img.thumbnail((24, 20), Image.LANCZOS)
                self.msg_q.put(('thumb', (idx, img.copy())))
            except Exception:
                self.msg_q.put(('thumb', (idx, None)))
            if n % 8 == 0:
                self.msg_q.put(('thumb_batch', None))

    def _on_thumb(self, idx, pil_img):
        if pil_img is None:
            self._thumbs[idx] = None
        else:
            try:
                self._thumbs[idx] = ImageTk.PhotoImage(pil_img)
            except Exception:
                self._thumbs[idx] = None
        if self.tree.exists(str(idx)):
            self.tree.item(str(idx), image=self._thumbs.get(idx) or self._get_thumb_placeholder())


    # ---------- 预览 ----------
    def _load_preview(self, idx):
        ph = self.photos[idx]
        try:
            img = self._open_oriented(ph['path'], (ph.get('meta') or {}).get('orientation'))
        except Exception as e:
            self.status_var.set('无法打开: %s' % e)
            return
        self._current_preview_full = img
        self.meta_var.set(self._meta_text(ph['meta']))
        self._pan_x = 0
        self._pan_y = 0
        self._render_preview()

    def _meta_text(self, m):
        parts = []
        if m.get('raw'):
            parts.append(tr('RAW 内嵌预览'))
        if m.get('width'):
            parts.append('%dx%d' % (m['width'], m['height']))
        for k in ('camera_text', 'lens_text', 'focal_text', 'shutter_text', 'aperture_text', 'iso_text'):
            if m.get(k):
                parts.append(m[k])
        if m.get('date_text'):
            parts.append(m['date_text'] + (' ' + m['time_text'] if m.get('time_text') else ''))
        return '  ·  '.join(parts)

    def _open_oriented(self, path, orientation=None):
        if photo.is_raw_name(path):
            with open(path, 'rb') as f:
                jpg = photo.extract_embedded_jpeg(f.read())
            if not jpg:
                raise ValueError(tr('RAW 内没有可用的内嵌预览'))
            img = Image.open(__import__('io').BytesIO(jpg)).convert('RGB')
            # RAW 内嵌预览通常不带方向信息，需按 RAW 自身 EXIF 的方向手动转正
            return photo.apply_orientation(img, orientation)
        img = Image.open(path).convert('RGB')
        return ImageOps.exif_transpose(img)

    def _schedule_preview(self):
        if self.preview_timer:
            self.root.after_cancel(self.preview_timer)
        self.preview_timer = self.root.after(80, self._render_preview)

    def _compute_preview_scale(self, cw, ch, ow, oh):
        """计算预览显示倍率（fit=适应窗口并最多放大 2 倍；否则固定 1.0/2.0）。纯逻辑便于测试。"""
        if self.preview_scale == 'fit':
            return min(cw / max(1, ow), ch / max(1, oh), 2.0)
        return float(self.preview_scale)

    def _set_zoom(self, v, pan=None, view=None, defer_render=False):
        """设置缩放。pan 为 None 时回到画面中心（按钮点击）；否则使用指定平移（滚轮以鼠标为中心）。
        view 为 (x, y) 时设置可见区域窗口左上角（原图像素，大放大钳制渲染用）；None 回到全图。
        defer_render=True 供滑块连续拖动：走 80ms 节流合并渲染。"""
        self.preview_scale = v
        if pan is None:
            self._pan_x = 0
            self._pan_y = 0
        else:
            self._pan_x, self._pan_y = pan
        if view is None:
            self._view_x = 0
            self._view_y = 0
        else:
            self._view_x, self._view_y = view
        self._sync_zoom_ui()
        if defer_render:
            self._schedule_preview()
        else:
            self._render_preview()

    def _sync_zoom_ui(self):
        """把当前缩放同步到滑块与百分比标签（guard 防滑块 command 回环）。"""
        try:
            if self.preview_scale == 'fit':
                pct = int(round(self._current_fit_scale() * 100))
            else:
                pct = int(round(float(self.preview_scale) * 100))
            if getattr(self, '_zoom_slider_guard', False):
                return
            self._zoom_slider_guard = True
            try:
                # 滑块值钳到 25~400（fit<25% 时贴最左）；标签始终显示真实百分比
                self.zoom_var.set(max(25, min(400, pct)))
                self.zoom_label.config(text='%d%%' % pct)
            finally:
                self._zoom_slider_guard = False
        except Exception:
            pass

    def _on_zoom_slider(self, val_str):
        """滑块拖动：以画布中心为锚连续缩放（0.25x~4.0x）。guard 防回环。"""
        if getattr(self, '_zoom_slider_guard', False):
            return
        try:
            new = max(0.25, min(4.0, float(val_str) / 100.0))
        except (TypeError, ValueError):
            return
        cw = max(120, self.canvas.winfo_width() - 10)
        ch = max(120, self.canvas.winfo_height() - 10)
        self._zoom_around(cw / 2, ch / 2, new, defer=True)   # 拖动节流：避免连续全量重渲染

    def _current_fit_scale(self):
        """当前 fit 对应的实际缩放比（画布尺寸 x 原图尺寸，上限 2x）。"""
        img = getattr(self, '_current_preview_full', None)
        if img is None:
            return 1.0
        cw = max(120, self.canvas.winfo_width() - 10)
        ch = max(120, self.canvas.winfo_height() - 10)
        return min(cw / max(1, img.width), ch / max(1, img.height), 2.0)

    def _on_wheel(self, evt):
        """滚轮逐级缩放：
        - 0.25 步进，范围 0.25x~4.0x；
        - fit 时向上到"比 fit 大一档"、向下到"比 fit 小一档"（不再突兀跳 100%）；
        - 已到最小 0.25 再向下滚 -> 回到 fit（适应窗口），不会卡死；
        - 以鼠标为中心缩放（保持鼠标下的图像点不动）。"""
        cur = self.preview_scale
        up = evt.delta > 0
        if cur == 'fit':
            fit = self._current_fit_scale()
            if up:
                nxt = math.ceil(fit / 0.25 - 1e-9) * 0.25
                if nxt <= fit + 1e-6:
                    nxt = fit + 0.25
                new = min(4.0, nxt)
            else:
                if fit <= 0.25 + 1e-6:
                    new = 'fit'      # 已 ≤ 最小档：保持适应窗口，避免反向放大
                else:
                    nxt = math.floor(fit / 0.25 + 1e-9) * 0.25
                    if nxt >= fit - 1e-6:
                        nxt = fit - 0.25
                    new = max(0.25, nxt)
        elif up:
            new = min(4.0, float(cur) + 0.25)
        else:
            if float(cur) <= 0.25 + 1e-6:
                new = 'fit'          # 最小档再往下滚 -> 回到适应窗口
            else:
                new = max(0.25, float(cur) - 0.25)
        self._zoom_around(evt.x, evt.y, new)

    def _zoom_around(self, cx, cy, new_scale, defer=False):
        """以画布坐标 (cx, cy) 为中心缩放：保持缩放前该点下的图像内容位置不变。
        大放大时进入"可见区域渲染"：钳制输出尺寸 + 窗口跟随鼠标点。
        defer=True 时合并渲染（供滑块拖动）。"""
        img = getattr(self, '_current_preview_full', None)
        disp = getattr(self, '_preview_disp', None)
        if img is None or disp is None:
            self._set_zoom(new_scale, defer_render=defer)
            return
        _dw, _dh, scale, ox, oy = disp
        if scale <= 0:
            self._set_zoom(new_scale, defer_render=defer)
            return
        vx = getattr(self, '_view_x', 0)
        vy = getattr(self, '_view_y', 0)
        # 缩放前鼠标下的图像坐标（全分辨率，含窗口偏移）
        ix = vx + (cx - ox) / scale
        iy = vy + (cy - oy) / scale
        # 新底图的有效缩放比
        eff = self._current_fit_scale() if new_scale == 'fit' else float(new_scale)
        cw = max(120, self.canvas.winfo_width() - 10)
        ch = max(120, self.canvas.winfo_height() - 10)
        # 新输出尺寸（钳制到画布过扫描，避免放大渲染超大图）
        out_w = min(img.width * eff, cw * PREVIEW_OVERSCAN)
        out_h = min(img.height * eff, ch * PREVIEW_OVERSCAN)
        vw = out_w / eff
        vh = out_h / eff
        ox0 = cw / 2 - out_w / 2
        oy0 = ch / 2 - out_h / 2
        pan_x = getattr(self, '_pan_x', 0)
        pan_y = getattr(self, '_pan_y', 0)
        # 新窗口左上角：使鼠标点 ix/iy 仍显示在画布 (cx, cy)
        nvx = ix - (cx - ox0 - pan_x) / eff
        nvy = iy - (cy - oy0 - pan_y) / eff
        # 钳制窗口在原图内（未钳制时自动归 0 = 全图）
        nvx = max(0.0, min(max(0.0, img.width - vw), nvx))
        nvy = max(0.0, min(max(0.0, img.height - vh), nvy))
        self._set_zoom(new_scale, pan=(pan_x, pan_y), view=(nvx, nvy), defer_render=defer)

    def _apply_pan(self):
        """把当前 _pan_x/_pan_y 应用到画布：只移动图片项 + 更新命中矩形，不重渲染。"""
        item = getattr(self, '_preview_item', None)
        disp = getattr(self, '_preview_disp', None)
        origin = getattr(self, '_preview_origin', None)
        if item is None or disp is None or origin is None:
            self._render_preview()
            return
        disp_w, disp_h, scale, _ox, _oy = disp
        ox0, oy0 = origin
        ox = ox0 + self._pan_x
        oy = oy0 + self._pan_y
        self._preview_disp = (disp_w, disp_h, scale, ox, oy)
        try:
            self.canvas.coords(item, ox + disp_w / 2, oy + disp_h / 2)
        except Exception:
            self._render_preview()
            return
        vx = getattr(self, '_view_x', 0)
        vy = getattr(self, '_view_y', 0)
        # 平移后同步水印命中矩形（图像坐标 -> 画布坐标，含窗口偏移）
        rect = getattr(self, '_wm_rect_img', None)
        if rect:
            self._wm_rect = (ox + (rect[0] - vx) * scale, oy + (rect[1] - vy) * scale,
                             ox + (rect[2] - vx) * scale, oy + (rect[3] - vy) * scale)
        # 平移超出渲染缓冲（渲染图已不能覆盖画布）-> 窗口跟随平移并重渲染
        cw = max(120, self.canvas.winfo_width() - 10)
        ch = max(120, self.canvas.winfo_height() - 10)
        # 方向：item 右移（pan_x>0）露出左侧，窗口应左移保持视觉连续 => vx -= pan_x/scale
        if ox > 0 or oy > 0 or ox + disp_w < cw or oy + disp_h < ch:
            if scale > 0:
                self._view_x -= self._pan_x / scale
                self._view_y -= self._pan_y / scale
            self._pan_x = 0
            self._pan_y = 0
            if getattr(self, '_drag_mode', None) == 'pan':
                # 重渲染后 pan 归零，必须同步拖拽起点到当前鼠标，
                # 否则 _wm_drag 下次用旧起点重算 pan，位移瞬间叠加 -> 突然加速
                self._pan_start = (0, 0)
                pos = getattr(self, '_last_drag_pos', None)
                if pos:
                    self._drag_start = pos
            self._render_preview()

    def _set_compare(self, on):
        self.compare_mode = bool(on)
        self._render_preview()

    def _offset_for_drag(self, anchor, margin_pct, inner_w, inner_h, W, H, tx, ty):
        """把目标水印中心 (tx,ty)（图像坐标）换算为 offset_x/y（保持 anchor 不变）。纯逻辑便于测试。
        offset 可达范围按实际画面边界动态计算：水印中心可到 [margin+inner/2, 尺寸-margin-inner/2]，
        能拖到贴边且不超界（替代旧的固定 ±20 截断——多行水印贴边需要更大的 offset）。"""
        ax = anchor % 3
        ay = anchor // 3
        margin_x = W * margin_pct / 100
        margin_y = H * margin_pct / 100
        if ax == 0:
            bx0 = margin_x
        elif ax == 1:
            bx0 = (W - inner_w) / 2
        else:
            bx0 = W - margin_x - inner_w
        if ay == 0:
            by0 = margin_y
        elif ay == 1:
            by0 = (H - inner_h) / 2
        else:
            by0 = H - margin_y - inner_h
        ox = (tx - inner_w / 2 - bx0) * 100.0 / W
        oy = (ty - inner_h / 2 - by0) * 100.0 / H
        # 动态边界：中心可达 [margin+inner/2, 尺寸-margin-inner/2]
        min_ox = (margin_x - bx0) * 100.0 / W
        max_ox = (W - margin_x - inner_w - bx0) * 100.0 / W
        min_oy = (margin_y - by0) * 100.0 / H
        max_oy = (H - margin_y - inner_h - by0) * 100.0 / H
        if max_ox >= min_ox:
            ox = max(min_ox, min(max_ox, ox))
        else:   # 水印比可用空间大：居中
            ox = (min_ox + max_ox) / 2
        if max_oy >= min_oy:
            oy = max(min_oy, min(max_oy, oy))
        else:
            oy = (min_oy + max_oy) / 2
        return (ox, oy)

    def _wm_press(self, evt):
        rect = getattr(self, '_wm_rect', None)
        if rect and rect[0] <= evt.x <= rect[2] and rect[1] <= evt.y <= rect[3]:
            # hit watermark -> drag watermark
            self._drag_mode = 'watermark'
            self._drag_anchor = int(self.anchor_var.get())
            # 记录拖拽起点（图像坐标）+ 起始 offset，供插件样式增量换算
            disp = getattr(self, '_preview_disp', None)
            img = getattr(self, '_current_preview_full', None)
            if disp and img:
                _dw, _dh, scale, ox, oy = disp
                if scale > 0:
                    vx = getattr(self, '_view_x', 0)
                    vy = getattr(self, '_view_y', 0)
                    self._drag_img_start = (vx + (evt.x - ox) / scale,
                                            vy + (evt.y - oy) / scale)
            self._drag_offset_start = (float(self.settings.get('offset_x_pct', 0.0)),
                                       float(self.settings.get('offset_y_pct', 0.0)))
        else:
            # not on watermark -> pan canvas (reposition after zoom)
            self._drag_mode = 'pan'
            self._drag_start = (evt.x, evt.y)
            self._pan_start = (self._pan_x, self._pan_y)

    def _wm_drag(self, evt):
        mode = getattr(self, '_drag_mode', None)
        if mode is None:
            return
        if mode == 'pan':
            # pan canvas: 直接移动画布上的图片项，秒级跟手，不重渲染
            self._last_drag_pos = (evt.x, evt.y)   # 供缓冲重渲染后同步拖拽起点
            sx, sy = self._drag_start
            px, py = self._pan_start
            self._pan_x = px + (evt.x - sx)
            self._pan_y = py + (evt.y - sy)
            self._apply_pan()
            return
        else:
            # drag watermark: write offset straight into settings,
            # skip save_config during drag (saved on release)
            disp = getattr(self, '_preview_disp', None)
            rect = getattr(self, '_wm_rect_img', None)
            img = getattr(self, '_current_preview_full', None)
            if not disp or not rect or img is None:
                return
            _dw, _dh, scale, ox, oy = disp
            if scale <= 0:
                return
            vx = getattr(self, '_view_x', 0)
            vy = getattr(self, '_view_y', 0)
            ix = vx + (evt.x - ox) / scale
            iy = vy + (evt.y - oy) / scale
            inner_w = rect[2] - rect[0]
            inner_h = rect[3] - rect[1]
            W, H = img.size
            margin = float(self.settings.get('margin_pct', 3.0))
            style = self.settings.get('style', 'default')
            if PLUGIN_API.style_rects.get(style):
                # 插件样式：增量拖拽（从按下位置算增量，跟随鼠标），再按边界约束
                six, siy = getattr(self, '_drag_img_start', (ix, iy))
                sox, soy = getattr(self, '_drag_offset_start', (0.0, 0.0))
                ox_pct = sox + (ix - six) * 100.0 / W
                oy_pct = soy + (iy - siy) * 100.0 / H
                # 边界：当前矩形中心可达范围 = [margin+inner/2, 尺寸-margin-inner/2]
                cx = (rect[0] + rect[2]) / 2
                cy = (rect[1] + rect[3]) / 2
                margin_x = W * margin / 100
                margin_y = H * margin / 100
                min_tx = margin_x + inner_w / 2
                max_tx = W - margin_x - inner_w / 2
                min_ty = margin_y + inner_h / 2
                max_ty = H - margin_y - inner_h / 2
                tx = cx + (ox_pct - sox) / 100.0 * W
                ty = cy + (oy_pct - soy) / 100.0 * H
                if max_tx > min_tx:
                    tx = max(min_tx, min(max_tx, tx))
                if max_ty > min_ty:
                    ty = max(min_ty, min(max_ty, ty))
                ox_pct = sox + (tx - cx) / W * 100.0
                oy_pct = soy + (ty - cy) / H * 100.0
            else:
                # 默认样式：原换算（_offset_for_drag 已改动态边界）
                ox_pct, oy_pct = self._offset_for_drag(self._drag_anchor, margin,
                                                       inner_w, inner_h, W, H, ix, iy)
            self.ox_var.set(ox_pct)
            self.oy_var.set(oy_pct)
            self.settings['offset_x_pct'] = ox_pct
            self.settings['offset_y_pct'] = oy_pct
        # throttle: ~33ms per render (~30fps); state is already updated,
        # release will render the final frame
        now = time.time()
        if now - self._drag_last_render < 0.033:
            return
        self._drag_last_render = now
        self._update_labels()
        self._render_preview()

    def _wm_release(self, _evt=None):
        mode = getattr(self, '_drag_mode', None)
        self._drag_mode = None
        if mode == 'watermark':
            # save final offset + render final frame (covers throttled-out frame)
            self._update_labels()
            self._render_preview()
            try:
                save_config(self.settings)
            except Exception as e:
                _log('save config failed: %s' % e)
        elif mode == 'pan':
            # 平移已实时生效，release 只需确保位置与命中矩形一致
            self._apply_pan()

    def _render_preview(self):
        img = getattr(self, '_current_preview_full', None)
        if img is None:
            # 空状态引导
            self.canvas.delete('all')
            cw = max(120, self.canvas.winfo_width())
            ch = max(120, self.canvas.winfo_height())
            if getattr(self, 'drag_enabled', True):
                guide = tr('把照片文件夹拖进来 / 点上方「选择照片文件夹」')
            else:
                guide = tr('点上方「选择照片文件夹」加载照片')
            self.canvas.create_text(cw // 2, ch // 2,
                                    text=guide,
                                    fill='#888', font=('Microsoft YaHei', 14), justify='center')
            return
        self._collect_settings()
        cw = max(120, self.canvas.winfo_width() - 10)
        ch = max(120, self.canvas.winfo_height() - 10)
        scale = self._compute_preview_scale(cw, ch, img.width, img.height)
        # 输出尺寸钳制：放大超阈值时只渲染"可见区域"到画布过扫描尺寸，
        # 避免渲染 scale x 全图（如 6000x4000 放大 4x = 24000x16000）浪费内存/时间
        target_w = img.width * scale
        target_h = img.height * scale
        max_w = cw * PREVIEW_OVERSCAN
        max_h = ch * PREVIEW_OVERSCAN
        clamped = target_w > max_w or target_h > max_h
        if clamped:
            out_w = max(1, int(max_w))
            out_h = max(1, int(max_h))
            vw = out_w / scale
            vh = out_h / scale
            vx = max(0.0, min(max(0.0, img.width - vw), self._view_x))
            vy = max(0.0, min(max(0.0, img.height - vh), self._view_y))
            self._view_x, self._view_y = vx, vy   # 保留浮点精度，避免连续缩放锚点漂移
            try:
                src_img = img.crop((int(vx), int(vy), int(vx + vw) + 1, int(vy + vh) + 1))
            except Exception:
                src_img = img
        else:
            out_w = max(1, int(target_w))
            out_h = max(1, int(target_h))
            vx = vy = 0
            self._view_x = self._view_y = 0
            src_img = img
        # 缓存"可见区域缩放底图"：缩放/平移一致时复用，避免重复裁剪+缩放
        base_key = (id(img), scale, vx, vy)
        if getattr(self, '_preview_base_key', None) != base_key:
            try:
                self._preview_base = src_img.resize((out_w, out_h), _pick_resize_method(scale))
            except Exception:
                self._preview_base = src_img
            self._preview_base_key = base_key
        base = self._preview_base
        if self.compare_mode:
            out = base  # 对比原图：不画水印层
        else:
            try:
                meta = self.photos[self.current_index]['meta']
                values = build_values(meta, self.settings)
                if clamped:
                    out = self._render_with_style(base, self.settings, values,
                                                  full_size=img.size, origin=(vx, vy), apply_style=False)
                else:
                    out = self._render_with_style(base, self.settings, values)
                    # 导出比例：整图预览时同步裁剪（放大看局部的 clamped 分支不重复裁）
                    out = crop_to_export_ratio(out, self.settings.get('export_ratio', 'original'))
            except Exception as e:
                self.status_var.set('预览渲染失败: %s' % e)
                return
        disp = out
        disp_w, disp_h = disp.size
        ox0 = cw / 2 - disp_w / 2
        oy0 = ch / 2 - disp_h / 2
        self._preview_origin = (ox0, oy0)   # 未平移的左上角（供快速平移计算）
        ox = ox0 + self._pan_x
        oy = oy0 + self._pan_y
        self._preview_disp = (disp_w, disp_h, scale, ox, oy)
        # 水印矩形（图像坐标 + 画布坐标），供拖拽命中检测
        wm_img = None
        wm_canvas = None
        if not self.compare_mode:
            try:
                meta = self.photos[self.current_index]['meta']
                values = build_values(meta, self.settings)
                rectf = PLUGIN_API.style_rects.get(self.settings.get('style', 'default'))
                if rectf:
                    r = rectf(self.settings, values, img.size)   # 插件声明的文字水印矩形（含 offset）
                else:
                    r = photo.watermark_rect(img, self.settings, values)
                if r:
                    wm_img = r
                    wm_canvas = (ox + (r[0] - vx) * scale, oy + (r[1] - vy) * scale,
                                 ox + (r[2] - vx) * scale, oy + (r[3] - vy) * scale)
            except Exception:
                wm_img = None
                wm_canvas = None
        self._wm_rect_img = wm_img
        self._wm_rect = wm_canvas
        self.preview_img = ImageTk.PhotoImage(disp)
        self.canvas.delete('all')
        self._preview_item = self.canvas.create_image(ox + disp_w / 2, oy + disp_h / 2, image=self.preview_img)

    # ---------- 输出 ----------
    def choose_output(self):
        d = filedialog.askdirectory(title=tr('选择水印输出文件夹'))
        if d:
            self.output_var.set(d)
            self.settings['output_folder'] = d
            save_config(self.settings)

    def open_output(self):
        d = self.output_var.get()
        if not d:
            d = self.settings.get('output_folder', '')
        if d and os.path.isdir(d):
            os.startfile(d)

    def request_cancel(self):
        self.cancel = True

    def do_export(self):
        if self.busy:
            return
        self._collect_settings()
        targets = [ph for ph in self.photos if ph.get('checked') and ph.get('meta')]
        if not targets:
            messagebox.showwarning(tr('提示'), tr('没有可导出的照片（请先选择文件夹并等待扫描完成）'))
            return
        outdir = self.output_var.get() or self.settings.get('output_folder', '')
        if not outdir:
            messagebox.showwarning(tr('提示'), tr('请先选择输出文件夹'))
            return
        fmt = self.settings.get('format', 'jpg')
        os.makedirs(outdir, exist_ok=True)
        self.busy = True
        self.cancel = False
        self.btn_export.config(state='disabled')
        self.btn_cancel.config(state='normal')
        self.progress.config(value=0)
        threading.Thread(target=self._export_worker, args=(targets, outdir, fmt), daemon=True).start()

    def _export_worker(self, targets, outdir, fmt):
        s = self.settings
        results = {'success': 0, 'fail': 0, 'skip': 0, 'errors': []}
        try:
            n = len(targets)
            for i, ph in enumerate(targets):
                if self.cancel:
                    results['skip'] += n - i
                    break
                self.msg_q.put(('export_progress', (i + 1, n, ph['name'])))
                try:
                    img = self._open_oriented(ph['path'], (ph.get('meta') or {}).get('orientation'))
                    values = build_values(ph['meta'], s)
                    out = self._render_with_style(img, s, values)
                    out = crop_to_export_ratio(out, s.get('export_ratio', 'original'))
                    out = self._apply_export_hooks(out, ph['meta'], s)
                    base = os.path.splitext(ph['name'])[0]
                    suffix = s.get('suffix', '_wm').replace('\\', '').replace('/', '').replace(':', '').replace('*', '').replace('?', '').replace('"', '').replace('<', '').replace('>', '').replace('|', '')
                    if fmt in PLUGIN_API.formats:
                        spec = PLUGIN_API.formats[fmt]
                        target = self._unique_path(os.path.join(outdir, base + suffix + spec['ext']))
                        spec['save'](out, target, s.get('jpeg_quality', 95), ph['meta'], ph['path'])
                    else:
                        fmts = {'jpg': 'JPEG', 'png': 'PNG', 'webp': 'WEBP', 'bmp': 'BMP'}
                        target = self._unique_path(os.path.join(outdir, base + suffix + '.' + fmt))
                        photo.save_watermarked(ph['path'], target, out, fmt,
                                               s.get('jpeg_quality', 95), ph['meta'],
                                               preserve_exif=s.get('preserve_exif', True))
                    results['success'] += 1
                except Exception as e:
                    results['fail'] += 1
                    results['errors'].append((ph['name'], str(e)))
                    self.msg_q.put(('export_error', (ph['name'], str(e))))
            self.msg_q.put(('export_done', results))
        except Exception as e:
            results['fail'] += 1
            results['errors'].append(('', str(e)))
            self.msg_q.put(('export_done', results))

    def _unique_path(self, target):
        if self.settings.get('overwrite') or not os.path.exists(target):
            return target
        base, ext = os.path.splitext(target)
        i = 1
        while os.path.exists('%s (%d)%s' % (base, i, ext)):
            i += 1
        return '%s (%d)%s' % (base, i, ext)

    # ---------- 消息队列 ----------
    def _poll_queue(self):
        try:
            while True:
                kind, data = self.msg_q.get_nowait()
                if kind == 'scan_item':
                    self._on_scan_item(data)
                elif kind == 'scan_progress':
                    self.count_var.set('%d/%d 张' % (data[0], data[1]))
                elif kind == 'scan_done':
                    self._on_scan_done(data)
                elif kind == 'thumb':
                    self._on_thumb(*data)
                elif kind == 'thumb_batch':
                    pass  # 缩略图分批生成时让出 UI，保持列表响应
                elif kind == 'export_progress':
                    i, n, name = data
                    self.progress.config(value=0 if n == 0 else i * 100 / n)
                    self.status_var.set(tr('%d/%d 张：%s') % (i, n, name))
                elif kind == 'export_error':
                    self.status_var.set('导出失败：%s' % data[1])
                    print(tr('导出失败 %s: %s') % data)
                elif kind == 'update_result':
                    latest, dl_url, note, mchecksum = data
                    if not latest:
                        self.status_var.set('检查更新失败')
                        messagebox.showerror(tr('检查更新失败'), str(note))
                    else:
                        state = _check_update_state(latest, APP_VERSION, mchecksum, _local_exe_checksum())
                        if state is None:
                            self.status_var.set('已是最新版本 v' + APP_VERSION)
                            messagebox.showinfo(tr('检查更新'), tr('当前已是最新版本 v') + APP_VERSION)
                        elif state == 'newer':
                            self.status_var.set('发现新版本 v' + latest)
                            if messagebox.askyesno(tr('发现新版本'), tr('发现新版本 v%s\n%s\n\n是否立即下载更新？') % (latest, note or '')):
                                threading.Thread(target=self._download_update, args=(dl_url, latest, mchecksum), daemon=True).start()
                        else:  # same_content：版本号相同但内容已变化
                            self.status_var.set('发现新版本 v' + APP_VERSION + '（内容已更新）')
                            if messagebox.askyesno(tr('发现新版本'),
                                                   tr('检测到 v%s 有新的更新（发布内容已变化）\n%s\n\n是否立即下载更新？') % (APP_VERSION, note or '')):
                                threading.Thread(target=self._download_update, args=(dl_url, latest, mchecksum), daemon=True).start()
                elif kind == 'update_downloaded':
                    version, target = data
                    if not version:
                        self.status_var.set('下载更新失败')
                        messagebox.showerror(tr('下载更新失败'), str(target))
                    else:
                        self.status_var.set('更新已下载')
                        if messagebox.askyesno(tr('更新下载完成'), tr('新版本 v%s 已下载，是否现在重启完成更新？') % version):
                            self._apply_update(target)
                elif kind == 'export_done':
                    self.busy = False
                    self.btn_export.config(state='normal')
                    self.btn_cancel.config(state='disabled')
                    self.btn_open_out.config(state='normal')
                    if isinstance(data, dict):
                        r = data
                        line = tr('成功 %d · 失败 %d · 跳过 %d') % (r['success'], r['fail'], r['skip'])
                        self.status_var.set(tr('导出完成：') + line)
                        if r['fail']:
                            det = '\n'.join('· %s: %s' % (nm, e) for nm, e in r['errors'][:20])
                            if len(r['errors']) > 20:
                                det += '\n…'
                            messagebox.showwarning(tr('导出完成'),
                                                   tr('成功 %d · 失败 %d · 跳过 %d') % (r['success'], r['fail'], r['skip']) +
                                                   '\n\n' + tr('失败明细：') + '\n' + det)
                        else:
                            messagebox.showinfo(tr('导出完成'), line)
                    else:
                        self.status_var.set('导出出错：%s' % data)
                        messagebox.showerror(tr('导出出错'), str(data))
        except queue.Empty:
            pass
        except ValueError as e:
            # 消息格式异常不致命：记日志并继续轮询
            _log('消息格式错误: %s' % e)
        self.root.after(100, self._poll_queue)


def _create_root():
    """创建主窗口。优先用 tkinterdnd2.TkinterDnD.Tk（自带拖放支持，64 位稳定）。"""
    try:  # Windows：先设 AppUserModelID，任务栏才会显示自定义图标而非默认分组图标
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('shiraijikuu.camera-watermark')
    except Exception:
        pass
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()
    try:  # 窗口标题栏/任务栏，以及所有弹窗(Toplevel)的默认运行时图标
        root.iconbitmap(default=_resource_path(os.path.join('assets', 'cwm.ico')))
    except Exception:
        pass
    return root


def main():
    root = _create_root()
    try:
        style = ttk.Style(root)
        # 竖排侧栏（Vertical.TNotebook 的 tabposition）依赖 clam 主题；本体直接启用，
        # 不再依赖主题插件——未装/禁用主题插件时右栏依旧竖排（主题插件加载后仅覆盖配色）。
        try:
            style.theme_use('clam')
        except Exception:
            style.theme_use('vista')
        try:
            style.configure('Vertical.TNotebook', tabposition='wn')
        except Exception:
            pass
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
