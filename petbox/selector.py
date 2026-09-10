# -*- coding: utf-8 -*-
"""PetBox 模块 1：宠物选择主界面。

展示所有可用宠物的网格卡片，每张卡片循环播放待机动画预览：
- 预览窗口只播放循环待机动画，不开启任何物理拖拽逻辑
- 预览帧采用轻量加载（只裁出待机行），不会把 33 张精灵大图常驻内存
- 单击选中，双击直接启动悬浮宠物
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .pet_loader import CELL_H, CELL_W, ROW_IDLE, ROW_WAITING, PetLoadError

PREVIEW_SIZE = (120, 130)       # 预览帧显示尺寸
CARD_W, CARD_H = 236, 246
CARD_FPS = 6.0


def load_preview_frames(folder: str) -> list[QPixmap]:
    """轻量加载待机预览帧：读完精灵表裁出待机行后立刻释放大图。"""
    import json
    import os

    sheet_path = None
    for ext in (".webp", ".png"):
        p = os.path.join(folder, "spritesheet" + ext)
        if os.path.exists(p):
            sheet_path = p
            break
    if sheet_path is None:
        raise PetLoadError(f"缺少精灵图 spritesheet.webp：{os.path.basename(folder)}")

    img = QImage(sheet_path)
    if img.isNull():
        raise PetLoadError(f"精灵图加载失败：{os.path.basename(folder)}")

    rows = max(1, round(img.height() / CELL_H))
    idle_row = ROW_IDLE

    def row_frames(row: int) -> int:
        cnt = 0
        for c in range(8):
            cell = img.copy(c * CELL_W, row * CELL_H, CELL_W, CELL_H)
            if not _cell_empty(cell):
                cnt += 1
            elif cnt:
                break
        return cnt

    n = row_frames(idle_row)
    if n == 0 and rows > ROW_WAITING:
        idle_row = ROW_WAITING
        n = row_frames(idle_row)
    if n == 0:
        n = 1

    frames = []
    for c in range(n):
        cell = img.copy(c * CELL_W, idle_row * CELL_H, CELL_W, CELL_H)
        pm = QPixmap.fromImage(cell.scaled(
            PREVIEW_SIZE[0], PREVIEW_SIZE[1],
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))
        frames.append(pm)
    return frames


def _cell_empty(cell: QImage) -> bool:
    for y in range(0, cell.height(), 4):
        for x in range(0, cell.width(), 4):
            if cell.pixelColor(x, y).alpha() != 0:
                return False
    return True


class PreviewCard(QFrame):
    """宠物卡片：循环播放待机动画，无物理拖拽。"""

    def __init__(self, assets_info: dict, parent=None):
        super().__init__(parent)
        self.pet_id = assets_info["id"]
        self.name = assets_info["display_name"]
        self.folder = assets_info["folder"]
        self.setObjectName("petCard")
        self.setFixedSize(CARD_W, CARD_H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._selected = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(4)

        self.preview = QLabel(self)
        self.preview.setFixedSize(CARD_W - 28, CARD_H - 76)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)

        self.name_label = QLabel(self.name, self)
        self.name_label.setObjectName("cardName")
        self.name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.name_label)

        self._frames = []
        self._idx = 0
        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / CARD_FPS))
        self._timer.timeout.connect(self._next_frame)
        self._load()

        self._apply_style()

    def _load(self):
        """加载预览帧；失败的卡片显示占位提示，不影响其他宠物。"""
        try:
            self._frames = load_preview_frames(self.folder)
        except Exception:
            self._frames = []
            self.preview.setText("素材缺失")
            self.preview.setStyleSheet("color:#b4542a;font-size:13px;background:transparent;")
            return
        if self._frames:
            self.preview.setPixmap(self._frames[0])
            self._timer.start()

    def _next_frame(self):
        if not self._frames:
            self._timer.stop()
            return
        self._idx = (self._idx + 1) % len(self._frames)
        self.preview.setPixmap(self._frames[self._idx])

    def set_selected(self, on: bool):
        self._selected = on
        self._apply_style()

    def _apply_style(self):
        self.setProperty("selected", "true" if self._selected else "false")
        # 强制重新应用 QSS 中的 [selected] 状态样式
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            w = self
            while w is not None and not isinstance(w, PetSelector):
                w = w.parentWidget()
            if w is not None:
                w.launch_floating()


class PetSelector(QWidget):
    """宠物选择主界面。"""

    def __init__(self, pets: list[dict], parent=None):
        """pets: [{'id','display_name','folder'}]，由 App 传入（已过滤损坏项）。"""
        super().__init__(parent)
        self.setObjectName("selectorRoot")
        self.setWindowTitle("PetBox · 选择你的宠物")
        self.resize(880, 640)
        self.setMinimumSize(620, 460)
        from . import theme
        self.setStyleSheet(theme.SELECTOR_QSS + theme.CARD_QSS)
        self._theme = theme
        self._cards: list[PreviewCard] = []
        self._selected_id = None
        self._build_ui(pets)

    def _build_ui(self, pets: list[dict]):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 22)
        root.setSpacing(14)

        title = QLabel("选择你的宠物", self)
        title.setObjectName("title")
        root.addWidget(title)
        tip = QLabel("单击选中，双击或点击下方按钮进入对应模式", self)
        tip.setObjectName("tip")
        root.addWidget(tip)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget(scroll)
        self._grid = QGridLayout(inner)
        self._grid.setContentsMargins(4, 4, 4, 4)
        self._grid.setSpacing(14)
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        for info in pets:
            card = PreviewCard(info, inner)
            card.installEventFilter(self)
            self._cards.append(card)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.btn_float = QPushButton("启动悬浮宠物", self)
        self.btn_float.setFixedSize(170, 44)
        self.btn_float.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_float.setStyleSheet(self._theme.BTN_PRIMARY_QSS)
        self.btn_float.clicked.connect(self.launch_floating)
        btn_row.addWidget(self.btn_float)

        self.btn_stage = QPushButton("进入软件模式", self)
        self.btn_stage.setFixedSize(170, 44)
        self.btn_stage.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stage.setStyleSheet(self._theme.BTN_SECONDARY_QSS)
        self.btn_stage.clicked.connect(self.launch_stage)
        btn_row.addWidget(self.btn_stage)
        btn_row.addStretch(1)
        root.addLayout(btn_row)

        self._relayout()

    def _relayout(self):
        """把卡片排进网格（自适应列数）。"""
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        cols = max(2, (self.width() - 60) // (CARD_W + 14))
        for i, card in enumerate(self._cards):
            card.setParent(self._grid.parentWidget())
            self._grid.addWidget(card, i // cols, i % cols,
                                 Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            if self._selected_id and card.pet_id == self._selected_id:
                card.set_selected(True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    # ---- 事件 ----

    def on_card_clicked(self, card: PreviewCard):
        self.set_selected(card.pet_id)

    def set_selected(self, pet_id: str | None):
        self._selected_id = pet_id
        for c in self._cards:
            c.set_selected(c.pet_id == pet_id)

    def selected_id(self) -> str | None:
        return self._selected_id or (self._cards[0].pet_id if self._cards else None)

    def eventFilter(self, obj, event):
        if isinstance(obj, PreviewCard) and event.type() == event.Type.MouseButtonPress:
            self.on_card_clicked(obj)
        return super().eventFilter(obj, event)

    def launch_floating(self):
        from .app import PetBoxApp
        app = PetBoxApp.instance()
        if isinstance(app, PetBoxApp):
            app.launch_from_selector("floating")

    def launch_stage(self):
        from .app import PetBoxApp
        app = PetBoxApp.instance()
        if isinstance(app, PetBoxApp):
            app.launch_from_selector("software")
