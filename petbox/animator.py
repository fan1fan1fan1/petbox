# -*- coding: utf-8 -*-
"""PetBox 动画播放控制器。

QTimer 定时切换精灵帧：
- 读取 PetAssets 的帧数、基准帧率，自动管理每段动画的播放速度与循环属性
- 全局速度倍率实时生效（切换宠物后依然保留，由配置持久化）
- 支持循环动画与单次动画（播放完毕回调，例如落地动作结束后回到待机）
"""
from PySide6.QtCore import QObject, Qt, QTimer, Signal


class SpriteAnimator(QObject):
    """精灵帧动画驱动器。

    信号:
        frame_ready(QPixmap): 每切到一帧发射，携带渲染用的 QPixmap
        finished(str): 单次动画播放完毕发射，携带状态名
    """

    frame_ready = Signal(object)   # QPixmap
    finished = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._assets = None
        self._state = "idle"
        self._index = 0
        self._loop = True
        self._speed = 1.0            # 全局速度倍率
        self._idle_speed = 1.0       # 待机动倍率（idle 站立身体动作）
        self._blink_speed = 1.0      # 眨眼睛/表情倍率（wait/think/wave/poke）
        self._move_speed = 1.0       # 移动倍率（walk/run/jump）
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.timeout.connect(self._on_tick)
        self._on_finish_cb = None

    def set_assets(self, assets):
        self.stop()
        self._assets = assets

    def set_speed(self, multiplier: float):
        """设置全局速度倍率（0.1 ~ 5.0），对当前动画立即生效。"""
        self._speed = max(0.1, min(5.0, float(multiplier)))
        if self._timer.isActive():
            self._restart_timer()

    def set_group_speeds(self, idle: float = 1.0, blink: float = 1.0,
                         move: float = 1.0):
        """按动作组分别设置速度倍率，立即对当前播放中的动画生效。"""
        self._idle_speed = max(0.1, min(5.0, float(idle)))
        self._blink_speed = max(0.1, min(5.0, float(blink)))
        self._move_speed = max(0.1, min(5.0, float(move)))
        if self._timer.isActive():
            self._restart_timer()

    @property
    def idle_speed(self) -> float:
        return self._idle_speed

    @property
    def blink_speed(self) -> float:
        return self._blink_speed

    @property
    def move_speed(self) -> float:
        return self._move_speed

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def state(self) -> str:
        return self._state

    def play(self, state: str, loop: bool = True, on_finish=None, restart_if_same: bool = True):
        """切换到指定语义动画状态。

        state: idle / walk_right / walk_left / wave / jump / drag / land / poke
        loop:  是否循环播放
        on_finish: 单次动画播完后的回调
        """
        if self._assets is None:
            return
        row, mirror, frames = self._assets.anim_info(state)
        if row is None or frames == 0:
            # 该状态缺素材：直接视为播完，走回调回退
            if on_finish:
                on_finish()
            return
        if state == self._state and self._timer.isActive():
            if not restart_if_same:
                return
        self._state = state
        self._loop = loop
        self._on_finish_cb = on_finish
        self._index = 0
        self._emit_current()
        self._restart_timer()

    def stop(self):
        self._timer.stop()

    def _restart_timer(self):
        fps = self._assets.state_fps(self._state) * self._speed * self._group_multiplier()
        fps = max(1.0, fps)
        self._timer.start(int(1000 / fps))

    def _group_multiplier(self) -> float:
        """根据当前动画所属动作组返回对应的速度倍率。"""
        s = self._state
        if s == "idle":
            return self._idle_speed
        if s in ("wait", "think", "wave", "poke"):
            return self._blink_speed
        if s in ("walk_left", "walk_right", "run_left", "run_right", "jump"):
            return self._move_speed
        # drag / land / fail 为物理被动动作，使用标准速度（无倍率）
        return 1.0

    def _on_tick(self):
        if self._assets is None:
            self._timer.stop()
            return
        _, _, frames = self._assets.anim_info(self._state)
        if frames == 0:
            self._timer.stop()
            return
        self._index += 1
        if self._index >= frames:
            if self._loop:
                self._index = 0
            else:
                self._index = frames - 1
                self._timer.stop()
                self._emit_current()
                cb = self._on_finish_cb
                self._on_finish_cb = None
                if cb:
                    cb()
                self.finished.emit(self._state)
                return
        self._emit_current()

    def _emit_current(self):
        pm = self._assets.frame_of_state(self._state, self._index)
        if pm is not None:
            self.frame_ready.emit(pm)
