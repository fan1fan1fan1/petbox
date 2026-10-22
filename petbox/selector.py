# -*- coding: utf-8 -*-
"""PetBox 模块 1：宠物选择主界面。

展示所有可用宠物的网格卡片，每张卡片循环播放待机动画预览：
- 预览窗口只播放循环待机动画，不开启任何物理拖拽逻辑
- 预览帧采用轻量加载（只裁出待机行），不会把 33 张精灵大图常驻内存
- 单击选中，双击直接启动悬浮宠物
"""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMenu, QPushButton, QScrollArea, QSlider,
                               QVBoxLayout, QWidget)

from .config import (Config, PET_SPEED_DEFAULT, PET_SPEED_MAX, PET_SPEED_MIN)
from .pet_loader import CELL_H, CELL_W, ROW_IDLE, ROW_WAITING, PetLoadError
from . import theme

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


def _speed_to_slider(v: float) -> int:
    """把 0.3~3.0 的倍率映射到滑块 0~100 整数刻度。"""
    span = PET_SPEED_MAX - PET_SPEED_MIN
    return int(round((max(PET_SPEED_MIN, min(PET_SPEED_MAX, v)) - PET_SPEED_MIN)
                     / span * 100))


def _slider_to_speed(val: int) -> float:
    span = PET_SPEED_MAX - PET_SPEED_MIN
    return round(PET_SPEED_MIN + val / 100.0 * span, 2)


class PetSpeedDialog(QDialog):
    """单只宠物的速度设置对话框：待机动 / 眨眼睛 / 移动。"""

    def __init__(self, pet_id: str, display_name: str, speeds: dict, parent=None):
        super().__init__(parent)
        from . import theme
        self.setWindowTitle(f"速度设置 · {display_name}")
        self.setFixedSize(420, 340)
        self.setStyleSheet(f"QDialog {{ background:{theme.CREAM_LIGHT}; }}")
        self._speeds = dict(speeds)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(12)

        title = QLabel(f"调整 「{display_name}」 的速度", self)
        title.setStyleSheet(
            f"font-size:17px;font-weight:800;color:{theme.BROWN};background:transparent;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)

        self._lbl_idle = QLabel(self)
        self._lbl_blink = QLabel(self)
        self._lbl_move = QLabel(self)
        self._sl_idle = QSlider(Qt.Orientation.Horizontal, self)
        self._sl_blink = QSlider(Qt.Orientation.Horizontal, self)
        self._sl_move = QSlider(Qt.Orientation.Horizontal, self)

        for sl in (self._sl_idle, self._sl_blink, self._sl_move):
            sl.setRange(0, 100)
            sl.setStyleSheet(f"""
                QSlider::groove:horizontal {{
                    height:8px; background:{theme.CREAM};
                    border:1px solid {theme.BROWN}; border-radius:4px;
                }}
                QSlider::handle:horizontal {{
                    background:{theme.BROWN}; width:18px; margin:-6px 0;
                    border-radius:9px;
                }}
                QSlider::sub-page:horizontal {{
                    background:{theme.MINT}; border-radius:4px;
                }}
            """)

        self._sl_idle.valueChanged.connect(
            lambda v: self._lbl_idle.setText(f"待机动速度  {_slider_to_speed(v):.1f}x"))
        self._sl_blink.valueChanged.connect(
            lambda v: self._lbl_blink.setText(f"眨眼睛速度  {_slider_to_speed(v):.1f}x"))
        self._sl_move.valueChanged.connect(
            lambda v: self._lbl_move.setText(f"移动速度  {_slider_to_speed(v):.1f}x"))

        self._sl_idle.setValue(_speed_to_slider(self._speeds["idle"]))
        self._sl_blink.setValue(_speed_to_slider(self._speeds["blink"]))
        self._sl_move.setValue(_speed_to_slider(self._speeds["move"]))

        for lbl, sl in ((self._lbl_idle, self._sl_idle),
                        (self._lbl_blink, self._sl_blink),
                        (self._lbl_move, self._sl_move)):
            lbl.setStyleSheet(
                f"font-size:13px;font-weight:600;color:{theme.BROWN};background:transparent;")
            row = QVBoxLayout()
            row.setSpacing(4)
            row.addWidget(lbl)
            row.addWidget(sl)
            lay.addLayout(row)

        lay.addStretch(1)

        # 重置按钮
        btn_row = QHBoxLayout()
        btn_reset = QPushButton("恢复默认", self)
        btn_reset.setStyleSheet(theme.BTN_SECONDARY_QSS)
        btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_reset.setMinimumHeight(36)
        btn_reset.clicked.connect(self._reset)
        btn_row.addWidget(btn_reset)

        btn_cancel = QPushButton("取消", self)
        btn_cancel.setStyleSheet(theme.BTN_SECONDARY_QSS)
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.setMinimumHeight(36)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_ok = QPushButton("保存", self)
        btn_ok.setStyleSheet(theme.BTN_PRIMARY_QSS)
        btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ok.setMinimumHeight(36)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_ok)
        lay.addLayout(btn_row)

    def _reset(self):
        self._sl_idle.setValue(_speed_to_slider(PET_SPEED_DEFAULT["idle"]))
        self._sl_blink.setValue(_speed_to_slider(PET_SPEED_DEFAULT["blink"]))
        self._sl_move.setValue(_speed_to_slider(PET_SPEED_DEFAULT["move"]))

    def values(self) -> dict:
        return {
            "idle": _slider_to_speed(self._sl_idle.value()),
            "blink": _slider_to_speed(self._sl_blink.value()),
            "move": _slider_to_speed(self._sl_move.value()),
        }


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

        # 收藏星标按钮（卡片右上角小徽章）
        self.btn_star = QPushButton(self)
        self.btn_star.setFixedSize(32, 32)
        self.btn_star.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_star.move(CARD_W - 42, 8)
        self._star_on = Config().is_favorite(self.pet_id)
        self._render_star()
        self.btn_star.clicked.connect(self._toggle_star)

        self._load()

        self._apply_style()

    def _render_star(self):
        """刷新星标外观：已收藏=金色实心★，未收藏=棕色空心☆。"""
        color = "#e8a823" if self._star_on else theme.BROWN
        bg = "#fff3c8" if self._star_on else theme.CREAM_LIGHT
        self.btn_star.setText("★" if self._star_on else "☆")
        self.btn_star.setStyleSheet(f"""
            QPushButton {{
                background:{bg}; border:2px solid {theme.BROWN};
                border-radius:8px; font-size:16px; color:{color};
            }}
            QPushButton:hover {{ background:{theme.MINT}; }}
        """)

    def _toggle_star(self):
        on = Config().toggle_favorite(self.pet_id)
        self._star_on = on
        self._render_star()
        # 收藏后立即置顶：把本卡片移到列表最前，再让选择器重排
        w = self
        while w is not None and not isinstance(w, PetSelector):
            w = w.parentWidget()
        if w is not None:
            if on:
                w._cards.remove(self)
                w._cards.insert(0, self)
            QTimer.singleShot(0, w.apply_favorite_order)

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

    def contextMenuEvent(self, e):
        """右键卡片：弹出菜单（含速度设置）。"""
        w = self
        while w is not None and not isinstance(w, PetSelector):
            w = w.parentWidget()
        if w is not None:
            w.on_card_context_menu(self, e.globalPos())


class PetSelector(QWidget):
    """宠物选择主界面。"""

    pet_speed_changed = Signal(str)   # pet_id：某只宠物速度被修改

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

        self.apply_favorite_order()

    def apply_favorite_order(self):
        """星标宠物置顶排序（稳定排序，星标组内与普通组内都保持原始顺序）。"""
        cfg = Config()
        self._cards.sort(key=lambda c: 0 if cfg.is_favorite(c.pet_id) else 1)
        self._relayout()

    def _relayout(self):
        """把卡片排进网格（自适应列数）。

        只用 removeWidget/addWidget 重排单元格，不摘除父级、不销毁卡片，
        这样置顶重排时滚动条位置保持不动，画面不会跳动。
        """
        for i, card in enumerate(self._cards):
            self._grid.removeWidget(card)
        cols = max(2, (self.width() - 60) // (CARD_W + 14))
        for i, card in enumerate(self._cards):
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

    def on_card_context_menu(self, card: PreviewCard, global_pos):
        """右键卡片菜单：速度设置。"""
        from .app import PetBoxApp
        from .config import Config
        menu = QMenu(self)
        menu.setStyleSheet(self._theme.MENU_QSS)
        act_speed = menu.addAction("速度设置…")
        chosen = menu.exec(global_pos)
        if chosen == act_speed:
            cfg = Config()
            speeds = cfg.get_pet_speeds(card.pet_id)
            dlg = PetSpeedDialog(card.pet_id, card.name, speeds, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                cfg.set_pet_speeds(card.pet_id, dlg.values())
                # 若该宠物正是当前活动宠物，立即应用新速度
                app = PetBoxApp.instance()
                if isinstance(app, PetBoxApp) and app.assets is not None \
                        and app.assets.pet_id == card.pet_id:
                    app.apply_pet_speeds()
                self.pet_speed_changed.emit(card.pet_id)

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
