# -*- coding: utf-8 -*-
"""PetBox 软件模式窗口。

包含背景场景与宠物交互的完整软件界面：
- 渲染背景场景（远景 bgc），宠物始终画在最上层不会被遮挡
- 宠物在草地平面上活动，不会掉出草地（独立的地面碰撞规则，与悬浮模式物理互不干扰）
- 键盘 WASD：A/D 左右走动（行走动画）、按住 Shift 快跑、W/↑ 跳跃、S/↓ 停下
- 单击宠物挥手打招呼，双击宠物开心跳；点击草地任意位置宠物自动走过去
- 闲置一会儿宠物会等待张望，闲置很久会思考打盹
- 窗口可自由调整大小；工具栏支持选择宠物 / 切换模式
"""
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QActionGroup, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu,
                                QToolBar, QToolButton, QVBoxLayout, QWidget)

from .animator import SpriteAnimator
from .floating_pet import (IDLE_MAX_GAP, IDLE_MIN_GAP, IDLE_WAIT_S,
                            SCALE_OPTIONS)
from .pet_loader import PetAssets
from . import theme

GRASS_TOP_RATIO = 0.74     # bgc.png 中草地顶边大约在整图的 74%
WALK_PLANE_RATIO = 0.88    # 宠物脚底所在的行走平面
TICK_MS = 30


class _Canvas(QWidget):
    """舞台画布：渲染背景层与宠物，处理鼠标/键盘。"""

    def __init__(self, stage):
        super().__init__(stage)
        self.stage = stage
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(False)

    def paintEvent(self, event):
        self.stage.render(self)

    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() == Qt.MouseButton.LeftButton:
            self.stage.on_canvas_click(e.position().toPoint())
        elif e.button() == Qt.MouseButton.RightButton:
            self.stage.show_context_menu(e.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self.stage.on_canvas_double_click(e.position().toPoint())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Shift:
            self.stage.set_running(True)
            return
        if not self.stage.handle_key(e.key(), True):
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key.Key_Shift:
            self.stage.set_running(False)
            return
        if not self.stage.handle_key(e.key(), False):
            super().keyReleaseEvent(e)


class StageWindow(QMainWindow):
    """软件模式主窗口。"""

    mode_switch_requested = None   # 由 App 注入回调
    selector_requested = None
    scale_changed = None
    close_to_tray_requested = None

    def __init__(self, assets: PetAssets, bg_path: str, scale: float = 1.0, speed: float = 1.0):
        super().__init__()
        self.setWindowTitle("PetBox")
        self.setMinimumSize(860, 500)
        self.resize(1080, 640)

        self._assets = assets
        self._bg_path = bg_path
        self._scale = scale
        self._bg_img = None
        self._bg_scaled = None
        self._load_background()

        # 画布先于动画器创建，保证第一帧到达时画布已存在
        self._canvas = _Canvas(self)

        # 主布局：左画布 + 右侧面板
        central = QWidget(self)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._canvas, 1)
        self._side_panel = self._build_side_panel()
        layout.addWidget(self._side_panel)
        self.setCentralWidget(central)

        # 宠物平面状态（软件模式独立的运动规则，没有抛掷/重力物理）
        # pet_x = 宠物脚底中心在画布上的水平位置（首次显示时居中）
        self._pixmap = None
        self._pet_x = -1          # -1 表示尚未定位
        self._walk_dir = 0
        self._target_x = None
        self._hop_vy = 0.0
        self._hop_y = 0.0
        self._keys = set()
        self._running = False       # Shift 快跑
        self._idle_s = 0.0          # 闲置秒数
        self._idle_level = 0        # 0 正常 / 1 正在播放闲置动作
        self._next_idle_gap = IDLE_WAIT_S

        self._animator = SpriteAnimator(self)
        self._animator.set_assets(assets)
        self._animator.set_speed(speed)
        self._animator.frame_ready.connect(self._on_frame)
        self._animator.play("idle")

        self._build_toolbar()

        # 运动刷新循环
        self._tick = QTimer(self)
        self._tick.setInterval(TICK_MS)
        self._tick.timeout.connect(self._step)
        self._tick.start()

        # 闲置计时（每秒检查，触发等待/思考动作）
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(1000)
        self._idle_timer.timeout.connect(self._idle_tick)
        self._idle_timer.start()

    # ---------- 闲置行为 ----------

    def _reset_idle(self):
        self._idle_s = 0.0
        self._idle_level = 0
        if self._walk_dir == 0 and self._hop_y == 0:
            self._animator.play("idle")

    def _idle_tick(self):
        """闲置行为：闲置一段时间后随机播一次动作，播完回 idle，等随机间隔再播。"""
        if self._walk_dir != 0 or self._hop_y != 0 or self._hop_vy != 0:
            self._idle_s = 0.0
            self._idle_level = 0
            return
        self._idle_s += 1
        if self._idle_level == 0 and self._idle_s >= self._next_idle_gap:
            actions = []
            if self._assets.has_state("wait"):
                actions.append("wait")
            if self._assets.has_state("think"):
                actions.append("think")
            if self._assets.has_state("wave"):
                actions.append("wave")
            if not actions:
                return
            import random
            self._idle_level = 1
            self._animator.play(random.choice(actions), loop=False,
                                on_finish=self._idle_action_done)

    def _idle_action_done(self):
        import random
        self._idle_level = 0
        self._idle_s = 0
        self._next_idle_gap = random.randint(IDLE_MIN_GAP, IDLE_MAX_GAP)
        if self._walk_dir == 0 and self._hop_y == 0:
            self._animator.play("idle")

    # ---------- 背景 ----------

    def _load_background(self):
        img = QImage(self._bg_path)
        self._bg_img = img if not img.isNull() else None
        self._bg_scaled = None

    def reload_assets(self, assets: PetAssets):
        """切换宠物。"""
        self._animator.stop()
        self._assets = assets
        self._animator.set_assets(assets)
        self._pixmap = None
        self._lbl_pet_name.setText(assets.display_name)
        self._animator.play("idle")
        self._canvas.update()

    def set_scale(self, scale: float):
        self._scale = max(0.2, min(4.0, float(scale)))
        self._canvas.update()

    def set_speed(self, speed: float):
        self._animator.set_speed(speed)

    def assets(self) -> PetAssets:
        return self._assets

    # ---------- 右侧面板 ----------

    def _build_side_panel(self) -> QWidget:
        panel = QFrame(self)
        panel.setFixedWidth(220)
        panel.setObjectName("sidePanel")
        panel.setStyleSheet(f"""
            QFrame#sidePanel {{
                background:{theme.CREAM};
                border-left:3px solid {theme.BROWN};
            }}
            QLabel {{
                background:transparent;
                color:{theme.BROWN};
            }}
            QPushButton {{
                background:{theme.CREAM_LIGHT};
                border:2px solid {theme.BROWN};
                border-radius:8px;
                padding:8px;
                font-size:13px;
                font-weight:600;
                color:{theme.BROWN};
            }}
            QPushButton:hover {{ background:{theme.MINT}; }}
            QPushButton:pressed {{ background:{theme.MINT_DARK}; }}
        """)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        # 宠物名字
        self._lbl_pet_name = QLabel(self._assets.display_name, panel)
        self._lbl_pet_name.setStyleSheet(
            f"font-size:20px;font-weight:800;color:{theme.BROWN};")
        self._lbl_pet_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._lbl_pet_name)

        # 当前状态
        self._lbl_state = QLabel("待机中", panel)
        self._lbl_state.setStyleSheet(
            f"font-size:13px;color:{theme.BROWN_MED};")
        self._lbl_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._lbl_state)

        lay.addSpacing(6)
        sep = QLabel("", panel)
        sep.setFixedHeight(2)
        sep.setStyleSheet(f"background:{theme.CREAM_LIGHT};border-radius:1px;")
        lay.addWidget(sep)
        lay.addSpacing(6)

        # 快捷动作按钮
        lay.addWidget(self._make_action_button("挥挥手", "wave", panel))
        lay.addWidget(self._make_action_button("跳一下", "jump", panel))
        lay.addWidget(self._make_action_button("走两步", "walk_right", panel))

        lay.addStretch(1)

        # 快捷键提示
        tip = QLabel(
            "快捷键\n"
            "WASD / 方向键  移动\n"
            "Shift  快跑\n"
            "双击宠物  跳跃\n"
            "单击宠物  挥手\n"
            "Ctrl+Alt+P  切换模式",
            panel)
        tip.setStyleSheet(
            f"font-size:11px;color:{theme.BROWN_MED};"
            "line-height:1.6;")
        tip.setAlignment(Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(tip)

        # 状态刷新定时器
        self._status_timer = QTimer(panel)
        self._status_timer.setInterval(300)
        self._status_timer.timeout.connect(self._refresh_state_label)
        self._status_timer.start()
        return panel

    def _make_action_button(self, text: str, action: str, parent: QWidget):
        from PySide6.QtWidgets import QPushButton
        btn = QPushButton(text, parent)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self._trigger_action(action))
        return btn

    def _trigger_action(self, action: str):
        """快捷动作按钮：让宠物播一次指定动作。"""
        self._target_x = None
        self._keys.clear()
        self._walk_dir = 0
        self._reset_idle()
        if action in ("walk_left", "walk_right"):
            # 走两步：走一小段再停下
            self._start_walk(1 if "right" in action else -1)
            QTimer.singleShot(600, lambda: self._start_walk(0) if self._walk_dir != 0 else None)
        elif action == "jump":
            self._hop()
        else:
            self._play_once(action, "idle")

    def _refresh_state_label(self):
        """刷新右侧面板的当前状态文字。"""
        if self._walk_dir != 0:
            txt = "行走中"
        elif self._hop_y != 0 or self._hop_vy != 0:
            txt = "跳跃中"
        elif self._idle_level == 1:
            txt = "自娱自乐"
        else:
            txt = "待机中"
        self._lbl_state.setText(txt)

    # ---------- 工具栏 ----------

    def _build_toolbar(self):
        tb = QToolBar("主工具栏", self)
        tb.setMovable(False)
        tb.setStyleSheet(theme.TOOLBAR_QSS + theme.MENU_QSS)
        self.addToolBar(tb)

        self.btn_selector = QToolButton(tb)
        self.btn_selector.setText("选择宠物")
        self.btn_selector.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_selector.clicked.connect(
            lambda: self.selector_requested() if self.selector_requested else None)
        tb.addWidget(self.btn_selector)

        tb.addSeparator()

        self.btn_mode = QToolButton(tb)
        self.btn_mode.setText("切换到悬浮模式")
        self.btn_mode.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode.clicked.connect(
            lambda: self.mode_switch_requested() if self.mode_switch_requested else None)
        tb.addWidget(self.btn_mode)

    def refresh_mode_button(self, mode: str):
        self.btn_mode.setText("切换到悬浮模式" if mode == "software" else "切换到软件模式")

    # ---------- 渲染 ----------

    def pet_display_size(self) -> tuple[int, int]:
        return (max(1, round(self._assets.cell_w * self._scale)),
                max(1, round(self._assets.cell_h * self._scale)))

    def grass_top(self) -> int:
        return int(self._canvas.height() * GRASS_TOP_RATIO)

    def walk_plane_y(self) -> int:
        return int(self._canvas.height() * WALK_PLANE_RATIO)

    def pet_rect(self) -> QRect:
        """宠物在画布上的矩形（用于点击命中）。"""
        if self._pixmap is None:
            return QRect()
        w, h = self.pet_display_size()
        return QRect(self._pet_x - w // 2, self.walk_plane_y() - h + self._hop_y, w, h)

    def _on_frame(self, pixmap: QPixmap):
        self._pixmap = pixmap
        self._canvas.update()

    def render(self, canvas: QWidget):
        p = QPainter(canvas)
        w, h = canvas.width(), canvas.height()

        # 第 1 层：背景场景（天空 + 远山 + 草地，等比覆盖窗口，底部对齐）
        if self._bg_img is not None and self._bg_img.width() > 0:
            if self._bg_scaled is None or self._bg_scaled.size().width() < w \
                    or self._bg_scaled.size().height() < h:
                s = max(w / self._bg_img.width(), h / self._bg_img.height())
                self._bg_scaled = QPixmap.fromImage(self._bg_img.scaled(
                    int(self._bg_img.width() * s) + 1, int(self._bg_img.height() * s) + 1,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
            pm = self._bg_scaled
            px = (w - pm.width()) // 2
            py = h - pm.height()      # 底部对齐，保证草地始终贴住窗口底部
            p.drawPixmap(px, py, pm)
        else:
            p.fillRect(canvas.rect(), theme.CREAM_LIGHT)

        # 第 2 层：宠物（永远绘制在最上层，不会被任何背景/草丛盖住）
        if self._pixmap is not None:
            w_px, h_px = self.pet_display_size()
            rect = self.pet_rect()
            p.drawPixmap(rect, self._pixmap.scaled(
                w_px, h_px,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        p.end()

    # ---------- 交互 ----------

    def on_canvas_click(self, pos: QPoint):
        """点击草地让宠物自动走过去；点击宠物本体挥手打招呼。"""
        if self.pet_rect().contains(pos):
            self._target_x = None
            self._reset_idle()
            self._play_once("wave", "idle")
            return
        if pos.y() >= self.grass_top():
            self._target_x = max(0, min(pos.x(), self._canvas.width() - 1))
            self._reset_idle()
            self._start_walk_toward(self._target_x)

    def on_canvas_double_click(self, pos: QPoint):
        """双击宠物：开心跳一下。"""
        if self.pet_rect().contains(pos):
            self._target_x = None
            self._reset_idle()
            self._hop()

    def set_running(self, on: bool):
        self._running = on
        if self._walk_dir != 0:
            self._start_walk(self._walk_dir)

    def _play_once(self, state: str, fallback: str = "idle"):
        if self._assets.has_state(state):
            self._animator.play(state, loop=False, on_finish=self._back_to_idle)
        else:
            self._animator.play(fallback)

    def _back_to_idle(self):
        self._walk_dir = 0
        self._animator.play("idle")

    def handle_key(self, key: int, pressed: bool) -> bool:
        """WASD 键盘控制。返回 True 表示事件已消费。"""
        move_keys = (Qt.Key.Key_A, Qt.Key.Key_Left, Qt.Key.Key_D, Qt.Key.Key_Right)
        if key in move_keys:
            if pressed:
                self._keys.add(key)
            else:
                self._keys.discard(key)
            self._update_walk_from_keys()
            return True
        if key in (Qt.Key.Key_W, Qt.Key.Key_Up):
            if pressed:
                self._reset_idle()
                self._hop()
            return True
        if key in (Qt.Key.Key_S, Qt.Key.Key_Down):
            if pressed:
                self._keys.clear()
                self._target_x = None
                self._walk_dir = 0
                self._reset_idle()
                if self._animator.state != "idle":
                    self._animator.play("idle")
            return True
        return False

    def _update_walk_from_keys(self):
        left = Qt.Key.Key_A in self._keys or Qt.Key.Key_Left in self._keys
        right = Qt.Key.Key_D in self._keys or Qt.Key.Key_Right in self._keys
        self._target_x = None
        if left and not right:
            self._reset_idle()
            self._start_walk(-1)
        elif right and not left:
            self._reset_idle()
            self._start_walk(1)
        else:
            self._walk_dir = 0
            self._animator.play("idle")

    def _start_walk(self, direction: int):
        self._walk_dir = direction
        if self._running and self._assets.has_state("run_right"):
            self._animator.play("run_left" if direction < 0 else "run_right")
        else:
            self._animator.play("walk_left" if direction < 0 else "walk_right")

    def _start_walk_toward(self, target_x: int):
        if abs(target_x - self._pet_x) < 6:
            return
        self._start_walk(1 if target_x > self._pet_x else -1)

    def _hop(self):
        if self._hop_y == 0 and self._assets.has_state("jump"):
            self._hop_vy = -11.0
            self._animator.play("jump", loop=False,
                                on_finish=lambda: self._animator.play("idle")
                                if self._walk_dir == 0 else None)

    # ---------- 运动步进（软件模式独立规则：只在草地平面上移动，不会掉落）----------

    def showEvent(self, e):
        super().showEvent(e)
        if self._pet_x < 0:
            self._pet_x = self._canvas.width() // 2
            self._canvas.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._bg_scaled = None   # 背景随窗口重新缩放
        # 窗口缩小时把宠物收回可视范围
        if self._pet_x >= 0 and self._canvas.width() > 0:
            half = self.pet_display_size()[0] // 2
            self._pet_x = max(half, min(self._pet_x, self._canvas.width() - half))
        self._canvas.update()

    def _step(self):
        w = self._canvas.width()
        if w <= 0:
            return
        moved = False
        half = self.pet_display_size()[0] // 2

        # 水平移动：键盘方向 / 点击目标点，都在草地平面内，越界即被挡住
        if self._walk_dir != 0:
            step = max(3, round((8 if self._running else 4.5) * self._scale))
            nx = self._pet_x + self._walk_dir * step
            nx = max(half, min(nx, w - half))
            if nx != self._pet_x:
                self._pet_x = nx
                moved = True
            if self._target_x is not None:
                if (self._walk_dir > 0 and nx >= self._target_x) or \
                   (self._walk_dir < 0 and nx <= self._target_x):
                    # 到达点击目标点，停下回待机
                    self._target_x = None
                    self._walk_dir = 0
                    self._animator.play("idle")

        # 跳跃弧线（垂直方向小跳，始终落回草地平面，绝不会掉下去）
        if self._hop_y != 0 or self._hop_vy != 0:
            self._hop_vy += 0.9
            self._hop_y += int(self._hop_vy)
            if self._hop_y >= 0:
                self._hop_y = 0
                self._hop_vy = 0.0
            moved = True

        if moved:
            self._canvas.update()

    def reset_pet_position(self):
        """把宠物放回草地中央。"""
        self._pet_x = self._canvas.width() // 2
        self._target_x = None
        self._walk_dir = 0
        self._hop_y = 0
        self._hop_vy = 0
        self._animator.play("idle")
        self._canvas.update()

    # ---------- 菜单 ----------

    def show_context_menu(self, global_pos: QPoint):
        menu = QMenu(self)
        menu.setStyleSheet(theme.MENU_QSS)
        act_sel = menu.addAction("选择宠物…")
        act_mode = menu.addAction("切换到悬浮模式")
        menu.addSeparator()

        zoom_menu = menu.addMenu("缩放大小")
        zoom_group = QActionGroup(zoom_menu)
        zoom_group.setExclusive(True)
        for s in SCALE_OPTIONS:
            a = zoom_menu.addAction(f"{int(s * 100)}%")
            a.setCheckable(True)
            a.setChecked(abs(s - self._scale) < 1e-6)
            zoom_group.addAction(a)
            a.triggered.connect(lambda _c, v=s: self.scale_changed(v) if self.scale_changed else None)

        act_reset = menu.addAction("把宠物放回草地中央")
        menu.addSeparator()
        act_close = menu.addAction("收起窗口（最小化到托盘）")

        chosen = menu.exec(global_pos)
        if chosen == act_mode:
            if self.mode_switch_requested:
                self.mode_switch_requested()
        elif chosen == act_sel:
            if self.selector_requested:
                self.selector_requested()
        elif chosen == act_reset:
            self.reset_pet_position()
        elif chosen == act_close:
            if self.close_to_tray_requested:
                self.close_to_tray_requested()

    # ---------- 关闭 ----------

    def closeEvent(self, e):
        # 点窗口关闭按钮 = 收起到托盘，由 App 决定行为
        if self.close_to_tray_requested:
            self.close_to_tray_requested()
            e.ignore()
        else:
            e.accept()
