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
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel,
                                QMainWindow, QMenu, QPushButton, QSizePolicy,
                                QToolBar, QToolButton, QVBoxLayout, QWidget)

from .animator import SpriteAnimator
from .config import PET_SPEED_OPTIONS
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
    speed_changed = None           # (group, value) 右键菜单改速度
    close_to_tray_requested = None
    settings_requested = None      # 打开设置中心
    rotation_toggle_requested = None  # 右键菜单「所有宠物轮播」开关
    bubble_input_requested = None  # 手动短句气泡

    def __init__(self, assets: PetAssets, bg_path: str, scale: float = 1.0, speed: float = 1.0):
        super().__init__()
        self._rotation_on = False   # 轮播开关状态（App 同步进来）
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
        self._move_speed = 1.0      # 移动速度倍率（物理步长）
        self._cur_speeds = {"idle": 1.0, "blink": 1.0, "move": 1.0}  # 供菜单打勾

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

    def set_pet_speeds(self, speeds: dict):
        """应用单只宠物的独立速度倍率（待机动/眨眼表情/移动）。"""
        idle = float(speeds.get("idle", 1.0))
        blink = float(speeds.get("blink", 1.0))
        move = float(speeds.get("move", 1.0))
        self._animator.set_group_speeds(idle=idle, blink=blink, move=move)
        self._move_speed = max(0.3, min(3.0, move))
        self._cur_speeds = {"idle": idle, "blink": blink, "move": move}

    def assets(self) -> PetAssets:
        return self._assets

    # ---------- 背景切换 ----------

    def set_background_path(self, path: str):
        """更换软件模式背景（设置界面选择后立即生效）。"""
        if path == self._bg_path:
            return
        self._bg_path = path
        self._load_background()
        self._canvas.update()

    # ---------- 气泡锚点 ----------

    def head_anchor_global(self) -> QPoint:
        """宠物头顶在屏幕上的全局坐标（气泡尾巴尖对准这里）。"""
        rect = self.pet_rect()
        local = QPoint(rect.center().x(), rect.top() + 8)
        return self._canvas.mapToGlobal(local)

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

        # ---- 分组 1：名称与状态（偏好设置里可整体隐藏）----
        self.grp_info = QWidget(panel)
        gi = QVBoxLayout(self.grp_info)
        gi.setContentsMargins(0, 0, 0, 0)
        gi.setSpacing(6)

        self._lbl_pet_name = QLabel(self._assets.display_name, self.grp_info)
        self._lbl_pet_name.setStyleSheet(
            f"font-size:20px;font-weight:800;color:{theme.BROWN};")
        self._lbl_pet_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gi.addWidget(self._lbl_pet_name)

        self._lbl_state = QLabel("待机中", self.grp_info)
        self._lbl_state.setStyleSheet(
            f"font-size:13px;color:{theme.BROWN_MED};")
        self._lbl_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gi.addWidget(self._lbl_state)

        sep = QLabel("", self.grp_info)
        sep.setFixedHeight(2)
        sep.setStyleSheet(f"background:{theme.CREAM_LIGHT};border-radius:1px;")
        gi.addWidget(sep)
        lay.addWidget(self.grp_info)

        # ---- 分组 2：快捷动作 ----
        self.grp_actions = QWidget(panel)
        ga = QVBoxLayout(self.grp_actions)
        ga.setContentsMargins(0, 0, 0, 0)
        ga.setSpacing(10)
        ga.addWidget(self._make_action_button("挥挥手", "wave", self.grp_actions))
        ga.addWidget(self._make_action_button("跳一下", "jump", self.grp_actions))
        ga.addWidget(self._make_action_button("走两步", "walk_right", self.grp_actions))
        lay.addWidget(self.grp_actions)

        lay.addStretch(1)

        # ---- 分组 4：快捷键提示 ----
        self.grp_tips = QWidget(panel)
        gt = QVBoxLayout(self.grp_tips)
        gt.setContentsMargins(0, 0, 0, 0)
        gt.setSpacing(6)

        title = QLabel("快捷键", self.grp_tips)
        title.setStyleSheet(
            f"font-size:12px;font-weight:800;color:{theme.BROWN};")
        gt.addWidget(title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(3)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        rows = [
            ("移动", "WASD / 方向键"),
            ("滑行", "Shift"),
            ("挥手", "点头部"),
            ("跳跃", "点身体 / 双击"),
            ("走路", "点脚部"),
        ]
        for i, (key, desc) in enumerate(rows):
            lab_key = QLabel(key, self.grp_tips)
            lab_key.setStyleSheet(
                f"font-size:11px;font-weight:700;color:{theme.BROWN};")
            lab_desc = QLabel(desc, self.grp_tips)
            lab_desc.setStyleSheet(
                f"font-size:11px;color:{theme.BROWN_MED};")
            grid.addWidget(lab_key, i, 0, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(lab_desc, i, 1, Qt.AlignmentFlag.AlignLeft)
        gt.addLayout(grid)
        lay.addWidget(self.grp_tips)

        # 状态刷新定时器
        self._status_timer = QTimer(panel)
        self._status_timer.setInterval(300)
        self._status_timer.timeout.connect(self._refresh_state_label)
        self._status_timer.start()
        return panel

    # ---------- 面板分组显隐 ----------

    def set_rotation_on(self, on: bool):
        """同步「所有宠物轮播」开关状态（App 调用）。"""
        self._rotation_on = bool(on)

    def apply_panel_items(self, items: dict):
        """按偏好设置显隐右侧面板各分组。"""
        self.grp_info.setVisible(bool(items.get("info")))
        self.grp_actions.setVisible(bool(items.get("actions")))
        self.grp_tips.setVisible(bool(items.get("tips")))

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

        # 弹性占位，把设置按钮顶到工具栏最右侧
        spacer = QWidget(tb)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)

        # 设置按钮（右上角，点击直接弹出设置中心）
        self.btn_settings = QToolButton(tb)
        self.btn_settings.setText("设置")
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.clicked.connect(
            lambda: self.settings_requested() if self.settings_requested else None)
        tb.addWidget(self.btn_settings)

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
        """点击草地让宠物自动走过去；点宠物不同部位触发不同动作。"""
        if self.pet_rect().contains(pos):
            rect = self.pet_rect()
            rel_y = pos.y() - rect.top()
            rel_x = pos.x() - rect.left()
            h = max(1, rect.height())
            self._target_x = None
            self._keys.clear()
            if rel_y < h * 0.40:
                # 点头部 -> 挥手
                self._reset_idle()
                self._play_once("wave", "idle")
            elif rel_y < h * 0.75:
                # 点身体 -> 跳跃
                self._reset_idle()
                self._hop()
            else:
                # 点脚部 -> 朝点击的那一侧走两步
                direction = 1 if rel_x >= rect.width() // 2 else -1
                self._take_steps(direction)
            return
        if pos.y() >= self.grass_top():
            self._target_x = max(0, min(pos.x(), self._canvas.width() - 1))
            self._reset_idle()
            self._start_walk_toward(self._target_x)

    def _take_steps(self, direction: int):
        """走一小段（约 0.7 秒）后停下回待机。"""
        self._reset_idle()
        self._start_walk(direction)

        def done():
            if self._walk_dir == direction:
                self._walk_dir = 0
                self._animator.play("idle")

        QTimer.singleShot(700, done)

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
            step = max(3, round((8 if self._running else 4.5) * self._scale
                                * self._move_speed))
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

    def _add_speed_submenu(self, parent_menu: QMenu, title: str, group: str):
        """在右键菜单中添加一个速度档位子菜单（结构与「缩放大小」相同）。"""
        sub = parent_menu.addMenu(title)
        grp = QActionGroup(sub)
        grp.setExclusive(True)
        current = self._cur_speeds.get(group, 1.0)
        for v in PET_SPEED_OPTIONS:
            a = sub.addAction(f"{int(v * 100)}%")
            a.setCheckable(True)
            a.setChecked(abs(v - current) < 1e-6)
            a.triggered.connect(lambda _c, g=group, val=v:
                                self.speed_changed(g, val) if self.speed_changed else None)
            grp.addAction(a)

    def _add_speed_menu(self, parent_menu: QMenu):
        """速度调节入口：单个「速度设置」菜单，内含待机/眨眼/移动三个子选项。"""
        speed_menu = parent_menu.addMenu("速度设置")
        self._add_speed_submenu(speed_menu, "待机速度", "idle")
        self._add_speed_submenu(speed_menu, "眨眼表情", "blink")
        self._add_speed_submenu(speed_menu, "移动速度", "move")

    def show_context_menu(self, global_pos: QPoint):
        menu = QMenu(self)
        menu.setStyleSheet(theme.MENU_QSS)
        act_sel = menu.addAction("选择宠物")
        act_next = menu.addAction("所有宠物轮播")
        act_next.setCheckable(True)
        act_next.setChecked(self._rotation_on)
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

        # 速度调节：单个入口，内含待机/眨眼/移动三个子选项
        self._add_speed_menu(menu)

        act_bubble = menu.addAction("留句话…（头顶小气泡）")
        act_prefs = menu.addAction("设置…")
        menu.addSeparator()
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
        elif chosen == act_next:
            if self.rotation_toggle_requested:
                self.rotation_toggle_requested(act_next.isChecked())
        elif chosen == act_bubble:
            if self.bubble_input_requested:
                self.bubble_input_requested()
        elif chosen == act_prefs:
            if self.settings_requested:
                self.settings_requested()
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
