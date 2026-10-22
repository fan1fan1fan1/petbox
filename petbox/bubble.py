# -*- coding: utf-8 -*-
"""PetBox 像素气泡组件。

独立的无边框半透明小窗口，简约像素风：
- 悬浮模式下是独立窗口，定位在宠物头顶上方
- 显示当前时间或用户随手写的短句，停留几秒自动消失，不遮挡操作
- 可重复 show_text 使用同一个实例；自动测量文字大小
"""
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPolygon
from PySide6.QtWidgets import QWidget

from . import theme

MAX_CHARS = 30          # 短句最多 30 个字
MAX_TEXT_WIDTH = 260    # 气泡正文最大宽度，超出自动换行
PAD_X = 12              # 气泡内边距
PAD_Y = 8
TAIL_H = 10             # 底部小尾巴高度


class PixelBubble(QWidget):
    """像素风对话气泡（无边框透明窗口）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.Tool
                            | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self._text = ""
        self._lines = []
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_text(self, anchor_global: QPoint, text: str, duration_s: float = 4.0):
        """在锚点（宠物头顶，全局坐标）上方显示气泡。

        duration_s 秒后自动消失。anchor_global 通常是宠物窗口顶部中点。
        """
        text = (text or "").strip()
        if not text:
            return
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS]
        self._text = text
        self._lines = self._wrap(text)

        fm = QFontMetrics(self._text_font())
        text_w = max((fm.horizontalAdvance(line) for line in self._lines), default=10)
        text_h = fm.height() * len(self._lines)
        w = max(56, text_w + PAD_X * 2)
        h = text_h + PAD_Y * 2 + TAIL_H
        self.resize(w, h)

        # 尾巴尖对准锚点；气泡整体位于锚点上方
        x = int(anchor_global.x()) - w // 2
        y = int(anchor_global.y()) - h
        self._move_clamped(QPoint(x, y))
        self.show()
        self.raise_()

        self._hide_timer.start(int(max(1.5, duration_s) * 1000))

    # ---------- 内部 ----------

    def _text_font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSize(10)
        f.setBold(True)
        return f

    def _wrap(self, text: str) -> list[str]:
        """按像素宽度折行，中文也能正确折。"""
        fm = QFontMetrics(self._text_font())
        lines, cur = [], ""
        for ch in text:
            if ch == "\n":
                lines.append(cur)
                cur = ""
                continue
            if fm.horizontalAdvance(cur + ch) > MAX_TEXT_WIDTH and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur or not lines:
            lines.append(cur)
        return lines

    def _move_clamped(self, pos: QPoint):
        """不要让气泡跑出屏幕。"""
        from PySide6.QtGui import QGuiApplication
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = max(geo.left(), min(pos.x(), geo.right() - self.width() + 1))
        y = max(geo.top(), min(pos.y(), geo.bottom() - self.height() + 1))
        self.move(x, y)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        body = QRect(0, 0, self.width(), self.height() - TAIL_H)

        # 气泡主体：奶油底 + 棕色像素描边（3px 圆角矩形）
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.CREAM_LIGHT))
        p.drawRoundedRect(body, 10, 10)
        p.setBrush(QColor(theme.BROWN))
        p.drawRoundedRect(body.adjusted(0, 0, -1, -1), 10, 10)
        # 挖回内芯，形成描边
        p.setBrush(QColor(theme.CREAM_LIGHT))
        p.drawRoundedRect(body.adjusted(3, 3, -4, -4), 8, 8)

        # 底部小尾巴（像素三角，居中）
        cx = self.width() // 2
        tail = QPolygon([QPoint(cx - 7, body.bottom() - 1),
                         QPoint(cx + 7, body.bottom() - 1),
                         QPoint(cx, body.bottom() + TAIL_H)])
        p.setBrush(QColor(theme.BROWN))
        p.drawPolygon(tail)
        inner_tail = QPolygon([QPoint(cx - 4, body.bottom() - 1),
                               QPoint(cx + 4, body.bottom() - 1),
                               QPoint(cx, body.bottom() + TAIL_H - 3)])
        p.setBrush(QColor(theme.CREAM_LIGHT))
        p.drawPolygon(inner_tail)

        # 正文
        p.setFont(self._text_font())
        p.setPen(QColor(theme.BROWN))
        fm = QFontMetrics(p.font())
        line_h = fm.height()
        total_h = line_h * len(self._lines)
        y = (body.height() - total_h) // 2 + fm.ascent()
        for line in self._lines:
            p.drawText(QRect(0, y - fm.ascent(), self.width(), line_h),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                       line)
            y += line_h
        p.end()
