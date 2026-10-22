# -*- coding: utf-8 -*-
"""PetBox 复选框小图标生成。

用 QPainter 直接画出"黑色粗描边方框 + 粗黑对勾"两张小图，
供 QSS 的 QCheckBox::indicator 使用：
- 未选中：奶油底、黑色粗描边
- 已选中：同上，叠加一个粗黑对勾（不是只把框染绿）

按 2 倍尺寸出图，在高 DPI 屏幕（150% 缩放）上依然锐利。
首次运行自动生成，幂等，不联网。
"""
import os

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from .config import SRC_DIR

UI_DIR = os.path.join(SRC_DIR, "ui")
BOX_PATH = os.path.join(UI_DIR, "box.png")
CHECK_PATH = os.path.join(UI_DIR, "check.png")

PX = 16           # 与 QSS 中 indicator 的 width/height 完全一致
                 # （此 Qt 版本 QSS image 按原始像素绘制、不做缩放）
BORDER = "#1f1f1f"


def _draw_box() -> QImage:
    img = QImage(PX, PX, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    pen = QPen(QColor(BORDER))
    pen.setWidth(2)
    p.setPen(pen)
    p.setBrush(QColor("#fffdf5"))
    p.drawRoundedRect(QRect(2, 2, PX - 4, PX - 4), 3, 3)
    return img, p


def ensure_ui_assets():
    """生成缺失的复选框图标（已存在则跳过）。"""
    os.makedirs(UI_DIR, exist_ok=True)
    if not os.path.exists(BOX_PATH):
        img, p = _draw_box()
        p.end()
        img.save(BOX_PATH, "PNG")
    if not os.path.exists(CHECK_PATH):
        img, p = _draw_box()
        pen = QPen(QColor("#111111"))
        pen.setWidth(2)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        p.setPen(pen)
        # 对勾
        p.drawLine(4, 8, 7, 11)
        p.drawLine(7, 11, 12, 4)
        p.end()
        img.save(CHECK_PATH, "PNG")
