# -*- coding: utf-8 -*-
"""PetBox 软件模式背景管理。

- 默认背景 src/bgc/bgc.png（原素材）
- 内置 4 套简约像素背景（首次运行自动生成到 src/bgc/presets/，无需联网）
- 支持导入本地图片：复制到 config/backgrounds/custom_bg.png，不改动素材目录
- 设置界面直接选择，背景切换不需要修改代码
"""
import os
import shutil

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .config import BG_PATH, CONFIG_DIR, SRC_DIR

# 逻辑分辨率（渲染时等比放大覆盖窗口，保持像素风）
BG_W, BG_H = 640, 400
BLOCK = 8                        # 像素块大小

PRESET_DIR = os.path.join(SRC_DIR, "bgc", "presets")
CUSTOM_DIR = os.path.join(CONFIG_DIR, "backgrounds")
CUSTOM_PATH = os.path.join(CUSTOM_DIR, "custom_bg.png")

# 预设定义：id -> (显示名, 绘制函数)
PRESETS = {}


def _fill(p: QPainter, x: int, y: int, w: int, h: int, color: str):
    p.fillRect(QRect(x, y, w, h), QColor(color))


def _grid_fill(p: QPainter, x: int, y: int, w: int, h: int, color: str):
    """按 BLOCK 对齐填充，保证像素边缘整齐。"""
    _fill(p, x * BLOCK, y * BLOCK, w * BLOCK, h * BLOCK, color)


def _draw_sky_grass(p, sky_top, sky_bot, grass, grass_dark, horizon_row=37):
    """通用结构：纵向两段天空 + 地面。"""
    img = p.device()
    # 天空分带（简化的纵向渐变）
    bands = 6
    c1, c2 = QColor(sky_top), QColor(sky_bot)
    band_h = horizon_row * BLOCK // bands
    for i in range(bands):
        t = i / max(1, bands - 1)
        col = QColor(int(c1.red() + (c2.red() - c1.red()) * t),
                     int(c1.green() + (c2.green() - c1.green()) * t),
                     int(c1.blue() + (c2.blue() - c1.blue()) * t))
        _fill(p, 0, i * band_h, BG_W, band_h + 1, col.name())
    # 地面
    _fill(p, 0, horizon_row * BLOCK, BG_W, BG_H - horizon_row * BLOCK, grass)
    # 地面顶部一条深色边 + 零星草簇
    _fill(p, 0, horizon_row * BLOCK, BG_W, BLOCK, grass_dark)
    return horizon_row


def _cloud(p, x, y, color="#fffdf5"):
    _grid_fill(p, x, y, 3, 1, color)
    _grid_fill(p, x - 1, y + 1, 6, 1, color)


def _sun(p, cx, cy, r, color):
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                _grid_fill(p, cx + dx, cy + dy, 1, 1, color)


def _mountains(p, base_row, peaks, color):
    """peaks: [(中心列, 半径列, 高度行)]，像素三角山。"""
    for cx, rad, hgt in peaks:
        for i in range(hgt):
            w = max(1, round(rad * i / hgt))
            _grid_fill(p, cx - w, base_row - i - 1, w * 2, 1, color)


def _draw_clear(p):
    """晴空草原。"""
    hr = _draw_sky_grass(p, "#5fb4ec", "#b9e2f8", "#7cc36a", "#5da24c")
    _sun(p, 9, 8, 4, "#ffe27a")
    _cloud(p, 50, 9)
    _cloud(p, 66, 15)
    _mountains(p, hr, [(20, 12, 12), (44, 16, 16), (68, 10, 10)], "#8fae97")
    # 小花
    for fx, fc in ((8, "#f28bb0"), (30, "#ffe27a"), (52, "#f28bb0"), (72, "#ffffff")):
        _grid_fill(p, fx, hr + 4, 1, 1, fc)
        _grid_fill(p, fx, hr + 3, 1, 1, "#5da24c")


def _draw_dusk(p):
    """黄昏原野。"""
    hr = _draw_sky_grass(p, "#f2a65a", "#f7d9a0", "#8a9a5b", "#6d7c48")
    _sun(p, 58, 30, 5, "#ff7f50")
    _cloud(p, 14, 10, "#f9c795")
    _mountains(p, hr, [(16, 14, 14), (50, 18, 18)], "#a08568")
    for fx, fc in ((12, "#e85d75"), (40, "#ffcf6b"), (64, "#e85d75")):
        _grid_fill(p, fx, hr + 4, 1, 1, fc)
        _grid_fill(p, fx, hr + 3, 1, 1, "#6d7c48")


def _draw_night(p):
    """夜空星原。"""
    hr = _draw_sky_grass(p, "#141b3d", "#2c3a6b", "#33505f", "#273f4d")
    _sun(p, 62, 9, 4, "#f4f1d8")
    _sun(p, 64, 8, 4, "#2c3a6b")   # 咬出月牙
    # 星星（固定位置，避免随机）
    for sx, sy in ((6, 6), (12, 14), (22, 5), (30, 12), (38, 7),
                   (46, 16), (54, 6), (70, 13), (76, 5)):
        _grid_fill(p, sx, sy, 1, 1, "#fff6b0")
    _mountains(p, hr, [(24, 14, 12), (52, 18, 15)], "#253055")
    for fx in (10, 34, 58):
        _grid_fill(p, fx, hr + 4, 1, 1, "#9fd8ff")
        _grid_fill(p, fx, hr + 3, 1, 1, "#273f4d")


def _draw_mint(p):
    """薄荷田园（马卡龙浅色）。"""
    hr = _draw_sky_grass(p, "#bfe6da", "#e8f8f2", "#a9d9c4", "#7fbda1")
    _sun(p, 66, 8, 4, "#fff3b0")
    _cloud(p, 18, 8, "#ffffff")
    _mountains(p, hr, [(30, 16, 10), (58, 12, 8)], "#bcd8cc")
    # 整齐的小田垄
    for r in range(hr + 3, 49, 3):
        _fill(p, 0, r * BLOCK, BG_W, 2, "#9acbb8")


PRESETS = {
    "clear": ("晴空草原", _draw_clear),
    "dusk": ("黄昏原野", _draw_dusk),
    "night": ("夜空星原", _draw_night),
    "mint": ("薄荷田园", _draw_mint),
}


def preset_path(preset_id: str) -> str:
    return os.path.join(PRESET_DIR, f"{preset_id}.png")


def ensure_presets():
    """生成缺失的预设背景 PNG（幂等，已存在则跳过）。"""
    os.makedirs(PRESET_DIR, exist_ok=True)
    for pid, (_name, draw_fn) in PRESETS.items():
        path = preset_path(pid)
        if os.path.exists(path):
            continue
        img = QImage(BG_W, BG_H, QImage.Format.Format_RGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        draw_fn(p)
        p.end()
        img.save(path, "PNG")


def import_custom(src_path: str) -> bool:
    """把用户选择的本地图片复制为自定义背景。成功返回 True。"""
    img = QImage(src_path)
    if img.isNull():
        return False
    os.makedirs(CUSTOM_DIR, exist_ok=True)
    # 统一存成 PNG，路径稳定；不再引用用户原文件，原文件移动/删除不影响
    return img.save(CUSTOM_PATH, "PNG")


def custom_exists() -> bool:
    return os.path.exists(CUSTOM_PATH)


def resolve_path(source: str) -> str:
    """把配置里的 bg_source 解析成实际图片路径。"""
    if source in PRESETS:
        path = preset_path(source)
        if os.path.exists(path):
            return path
    if source == "custom" and custom_exists():
        return CUSTOM_PATH
    return BG_PATH


def list_choices() -> list[tuple[str, str]]:
    """设置界面里的背景选项 [(source, 显示名)]。"""
    choices = [("default", "默认背景")]
    for pid, (name, _fn) in PRESETS.items():
        choices.append((pid, name))
    choices.append(("custom", "自定义图片" + ("" if custom_exists() else "（未导入）")))
    return choices
