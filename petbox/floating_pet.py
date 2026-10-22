# -*- coding: utf-8 -*-
"""PetBox 模块 2：悬浮交互宠物组件。

独立的透明无边框置顶窗口，处理全部鼠标交互、动画切换与移动物理逻辑，
不依赖本程序其他窗口，可直接移植到其他 Qt 软件内：

    widget = FloatingPetWidget(assets, always_on_top=True)
    widget.show()

完整动作（对应 Petdex 九行精灵规范）：
- idle 待机        默认 / 所有动作结束
- walk 左/右走     A、D 或 ← →（地面沿屏幕底部）
- run 快跑         Shift + A/D
- wave 挥手打招呼  单击宠物
- jump 开心跳跃    双击宠物 / W 键
- fail 摔晕沮丧    用力抛出后重摔落地
- wait 等待张望    闲置约 15 秒
- think 思考打盹   闲置约 40 秒（动一下立刻回待机）
- drag 被拎起      按住拖拽
- land 落地        松手落地（无落地素材则直接回待机）

边缘停靠：
- 把宠物拖到屏幕左/右边缘轻轻松手，会吸附停靠在侧边（不会掉落）
- 停靠时 W/S 或 ↑/↓ 沿边缘上下爬
- 按朝屏幕内侧的方向键（贴左按 D、贴右按 A）脱离边缘，落回地面

右键菜单：选择宠物、模式切换、缩放、置顶开关、重置位置、隐藏、退出。
"""
import time

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QActionGroup, QCursor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QWidget

from .animator import SpriteAnimator
from .config import Config, PET_SPEED_OPTIONS
from .pet_loader import PetAssets

SCALE_OPTIONS = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5]

GRAVITY = 0.55          # 像素/帧^2
FRICTION = 0.90         # 地面滑行摩擦系数
THROW_STOP_V = 0.4      # 低于该速度判定滑行停止
CLICK_MOVE_PX = 6       # 位移小于该值视为点击而非拖拽
TICK_MS = 16            # 物理刷新间隔 (~60fps)
DOCK_ZONE = 90          # 距屏幕边缘多少像素内松手判定为停靠
HARD_FALL_V = 9.0       # 落地竖直速度超过它视为"重摔"，播放摔晕动画
IDLE_WAIT_S = 8         # 闲置多少秒第一次触发随机动作
IDLE_MIN_GAP = 6        # 两次闲置动作之间的最短间隔（秒）
IDLE_MAX_GAP = 18       # 最长间隔
FOLLOW_NEAR_PX = 40     # 离鼠标水平距离小于此值就停下
FOLLOW_SPEED = 4        # 跟随时的行走速度（像素/帧）

# 移动物理状态机
ST_ANIM = 0             # 正常动画（待机/行走/互动/停靠）
ST_DRAG = 1             # 被拎起拖拽
ST_FLY = 2              # 抛掷后在空中飞行/滑行


class FloatingPetWidget(QWidget):
    """悬浮宠物窗口。可独立移植使用。"""

    # 请求应用层处理的事件（菜单里那些跨窗口的配置项）
    mode_switch_requested = Signal()        # 切换到软件模式
    selector_requested = Signal()           # 打开可视化宠物选择界面
    hide_requested = Signal()               # 隐藏宠物
    quit_requested = Signal()               # 退出程序
    scale_changed = Signal(float)
    topmost_changed = Signal(bool)
    reset_position_requested = Signal()
    follow_mouse_changed = Signal(bool)   # 跟随鼠标开关状态变化
    pet_speed_changed = Signal(str, float)   # 右键菜单改速度：(idle/blink/move, 倍率)
    settings_requested = Signal()          # 打开设置中心
    rotation_toggled = Signal(bool)        # 「所有宠物轮播」开关
    bubble_input_requested = Signal()      # 手动输入短句气泡

    def __init__(self, assets: PetAssets, scale: float = 1.0, speed: float = 1.0,
                 always_on_top: bool = True, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.Tool
                            | (Qt.WindowType.WindowStaysOnTopHint if always_on_top else Qt.WindowType.Widget))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self._assets = assets
        self._scale = scale
        self._pixmap = None
        self._state = ST_ANIM
        self._walk_dir = 0            # -1 左 / 1 右 / 0 不走（地面水平）
        self._climb_dir = 0           # -1 上 / 1 下（停靠边缘时垂直爬）
        self._running = False         # Shift 快跑
        self._dock_side = 0           # 0 未停靠 / -1 贴左边缘 / 1 贴右边缘
        self._vx = 0.0
        self._vy = 0.0
        self._hard_fell = False      # 本次飞行是否重摔过
        self._gentle_land = False    # True 时本次落地不播摔晕（脱离边缘/小跳）
        self._drag_offset = QPoint()
        self._drag_moved = False
        self._press_pos = QPoint()
        self._trail = []              # [(t, x, y)] 最近鼠标轨迹，用于计算抛掷初速度
        self._idle_s = 0.0            # 闲置秒数
        self._idle_level = 0          # 0 正常 / 1 正在播放闲置动作
        self._next_idle_gap = IDLE_WAIT_S  # 下次触发的间隔
        self._idle_actions = []       # 可用的闲置动作池
        self._follow_mouse = False    # 跟随鼠标模式开关
        self._rotation_on = False     # 「所有宠物轮播」开关（App 同步进来）
        self._move_speed = 1.0        # 移动速度倍率（行走/奔跑/攀爬/跟随）
        self._cur_speeds = {"idle": 1.0, "blink": 1.0, "move": 1.0}  # 供菜单打勾

        # 分区点击：记录按下时位于宠物的哪个部位
        self._press_part = "body"
        self._press_local_x = 0

        self._animator = SpriteAnimator(self)
        self._animator.set_assets(assets)
        self._animator.set_speed(speed)
        self._animator.frame_ready.connect(self._on_frame)

        # 物理刷新循环
        self._tick = QTimer(self)
        self._tick.setInterval(TICK_MS)
        self._tick.timeout.connect(self._physics_step)

        # 闲置计时（每秒检查一次）
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(1000)
        self._idle_timer.timeout.connect(self._idle_tick)
        self._idle_timer.start()

        self._apply_size()
        self._animator.play("idle")

    # ---------- 尺寸 / 缩放 ----------

    def pet_display_size(self) -> tuple[int, int]:
        aw = self._assets.cell_w if self._assets else 192
        ah = self._assets.cell_h if self._assets else 208
        return max(1, round(aw * self._scale)), max(1, round(ah * self._scale))

    def _apply_size(self):
        w, h = self.pet_display_size()
        self.setFixedSize(w, h)

    def set_scale(self, scale: float):
        """缩放对悬浮窗口立即生效（数值与软件模式共用）。"""
        self._scale = max(0.2, min(4.0, float(scale)))
        self._apply_size()
        if self._pixmap:
            self._pixmap = self._pixmap.scaled(
                self.width(), self.height(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
        # 缩放后若停靠在边缘，重新贴边
        if self._dock_side != 0:
            self._snap_to_edge(self._dock_side)
        self.update()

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

    def set_always_on_top(self, on: bool):
        flag = Qt.WindowType.WindowStaysOnTopHint
        if bool(self.windowFlags() & flag) != bool(on):
            visible = self.isVisible()
            self.setWindowFlag(flag, on)
            if visible:
                self.show()

    # ---------- 透明度 ----------

    def set_opacity(self, opacity: float):
        """悬浮宠物不透明度（0.2~1.0），整窗淡入淡出。"""
        self.setWindowOpacity(max(0.2, min(1.0, float(opacity))))

    # ---------- 气泡锚点 ----------

    def head_anchor_global(self) -> QPoint:
        """宠物头顶的全局坐标点（气泡尾巴尖对准这里）。"""
        return QPoint(self.x() + self.width() // 2,
                      self.y() + int(self.height() * 0.08))

    # ---------- 素材 ----------

    def reload_assets(self, assets: PetAssets):
        """切换宠物：接管新素材并释放旧动画状态。"""
        was_following = self._follow_mouse
        self._animator.stop()
        self._assets = assets
        self._animator.set_assets(assets)
        self._apply_size()
        self._pixmap = None
        self._state = ST_ANIM
        self._walk_dir = 0
        self._climb_dir = 0
        self._dock_side = 0
        self._follow_mouse = False   # 先关掉，下面按原状态重新打开
        self._reset_idle()
        self._animator.play("idle")
        if was_following:
            self.set_follow_mouse(True)

    def assets(self) -> PetAssets:
        return self._assets

    # ---------- 渲染 ----------

    def _on_frame(self, pixmap: QPixmap):
        self._pixmap = pixmap
        self.update()

    def paintEvent(self, event):
        if self._pixmap is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(self.rect(), self._pixmap)

    # ---------- 闲置行为 ----------

    def _reset_idle(self):
        """任何主动交互后调用：清零闲置计时。"""
        self._idle_s = 0.0
        self._idle_level = 0
        if self._state == ST_ANIM and self._walk_dir == 0 and self._climb_dir == 0 \
                and not self._follow_mouse:
            self._animator.play("idle")

    def _idle_tick(self):
        """闲置行为：闲置一段时间后随机播一次动作（wait/think/wave），
        播完回 idle，等随机间隔再播下一个——不会一直循环。"""
        if self._state != ST_ANIM or self._walk_dir != 0 or self._climb_dir != 0 \
                or self._follow_mouse:
            self._idle_s = 0.0
            self._idle_level = 0
            return
        self._idle_s += 1
        if self._idle_level == 0 and self._idle_s >= self._next_idle_gap:
            # 构建可用动作池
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
            action = random.choice(actions)
            self._idle_level = 1
            self._animator.play(action, loop=False,
                                on_finish=self._idle_action_done)

    def _idle_action_done(self):
        """一次闲置动作播完：回 idle + 设定下次随机间隔。"""
        import random
        self._idle_level = 0
        self._idle_s = 0
        self._next_idle_gap = random.randint(IDLE_MIN_GAP, IDLE_MAX_GAP)
        if self._state == ST_ANIM and self._walk_dir == 0 and self._climb_dir == 0:
            self._animator.play("idle")

    # ---------- 鼠标交互 ----------

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_pos = e.globalPosition().toPoint()
            self._drag_offset = self._press_pos - self.frameGeometry().topLeft()
            self._drag_moved = False
            self._trail = [(time.monotonic(), self._press_pos.x(), self._press_pos.y())]
            # 分区识别：根据按下位置区分 头部/身体/脚部
            local = e.position().toPoint()
            self._press_local_x = local.x()
            h = max(1, self.height())
            if local.y() < h * 0.40:
                self._press_part = "head"
            elif local.y() < h * 0.75:
                self._press_part = "body"
            else:
                self._press_part = "feet"
            self._state = ST_DRAG
            self._walk_dir = 0
            self._climb_dir = 0
            self._dock_side = 0          # 一抓住就脱离停靠
            self._tick.stop()
            self._reset_idle()
            self._animator.play("drag")
        elif e.button() == Qt.MouseButton.RightButton:
            self._show_menu(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self._state != ST_DRAG:
            return
        gp = e.globalPosition().toPoint()
        if (gp - self._press_pos).manhattanLength() > CLICK_MOVE_PX:
            self._drag_moved = True
        self._trail.append((time.monotonic(), gp.x(), gp.y()))
        # 只保留最近 120ms 的轨迹
        t_now = time.monotonic()
        while self._trail and t_now - self._trail[0][0] > 0.12:
            self._trail.pop(0)
        self.move_clamped(gp - self._drag_offset)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._state != ST_DRAG:
            return
        gp = e.globalPosition().toPoint()
        if not self._drag_moved:
            # 轻点宠物：按按下的部位区分动作
            self._state = ST_ANIM
            self._handle_part_click()
            return
        # 抛掷：由最近轨迹估算初速度
        self._trail.append((time.monotonic(), gp.x(), gp.y()))
        vx = vy = 0.0
        if len(self._trail) >= 2:
            (t0, x0, y0), (t1, x1, y1) = self._trail[0], self._trail[-1]
            dt = max(0.016, t1 - t0)
            vx = (x1 - x0) / dt * (TICK_MS / 1000.0)
            vy = (y1 - y0) / dt * (TICK_MS / 1000.0)
        self._vx = max(-40.0, min(40.0, vx))
        self._vy = max(-40.0, min(40.0, vy))
        self._hard_fell = False

        # 轻轻放到屏幕左/右边缘 -> 吸附停靠，不受重力
        s = self._screen_rect()
        near_left = self.x() <= s.left() + DOCK_ZONE
        near_right = self.x() + self.width() >= s.right() - DOCK_ZONE
        gentle = abs(self._vx) < 3.0 and abs(self._vy) < 3.0
        if gentle and (near_left or near_right):
            side = -1 if near_left else 1
            self._dock(side)
            return

        self._state = ST_FLY
        self._tick.start()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._state == ST_ANIM:
            self._reset_idle()
            self._happy_jump()

    # ---------- 边缘停靠 ----------

    def _dock(self, side: int):
        """吸附到屏幕左(-1)/右(1)边缘，垂直位置保持在松手处。"""
        self._state = ST_ANIM
        self._dock_side = side
        self._vx = self._vy = 0.0
        self._snap_to_edge(side)
        self._animator.play("idle")
        self._tick.stop()

    def _snap_to_edge(self, side: int):
        s = self._screen_rect()
        x = s.left() if side < 0 else s.right() - self.width() + 1
        y = max(s.top() + 4, min(self.y(), s.bottom() - self.height() + 1))
        self.move(x, y)

    def _undock(self):
        """脱离边缘：向屏幕内轻跳，受重力落回地面（始终轻柔落地，不算重摔）。"""
        if self._dock_side == 0:
            return
        inward = 1 if self._dock_side < 0 else -1
        self._dock_side = 0
        self._climb_dir = 0
        self._vx = inward * 3.0
        self._vy = 0.0
        self._hard_fell = False
        self._gentle_land = True      # 脱离边缘是主动轻跳，落地不播摔晕
        self._state = ST_FLY
        self._tick.start()

    # ---------- 物理步进（抛掷 / 滑行 / 行走 / 沿边爬）----------

    def _screen_rect(self):
        return QGuiApplication.primaryScreen().availableGeometry()

    def move_clamped(self, pos: QPoint):
        """边界限制：窗口任何情况下都不会被移出屏幕可视区域。"""
        s = self._screen_rect()
        x = max(s.left(), min(pos.x(), s.right() - self.width() + 1))
        y = max(s.top(), min(pos.y(), s.bottom() - self.height() + 1))
        self.move(x, y)

    def _floor_y(self) -> int:
        s = self._screen_rect()
        return s.bottom() - self.height() + 1

    def _physics_step(self):
        s = self._screen_rect()
        pos = self.pos()

        if self._state == ST_FLY:
            self._vx *= 0.995
            self._vy += GRAVITY
            nx = pos.x() + int(self._vx)
            ny = pos.y() + int(self._vy)
            # 左右墙壁
            if nx < s.left():
                nx, self._vx = s.left(), -self._vx * 0.4
            elif nx > s.right() - self.width() + 1:
                nx, self._vx = s.right() - self.width() + 1, -self._vx * 0.4
            # 顶部
            if ny < s.top():
                ny, self._vy = s.top(), 0.0
            floor = self._floor_y()
            if ny >= floor:
                ny = floor
                # 首次重重触地即记为"重摔"（之后弹跳会衰减，不能在停下时才判断）
                if self._vy >= HARD_FALL_V:
                    self._hard_fell = True
                if self._vy > 2.5:
                    self._vy = -self._vy * 0.25      # 小弹跳
                else:
                    self._vy = 0.0
                    if abs(self._vx) > THROW_STOP_V:
                        self._vx *= FRICTION          # 落地后惯性滑行
                    else:
                        self._vx = 0.0
                        hard = self._hard_fell and not self._gentle_land
                        self._hard_fell = False
                        self._gentle_land = False
                        self._tick.stop()
                        self._land_and_settle(hard)
                        return
            self.move(nx, ny)

        elif self._state == ST_ANIM:
            # ---- 跟随鼠标模式（优先级最高，接管行走控制）----
            if self._follow_mouse and self._dock_side == 0:
                cursor_x = QCursor.pos().x()
                center_x = pos.x() + self.width() // 2
                dx = cursor_x - center_x
                if abs(dx) <= FOLLOW_NEAR_PX:
                    # 够近了，停下待机（保持 tick 运行，鼠标移走后能立刻追）
                    if self._walk_dir != 0:
                        self._walk_dir = 0
                        self._animator.play("idle")
                else:
                    new_dir = 1 if dx > 0 else -1
                    if self._walk_dir != new_dir:
                        self._walk_dir = new_dir
                        self._reset_idle()
                        self._refresh_walk_anim()
                    speed = max(2, round(FOLLOW_SPEED * self._scale * self._move_speed))
                    nx = pos.x() + new_dir * speed
                    nx = max(s.left(), min(nx, s.right() - self.width() + 1))
                    self.move(nx, self._floor_y())
                return
            # ---- 正常键盘行走 / 停靠爬行 ----
            if self._dock_side != 0 and self._climb_dir != 0:
                # 沿屏幕边缘上下爬
                speed = max(2, round(3 * self._scale * self._move_speed))
                ny = pos.y() + self._climb_dir * speed
                ny = max(s.top() + 4, min(ny, s.bottom() - self.height() + 1))
                self.move(pos.x(), ny)
            elif self._dock_side == 0 and self._walk_dir != 0:
                # 地面水平走/跑
                speed = max(2, round((7 if self._running else 4) * self._scale
                                     * self._move_speed))
                nx = pos.x() + self._walk_dir * speed
                nx = max(s.left(), min(nx, s.right() - self.width() + 1))
                if nx == pos.x():
                    # 被屏幕边缘挡住：停下
                    self._set_walk(0)
                    return
                self.move(nx, self._floor_y())

    def _land_and_settle(self, hard: bool = False):
        """落地：重摔播摔晕动画，否则播落地动画；都没有就直接回待机。"""
        self._state = ST_ANIM
        self._reset_idle()
        if hard and self._assets.has_state("fail"):
            self._animator.play("fail", loop=False,
                                on_finish=self._after_land)
        elif self._assets.has_state("land"):
            self._animator.play("land", loop=False,
                                on_finish=self._after_land)
        else:
            self._after_land()

    def _after_land(self):
        """落地动画结束后：如果跟随鼠标模式还开着就继续追，否则回待机。"""
        if self._state != ST_ANIM:
            return
        if self._follow_mouse:
            self._walk_dir = 0
            self._tick.start()
        else:
            self._animator.play("idle")

    def _back_to_idle(self):
        if self._state == ST_ANIM:
            self._animator.play("idle")

    # ---------- 键盘 ----------

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key.Key_Shift:
            self._running = True
            self._refresh_walk_anim()
            return
        if self._dock_side != 0:
            # 停靠边缘：W/S 或 ↑/↓ 沿边爬；朝内的方向键脱离
            if key in (Qt.Key.Key_W, Qt.Key.Key_Up):
                self._set_climb(-1)
            elif key in (Qt.Key.Key_S, Qt.Key.Key_Down):
                self._set_climb(1)
            elif (self._dock_side < 0 and key in (Qt.Key.Key_D, Qt.Key.Key_Right)) or \
                 (self._dock_side > 0 and key in (Qt.Key.Key_A, Qt.Key.Key_Left)):
                self._undock()
            self.setFocus()
            return
        if key in (Qt.Key.Key_A, Qt.Key.Key_Left):
            self._set_walk(-1)
        elif key in (Qt.Key.Key_D, Qt.Key.Key_Right):
            self._set_walk(1)
        elif key == Qt.Key.Key_W and self._state == ST_ANIM and not self._tick.isActive():
            self._happy_jump()
        elif key == Qt.Key.Key_S:
            self._set_walk(0)
        self.setFocus()

    def keyReleaseEvent(self, e):
        key = e.key()
        if key == Qt.Key.Key_Shift:
            self._running = False
            self._refresh_walk_anim()
            return
        if self._dock_side != 0:
            if key in (Qt.Key.Key_W, Qt.Key.Key_Up) and self._climb_dir == -1:
                self._set_climb(0)
            elif key in (Qt.Key.Key_S, Qt.Key.Key_Down) and self._climb_dir == 1:
                self._set_climb(0)
            return
        if key in (Qt.Key.Key_A, Qt.Key.Key_Left) and self._walk_dir == -1:
            self._set_walk(0)
        elif key in (Qt.Key.Key_D, Qt.Key.Key_Right) and self._walk_dir == 1:
            self._set_walk(0)

    def _set_walk(self, direction: int):
        if self._state != ST_ANIM or self._dock_side != 0:
            return
        if self._walk_dir == direction:
            return
        self._walk_dir = direction
        self._reset_idle()
        if direction == 0:
            self._animator.play("idle")
            self._tick.stop()
        else:
            self._refresh_walk_anim()
            self._tick.start()
            self.move(self.x(), self._floor_y())  # 贴回屏幕底部地面

    def _refresh_walk_anim(self):
        """根据方向 + 是否快跑切换 walk/run 动画。"""
        if self._walk_dir == 0 or self._state != ST_ANIM:
            return
        if self._running and self._assets.has_state("run_right"):
            self._animator.play("run_left" if self._walk_dir < 0 else "run_right")
        else:
            self._animator.play("walk_left" if self._walk_dir < 0 else "walk_right")

    def _set_climb(self, direction: int):
        if self._state != ST_ANIM or self._dock_side == 0:
            return
        if self._climb_dir == direction:
            return
        self._climb_dir = direction
        self._reset_idle()
        if direction == 0:
            self._animator.play("idle")
            self._tick.stop()
        else:
            # 沿边爬用侧身走路动画
            self._animator.play("walk_right" if direction < 0 else "walk_left")
            self._tick.start()

    # ---------- 互动动作 ----------

    def _play_once(self, state: str, fallback_state: str = "idle"):
        """播放一次某动作，结束后回 fallback；素材缺失则直接播 fallback。"""
        if self._assets.has_state(state):
            self._animator.play(state, loop=False,
                                on_finish=lambda: self._back_to_idle()
                                if self._state == ST_ANIM else None)
        else:
            self._animator.play(fallback_state)

    # ---------- 跟随鼠标 ----------

    def set_rotation_on(self, on: bool):
        """同步「所有宠物轮播」开关状态（App 调用，仅更新菜单勾选）。"""
        self._rotation_on = bool(on)

    def set_follow_mouse(self, on: bool):
        """开启/关闭跟随鼠标模式（纯状态设置，不发信号，避免递归崩溃）。"""
        on = bool(on)
        if self._follow_mouse == on:
            return
        self._follow_mouse = on
        if on:
            # 如果正停靠边缘，先脱离
            if self._dock_side != 0:
                self._undock()
            # 中断闲置动作，开始追踪
            self._idle_level = 0
            self._walk_dir = 0
            self._state = ST_ANIM
            self._tick.start()
        else:
            # 关闭：停下回待机
            self._walk_dir = 0
            if self._state == ST_ANIM:
                self._animator.play("idle")
            self._tick.stop()

    def is_following_mouse(self) -> bool:
        return self._follow_mouse

    def _resume_after_action(self, was_follow: bool):
        """互动动作（挥手等）结束后恢复跟随或回待机。"""
        if self._state != ST_ANIM:
            return
        if was_follow:
            self._follow_mouse = True
            self._walk_dir = 0
            self._tick.start()
        else:
            self._animator.play("idle")

    def _happy_jump(self):
        """W 键 / 双击：原地开心跳一下。"""
        if self._state != ST_ANIM or self._tick.isActive():
            return
        if self._dock_side != 0:
            return
        self._vy = -7.5
        self._vx = 0.0
        self._hard_fell = False
        self._gentle_land = True
        self._state = ST_FLY
        if self._assets.has_state("jump"):
            self._animator.play("jump", loop=True)
        self._tick.start()

    # ---------- 分区点击动作 ----------

    def _handle_part_click(self):
        """根据按下部位触发不同动作：头=挥手，身体=跳跃，脚=走路。"""
        part = self._press_part
        # 停靠在屏幕边缘时只挥手（边缘上下爬需要键盘）
        if self._dock_side != 0:
            part = "head"

        if part == "head":
            self._reset_idle()
            was_follow = self._follow_mouse
            self._follow_mouse = False    # 挥手期间暂停跟随，结束再恢复
            if self._assets.has_state("wave"):
                self._animator.play("wave", loop=False,
                                    on_finish=lambda: self._resume_after_action(was_follow))
            else:
                self._animator.play("idle")
                self._resume_after_action(was_follow)
        elif part == "body":
            # 跳跃：跟随状态保持，落地后 _after_land 自动继续追踪
            self._reset_idle()
            self._happy_jump()
        else:
            # 脚部：朝点击的那一侧走两步
            direction = 1 if self._press_local_x >= self.width() // 2 else -1
            self._take_steps(direction, self._follow_mouse)

    def _take_steps(self, direction: int, resume_follow: bool = False):
        """走一小段路（约 0.7 秒），然后停下；结束后可恢复跟随。"""
        if self._state != ST_ANIM or self._dock_side != 0:
            self._resume_after_action(resume_follow)
            return
        self._follow_mouse = False
        self._walk_dir = direction
        self._reset_idle()
        self._refresh_walk_anim()
        self._tick.start()

        def done():
            if self._walk_dir == direction:
                self._walk_dir = 0
                self._tick.stop()
            self._resume_after_action(resume_follow)

        QTimer.singleShot(700, done)

    # ---------- 右键菜单 ----------

    def _add_speed_submenu(self, parent_menu: QMenu, title: str, group: str):
        """添加一个速度档位子菜单（结构与「缩放大小」相同）。"""
        sub = parent_menu.addMenu(title)
        grp = QActionGroup(sub)
        grp.setExclusive(True)
        current = self._cur_speeds.get(group, 1.0)
        for v in PET_SPEED_OPTIONS:
            a = sub.addAction(f"{int(v * 100)}%")
            a.setCheckable(True)
            a.setChecked(abs(v - current) < 1e-6)
            a.triggered.connect(lambda _c, g=group, val=v:
                                self.pet_speed_changed.emit(g, val))
            grp.addAction(a)

    def _add_speed_menu(self, parent_menu: QMenu):
        """速度调节入口：单个「速度设置」菜单，内含待机/眨眼/移动三个子选项。"""
        speed_menu = parent_menu.addMenu("速度设置")
        self._add_speed_submenu(speed_menu, "待机速度", "idle")
        self._add_speed_submenu(speed_menu, "眨眼表情", "blink")
        self._add_speed_submenu(speed_menu, "移动速度", "move")

    def _show_menu(self, global_pos: QPoint):
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        items = Config().get_menu_items()
        added_any = False
        def _sep():
            nonlocal added_any
            if added_any:
                menu.addSeparator()
            added_any = False

        act_sel = act_next = act_mode = None
        if items.get("select"):
            act_sel = menu.addAction("选择宠物")
            added_any = True
        if items.get("rotation"):
            act_next = menu.addAction("所有宠物轮播")
            act_next.setCheckable(True)
            act_next.setChecked(self._rotation_on)
            added_any = True
        if items.get("mode_switch"):
            act_mode = menu.addAction("切换到软件模式")
            added_any = True
        _sep()

        if items.get("zoom"):
            zoom_menu = menu.addMenu("缩放大小")
            zoom_group = QActionGroup(zoom_menu)
            zoom_group.setExclusive(True)
            for s in SCALE_OPTIONS:
                a = zoom_menu.addAction(f"{int(s * 100)}%")
                a.setCheckable(True)
                a.setChecked(abs(s - self._scale) < 1e-6)
                a.triggered.connect(lambda _c, v=s: self.scale_changed.emit(v))
                zoom_group.addAction(a)
            added_any = True

        if items.get("speed"):
            self._add_speed_menu(menu)
            added_any = True

        act_top = act_follow = None
        if items.get("topmost"):
            act_top = menu.addAction("窗口置顶")
            act_top.setCheckable(True)
            act_top.setChecked(bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
            added_any = True
        if items.get("follow"):
            act_follow = menu.addAction("跟随鼠标")
            act_follow.setCheckable(True)
            act_follow.setChecked(self._follow_mouse)
            added_any = True
        _sep()

        act_bubble = None
        if items.get("bubble"):
            act_bubble = menu.addAction("留句话…（头顶小气泡）")
            added_any = True

        act_prefs = menu.addAction("设置")
        added_any = True
        _sep()

        act_reset = act_hide = None
        if items.get("reset"):
            act_reset = menu.addAction("重置位置")
            added_any = True
        if items.get("hide"):
            act_hide = menu.addAction("隐藏宠物")
            added_any = True
        _sep()

        act_quit = menu.addAction("退出 PetBox")

        chosen = menu.exec(global_pos)
        if chosen is None:
            return
        if chosen == act_mode:
            self.mode_switch_requested.emit()
        elif chosen == act_sel:
            self.selector_requested.emit()
        elif chosen == act_next:
            self.rotation_toggled.emit(act_next.isChecked())
        elif chosen == act_bubble:
            self.bubble_input_requested.emit()
        elif chosen == act_prefs:
            self.settings_requested.emit()
        elif chosen == act_top:
            self.topmost_changed.emit(not bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
        elif chosen == act_follow:
            new_val = not self._follow_mouse
            self.set_follow_mouse(new_val)
            self.follow_mouse_changed.emit(new_val)
        elif chosen == act_reset:
            self.reset_position_requested.emit()
        elif chosen == act_hide:
            self.hide_requested.emit()
        elif chosen == act_quit:
            self.quit_requested.emit()

    def reset_position(self):
        """一键放回屏幕中央底部（同时取消边缘停靠）。"""
        s = self._screen_rect()
        self._dock_side = 0
        self._climb_dir = 0
        self._walk_dir = 0
        self._tick.stop()
        self._state = ST_ANIM
        self._reset_idle()
        self.move_clamped(QPoint(s.center().x() - self.width() // 2,
                                 s.bottom() - self.height() + 1))
        if self._follow_mouse:
            self._tick.start()    # 重置到中间后继续追鼠标

    # ---------- 显示辅助 ----------

    def show_at(self, pos: QPoint | None = None):
        if pos is not None:
            self.move_clamped(pos)
        elif self._screen_rect().right() < self.x() + self.width():
            self.reset_position()
        self.show()
        self.raise_()
        self.setFocus()
