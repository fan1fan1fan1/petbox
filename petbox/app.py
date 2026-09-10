# -*- coding: utf-8 -*-
"""PetBox 应用控制器。

- 承载两种窗口模式（桌面悬浮 / 软件模式）的热切换，不需要重启程序
- 悬浮置顶开关、缩放（两模式共用数值）、动画速度（全局保存）
- 系统托盘（隐藏后可恢复）、全局快捷键 Ctrl+Alt+P 快速切换模式
- 多宠物切换时释放上一只宠物占用的图片资源，避免内存持续上涨
- 素材损坏时弹出友好提示，程序继续运行
"""
import ctypes
import ctypes.wintypes
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QPoint, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QMenu, QMessageBox, QSystemTrayIcon)

from .config import APP_NAME, BG_PATH, CONFIG_PATH, ICON_PATH, Config
from .floating_pet import FloatingPetWidget
from .pet_loader import PetAssets, list_pets
from .selector import PetSelector
from .stage_window import StageWindow
from . import theme

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
HOTKEY_ID = 1            # Ctrl+Alt+P


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    """Windows 全局热键过滤器（原生 RegisterHotKey）。"""

    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_MSG":
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    self._callback()
                    return True, 0
            except Exception:
                pass
        return False, 0


class PetBoxApp(QApplication):
    """PetBox 主应用。"""

    def __init__(self, argv):
        super().__init__(argv)
        self.setApplicationName(APP_NAME)
        self.setWindowIcon(QIcon(ICON_PATH))
        self.setQuitOnLastWindowClosed(False)
        # 中文字体兜底，保证 Windows 上界面文字清晰显示
        from PySide6.QtGui import QFont
        font = QFont("Microsoft YaHei UI", 10)
        if not font.exactMatch():
            font = QFont("Microsoft YaHei", 10)
        self.setFont(font)
        # 全局菜单统一使用图标同款奶油/棕/薄荷绿画风
        self.setStyleSheet(theme.MENU_QSS)

        self.config = Config()
        self.pets: list[PetAssets] = []
        self.broken: list[tuple[str, str]] = []
        self.assets: PetAssets | None = None
        self.floating: FloatingPetWidget | None = None
        self.stage: StageWindow | None = None
        self.selector: PetSelector | None = None
        self._quitting = False

        # ---- 扫描宠物素材 ----
        self.pets, self.broken = list_pets()
        if not self.pets:
            # 一只宠物都没有：友好提示后退出，不崩溃
            msg = "未在 src/pet 目录下找到任何可用的宠物素材。\n\n" \
                  "每个宠物文件夹需要包含 pet.json 和 spritesheet.webp。"
            if self.broken:
                msg += "\n\n问题详情：\n" + "\n".join(
                    f"· {name}：{reason}" for name, reason in self.broken)
            QMessageBox.critical(None, "没有可用宠物", msg)
            sys.exit(1)

        # ---- 当前宠物 ----
        wanted = self.config.get("pet_id")
        current = next((p for p in self.pets if p.pet_id == wanted), None)
        if current is None:
            current = self.pets[0]
        self.assets = current

        # ---- 托盘 ----
        self.tray = QSystemTrayIcon(QIcon(ICON_PATH), self)
        self.tray.setToolTip(f"{APP_NAME} · Ctrl+Alt+P 切换模式")
        self._build_tray_menu()
        self.tray.show()

        # ---- 悬浮宠物窗口 ----
        pos = self.config.get("floating_pos")
        self.floating = FloatingPetWidget(
            self.assets,
            scale=self.config.get("scale"),
            speed=1.0,
            always_on_top=self.config.get("always_on_top"))
        self.floating.mode_switch_requested.connect(lambda: self.switch_mode())
        self.floating.selector_requested.connect(self.show_selector)
        self.floating.hide_requested.connect(self.hide_floating)
        self.floating.quit_requested.connect(self.quit_all)
        self.floating.scale_changed.connect(self.set_scale)
        self.floating.topmost_changed.connect(self.set_always_on_top)
        self.floating.follow_mouse_changed.connect(self.set_follow_mouse)
        self.floating.reset_position_requested.connect(
            lambda: self.floating.reset_position())
        start_pos = None
        if isinstance(pos, list) and len(pos) == 2:
            start_pos = QPoint(int(pos[0]), int(pos[1]))
        if self.config.get("mode") == "floating":
            self.floating.show_at(start_pos)
        else:
            self.floating.hide()
        # 从配置恢复跟随鼠标设置
        if self.config.get("follow_mouse"):
            self.floating.set_follow_mouse(True)

        # ---- 软件模式窗口 ----
        self._build_stage()

        # ---- 选择界面（首次运行时打开）----
        if not self.config.get("first_run_done"):
            QTimer.singleShot(200, self.show_selector)

        # ---- 全局热键 Ctrl+Alt+P ----
        self._hotkey_ok = False
        self._filter = None
        if sys.platform == "win32":
            user32 = ctypes.windll.user32
            self._hotkey_ok = bool(user32.RegisterHotKey(
                None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x50))
            if self._hotkey_ok:
                self._filter = _WinHotkeyFilter(self.toggle_mode)
                self.installNativeEventFilter(self._filter)
        # 应用内快捷键兜底（应用级上下文，任一窗口聚焦都能触发）
        sc = QShortcut(QKeySequence("Ctrl+Alt+P"), self.floating)
        sc.setContext(Qt.ShortcutContext.ApplicationShortcut)
        sc.activated.connect(self.toggle_mode)

        # ---- 素材问题提示（不崩溃）----
        if self.broken:
            lines = "\n".join(f"· {name}：{reason}" for name, reason in self.broken)
            QMessageBox.warning(
                None, "部分宠物素材无法加载",
                f"以下宠物素材存在问题，已被跳过：\n\n{lines}\n\n"
                f"其他宠物不受影响。配置文件位置：{CONFIG_PATH}")

    # ---------- 软件模式窗口 ----------

    def _build_stage(self):
        geo = self.config.get("stage_geo")
        self.stage = StageWindow(
            self.assets,
            BG_PATH,
            scale=self.config.get("scale"),
            speed=1.0)
        if isinstance(geo, list) and len(geo) == 4:
            self.stage.setGeometry(int(geo[0]), int(geo[1]), int(geo[2]), int(geo[3]))
        self.stage.mode_switch_requested = lambda: self.switch_mode()
        self.stage.selector_requested = self.show_selector
        self.stage.scale_changed = self.set_scale
        self.stage.close_to_tray_requested = self.hide_stage
        if self.config.get("mode") == "software":
            self.stage.show()

    # ---------- 宠物切换（释放旧资源）----------

    def switch_pet(self, pet_id: str):
        if self.assets is not None and pet_id == self.assets.pet_id:
            return
        folder = next((p.folder for p in self.pets if p.pet_id == pet_id), None)
        if folder is None:
            return
        try:
            new_assets = PetAssets(folder)
        except Exception as e:
            QMessageBox.warning(self.floating or self.stage or None, "切换失败",
                                f"宠物 {pet_id} 的素材无法加载：\n{e}")
            return

        old = self.assets
        self.assets = new_assets
        if self.floating is not None:
            self.floating.reload_assets(new_assets)
        if self.stage is not None:
            self.stage.reload_assets(new_assets)
        # 旧素材释放：必须在窗口换用新素材之后
        if old is not None:
            old.cleanup()
        self.config.set("pet_id", pet_id)

    # ---------- 缩放（全局共用，悬浮/软件同一数值）----------

    def set_scale(self, v: float):
        self.config.set("scale", float(v))
        if self.floating is not None:
            self.floating.set_scale(v)
        if self.stage is not None:
            self.stage.set_scale(v)

    def set_always_on_top(self, on: bool):
        self.config.set("always_on_top", bool(on))
        if self.floating is not None:
            self.floating.set_always_on_top(on)

    def set_follow_mouse(self, on: bool):
        self.config.set("follow_mouse", bool(on))
        if self.floating is not None:
            self.floating.set_follow_mouse(on)

    # ---------- 模式切换 ----------

    def toggle_mode(self):
        self.switch_mode()

    def switch_mode(self):
        """悬浮模式 <-> 软件模式，不重启程序。"""
        mode = self.config.get("mode")
        if mode == "floating":
            self.switch_mode_to("software")
        else:
            self.switch_mode_to("floating")

    def switch_mode_to(self, mode: str):
        if mode == "software":
            if self.floating is not None and self.floating.isVisible():
                self.config.set("floating_pos", [self.floating.x(), self.floating.y()])
            if self.floating is not None:
                self.floating.hide()
            if self.stage is not None:
                self.stage.refresh_mode_button("software")
                self.stage.show()
                self.stage.raise_()
                self.stage.activateWindow()
            self.config.set("mode", "software")
        else:
            if self.stage is not None:
                self.stage.hide()
            if self.floating is not None:
                self.floating.show_at(self.floating.pos())
            self.config.set("mode", "floating")
        self.tray.setToolTip(f"{APP_NAME} · Ctrl+Alt+P 切换模式（当前："
                             f"{'软件模式' if mode == 'software' else '悬浮模式'}）")

    # ---------- 窗口显示 / 隐藏 ----------

    def show_selector(self):
        if self.selector is None:
            infos = [{"id": p.pet_id, "display_name": p.display_name, "folder": p.folder}
                     for p in self.pets]
            self.selector = PetSelector(infos)
        self.selector.set_selected(self.assets.pet_id if self.assets else None)
        self.selector.show()
        self.selector.raise_()
        self.selector.activateWindow()

    def hide_floating(self):
        if self.floating is not None:
            self.config.set("floating_pos", [self.floating.x(), self.floating.y()])
            self.floating.hide()
        self.tray.showMessage(APP_NAME, "宠物已隐藏，点击托盘图标可随时唤回。",
                              QSystemTrayIcon.MessageIcon.Information, 2500)

    def hide_stage(self):
        if self.stage is not None:
            self.config.set("stage_geo", [self.stage.x(), self.stage.y(),
                                          self.stage.width(), self.stage.height()])
            self.stage.hide()
        self.tray.showMessage(APP_NAME, "PetBox 已收起到托盘。",
                              QSystemTrayIcon.MessageIcon.Information, 2500)

    def launch_from_selector(self, mode: str):
        """选择界面里的启动按钮。"""
        pet_id = self.selector.selected_id() if self.selector else None
        if pet_id and (self.assets is None or pet_id != self.assets.pet_id):
            self.switch_pet(pet_id)
        self.config.set("first_run_done", True)
        if self.selector is not None:
            self.selector.hide()
        self.switch_mode_to(mode)

    # ---------- 托盘 ----------

    def _build_tray_menu(self):
        self.tray_menu = QMenu()
        menu = self.tray_menu

        act_show = menu.addAction("显示 / 隐藏宠物")
        act_show.triggered.connect(self.toggle_floating_visible)
        act_sel = menu.addAction("选择宠物…")
        act_sel.triggered.connect(self.show_selector)
        act_mode = menu.addAction("切换模式（Ctrl+Alt+P）")
        act_mode.triggered.connect(self.toggle_mode)
        menu.addSeparator()
        act_top = menu.addAction("悬浮窗口置顶")
        act_top.setCheckable(True)
        act_top.setChecked(bool(self.config.get("always_on_top")))
        act_top.triggered.connect(lambda on: self.set_always_on_top(on))
        act_follow = menu.addAction("跟随鼠标")
        act_follow.setCheckable(True)
        act_follow.setChecked(bool(self.config.get("follow_mouse")))
        act_follow.triggered.connect(lambda on: self.set_follow_mouse(on))
        menu.addSeparator()
        act_quit = menu.addAction("退出 PetBox")
        act_quit.triggered.connect(self.quit_all)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.toggle_floating_visible()

    def toggle_floating_visible(self):
        if self.floating is None:
            return
        if self.floating.isVisible():
            self.hide_floating()
        else:
            mode = self.config.get("mode")
            if mode != "floating":
                self.switch_mode_to("floating")
            else:
                self.floating.show_at(self.floating.pos())

    # ---------- 退出 ----------

    def quit_all(self):
        if self._quitting:
            return
        self._quitting = True
        # 位置/尺寸无论窗口当前是否可见都保存，下次启动自动恢复
        if self.floating is not None:
            self.config.set("floating_pos", [self.floating.x(), self.floating.y()],
                            autosave=False)
        if self.stage is not None:
            self.config.set("stage_geo", [self.stage.x(), self.stage.y(),
                                          self.stage.width(), self.stage.height()],
                            autosave=False)
        self.config.set("first_run_done", True, autosave=False)
        self.config.save()
        if sys.platform == "win32" and self._hotkey_ok:
            ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
        self.tray.hide()
        self.quit()
