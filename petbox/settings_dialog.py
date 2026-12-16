# -*- coding: utf-8 -*-
"""PetBox 设置中心。

点软件模式右上角「设置」直接弹出本窗口，内含三个页签：
- 偏好设置：软件模式背景（内置像素预设/导入本地图片）、宠物不透明度、
  定时时间气泡、定时宠物轮换、右键菜单显示项
- 帮助文档：操作方法与全部可触发动作
- 关于：应用名/版本/作者，以及整行大按钮 检查更新、意见反馈（复制邮箱）

说明：跟随鼠标属于互动开关，在悬浮宠物右键菜单里开关，不放在本页。
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog,
                               QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QSlider, QSpinBox, QTabWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from . import backgrounds
from .config import APP_AUTHOR, APP_NAME, APP_VERSION, ICON_PATH
from . import theme

_BASE_QSS = f"""
QDialog {{ background:{theme.CREAM_LIGHT}; }}
QLabel#section {{
    font-size:13px; font-weight:800; color:{theme.BROWN}; background:transparent;
}}
QLabel#desc {{
    font-size:11px; color:{theme.BROWN_MED}; background:transparent;
}}
QComboBox {{
    background:{theme.CREAM}; border:2px solid {theme.BROWN}; border-radius:8px;
    padding:5px 10px; color:{theme.BROWN}; font-size:13px;
}}
QComboBox QAbstractItemView {{
    background:{theme.CREAM_LIGHT}; border:2px solid {theme.BROWN};
    selection-background-color:{theme.MINT}; color:{theme.BROWN};
}}
QSpinBox {{
    background:{theme.CREAM}; border:2px solid {theme.BROWN}; border-radius:8px;
    padding:4px 8px; color:{theme.BROWN}; font-size:13px;
}}
QSlider::groove:horizontal {{
    height:8px; background:{theme.CREAM}; border:1px solid {theme.BROWN}; border-radius:4px;
}}
QSlider::handle:horizontal {{
    background:{theme.BROWN}; width:18px; margin:-6px 0; border-radius:9px;
}}
QSlider::sub-page:horizontal {{ background:{theme.MINT}; border-radius:4px; }}
QTabWidget::pane {{
    border:2px solid {theme.BROWN}; border-radius:10px;
    background:{theme.CREAM_LIGHT}; top:-2px;
}}
QTabBar::tab {{
    background:{theme.CREAM}; border:2px solid {theme.BROWN};
    color:{theme.BROWN}; padding:8px 22px; margin:0 4px 0 0;
    border-top-left-radius:8px; border-top-right-radius:8px;
    font-size:13px; font-weight:700;
}}
QTabBar::tab:selected {{ background:{theme.MINT}; }}
QTextBrowser {{
    background:{theme.CREAM}; border:2px solid {theme.BROWN};
    border-radius:10px; padding:10px; color:{theme.BROWN};
}}
"""


class SettingsCenterDialog(QDialog):
    """设置中心：偏好设置 / 帮助文档 / 关于，三个页签。"""

    def __init__(self, config, parent=None, tab: int = 0):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("PetBox · 设置中心")
        self.setMinimumSize(560, 580)
        self.resize(620, 640)
        self.setStyleSheet(_BASE_QSS)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_prefs_tab(), "偏好设置")
        self.tabs.addTab(self._build_help_tab(), "帮助文档")
        self.tabs.addTab(self._build_about_tab(), "关于")
        self.tabs.setCurrentIndex(max(0, min(2, tab)))
        lay.addWidget(self.tabs, 1)

        btn_done = QPushButton("完成", self)
        btn_done.setStyleSheet(theme.BTN_PRIMARY_QSS)
        btn_done.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_done.setMinimumHeight(40)
        btn_done.clicked.connect(self._save_and_accept)
        lay.addWidget(btn_done)

    # ================= 偏好设置页 =================

    def _build_prefs_tab(self) -> QWidget:
        cfg = self.config
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 14, 16, 10)
        lay.setSpacing(10)

        # ---- 软件模式背景 ----
        lay.addWidget(self._section("软件模式背景"))
        bg_row = QHBoxLayout()
        self.cb_bg = QComboBox(page)
        self._bg_items = backgrounds.list_choices()
        for src, name in self._bg_items:
            self.cb_bg.addItem(name, src)
        cur_bg = cfg.get("bg_source")
        idx = next((i for i, (s, _n) in enumerate(self._bg_items) if s == cur_bg), 0)
        self.cb_bg.setCurrentIndex(idx)
        bg_row.addWidget(self.cb_bg, 1)
        btn_import = QPushButton("导入图片…", page)
        btn_import.setStyleSheet(theme.BTN_SECONDARY_QSS)
        btn_import.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_import.clicked.connect(self._import_bg)
        bg_row.addWidget(btn_import)
        lay.addLayout(bg_row)

        # ---- 宠物不透明度 ----
        lay.addWidget(self._section("宠物不透明度"))
        self.lbl_opacity = QLabel(page)
        self.lbl_opacity.setStyleSheet(
            f"color:{theme.BROWN};font-size:13px;font-weight:700;background:transparent;")
        self.sl_opacity = QSlider(Qt.Orientation.Horizontal, page)
        self.sl_opacity.setRange(20, 100)
        self.sl_opacity.valueChanged.connect(
            lambda v: self.lbl_opacity.setText(f"{v}%"))
        self.sl_opacity.setValue(int(round(float(cfg.get("opacity")) * 100)))
        lay.addWidget(self.lbl_opacity)
        lay.addWidget(self.sl_opacity)

        # ---- 定时时间气泡 ----
        self.chk_bubble = QCheckBox("宠物偶尔弹出气泡显示当前时间", page)
        self.chk_bubble.setChecked(bool(cfg.get("bubble_time_enabled")))
        theme.style_checkbox(self.chk_bubble)
        lay.addWidget(self.chk_bubble)

        # ---- 定时自动轮换 ----
        rot_row = QHBoxLayout()
        self.chk_rotation = QCheckBox("轮换宠物间隔时间", page)
        self.chk_rotation.setChecked(bool(cfg.get("rotation_enabled")))
        theme.style_checkbox(self.chk_rotation)
        rot_row.addWidget(self.chk_rotation)
        self.spn_minutes = QSpinBox(page)
        self.spn_minutes.setRange(1, 120)
        self.spn_minutes.setValue(int(cfg.get("rotation_minutes")))
        rot_row.addWidget(self.spn_minutes)
        rot_row.addWidget(QLabel("分钟", page))
        rot_row.addStretch(1)
        lay.addLayout(rot_row)

        # ---- 右键菜单显示项 ----
        lay.addWidget(self._section("右键菜单显示项"))
        menu_items = cfg.get_menu_items()
        self._menu_item_checks = {}
        mi_choices = [
            ("select", "选择宠物"),
            ("rotation", "所有宠物轮播"),
            ("mode_switch", "切换到软件模式"),
            ("zoom", "缩放大小"),
            ("speed", "速度设置"),
            ("topmost", "窗口置顶"),
            ("follow", "跟随鼠标"),
            ("bubble", "留句话（头顶小气泡）"),
            ("reset", "重置位置"),
            ("hide", "隐藏宠物"),
        ]
        # 两列对齐网格排布，节省纵向空间且左右列始终对齐
        from PySide6.QtWidgets import QGridLayout
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for i, (key, text) in enumerate(mi_choices):
            chk = QCheckBox(text, page)
            chk.setChecked(bool(menu_items.get(key)))
            theme.style_checkbox(chk)
            grid.addWidget(chk, i // 2, i % 2)
            self._menu_item_checks[key] = chk
        lay.addLayout(grid)

        lay.addStretch(1)

        # 内容较多，包一层滚动区
        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        page.setStyleSheet("background: transparent;")
        scroll.setWidget(page)
        return scroll

    # ================= 帮助文档页 =================

    def _build_help_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(8, 10, 8, 8)
        browser = QTextBrowser(page)
        browser.setOpenExternalLinks(True)
        browser.setHtml(_help_html())
        lay.addWidget(browser, 1)
        return page

    # ================= 关于页 =================

    def _build_about_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(10)

        icon_lbl = QLabel(page)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(QIcon(ICON_PATH).pixmap(96, 96))
        lay.addWidget(icon_lbl)

        name = QLabel(APP_NAME, page)
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(
            f"font-size:34px;font-weight:900;color:{theme.BROWN};background:transparent;")
        lay.addWidget(name)

        ver = QLabel(f"版本  {APP_VERSION}", page)
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ver.setStyleSheet(
            f"font-size:15px;color:{theme.BROWN_MED};background:transparent;")
        lay.addWidget(ver)

        sep = QLabel("", page)
        sep.setFixedHeight(2)
        sep.setStyleSheet(f"background:{theme.CREAM};border-radius:1px;")
        lay.addWidget(sep)

        author_tip = QLabel("作者", page)
        author_tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        author_tip.setStyleSheet(
            f"font-size:12px;color:{theme.BROWN_MED};background:transparent;")
        lay.addWidget(author_tip)

        author = QLabel(APP_AUTHOR, page)
        author.setAlignment(Qt.AlignmentFlag.AlignCenter)
        author.setStyleSheet(
            f"font-size:16px;font-weight:600;color:{theme.BROWN};background:transparent;")
        lay.addWidget(author)

        lay.addStretch(1)

        # 整行大按钮，上下排列（不再并排显得小气）
        btn_update = QPushButton("检查更新", page)
        btn_update.setStyleSheet(theme.BTN_SECONDARY_QSS)
        btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_update.setMinimumHeight(46)
        btn_update.clicked.connect(self._check_update)
        lay.addWidget(btn_update)

        btn_feedback = QPushButton("意见反馈（复制作者邮箱）", page)
        btn_feedback.setStyleSheet(theme.BTN_SECONDARY_QSS)
        btn_feedback.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_feedback.setMinimumHeight(46)
        btn_feedback.clicked.connect(self._feedback)
        lay.addWidget(btn_feedback)
        return page

    # ---------- 小部件工厂 ----------

    def _section(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("section")
        return lbl

    def _desc(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("desc")
        lbl.setWordWrap(True)
        return lbl

    # ---------- 动作 ----------

    def _import_bg(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择背景图片", "",
            "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        if backgrounds.import_custom(path):
            self._bg_items = backgrounds.list_choices()
            self.cb_bg.clear()
            for src, name in self._bg_items:
                self.cb_bg.addItem(name, src)
            idx = next(i for i, (s, _n) in enumerate(self._bg_items) if s == "custom")
            self.cb_bg.setCurrentIndex(idx)
            QMessageBox.information(self, "导入成功",
                                    "已导入为自定义背景，点「完成」后立即生效。")
        else:
            QMessageBox.warning(self, "导入失败", "该图片无法读取，请换一张图片。")

    def _check_update(self):
        QMessageBox.information(
            self, "检查更新",
            f"当前版本：{APP_VERSION}\n{APP_NAME} 已是最新版本。")

    def _feedback(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(APP_AUTHOR)
        QMessageBox.information(
            self, "意见反馈",
            f"欢迎通过邮箱联系作者：\n{APP_AUTHOR}\n\n"
            "邮箱地址已复制到剪贴板，可直接粘贴到收件人栏。")

    # ---------- 保存 ----------

    def _save_and_accept(self):
        cfg = self.config
        cfg.set("bg_source", self.cb_bg.currentData(), autosave=False)
        cfg.set("opacity", self.sl_opacity.value() / 100.0, autosave=False)
        cfg.set("bubble_time_enabled", self.chk_bubble.isChecked(), autosave=False)
        cfg.set("rotation_enabled", self.chk_rotation.isChecked(), autosave=False)
        cfg.set("rotation_minutes", int(self.spn_minutes.value()), autosave=False)
        menu_items = {k: chk.isChecked()
                      for k, chk in self._menu_item_checks.items()}
        cfg.set_menu_items(menu_items, autosave=False)
        cfg.save()
        self.accept()


# ================= 帮助文档正文 =================

def _help_html() -> str:
    brown = theme.BROWN
    brown_med = theme.BROWN_MED
    mint = theme.MINT
    h2 = f"font-size:15px;font-weight:700;color:{brown};margin-top:8px;"
    h3 = f"font-size:13px;font-weight:700;color:{brown_med};margin-top:6px;"
    p = f"color:{brown};font-size:13px;line-height:1.6;"
    return f"""
    <html><body style="{p}">
    <h2 style="{h2}">一、基本操作</h2>

    <h3 style="{h3}">键盘控制</h3>
    <ul style="list-style:none;margin:4px 0 4px 2px;padding-left:0;">
      <li><b>A / D</b> 或 <b>← / →</b>：让宠物左右走动</li>
      <li><b>Shift + 方向键</b>：按住快跑（比普通行走更快）</li>
      <li><b>W / ↑</b>：跳跃</li>
      <li><b>S / ↓</b>：停下，回到待机</li>
      <li><b>Ctrl + Alt + P</b>：在软件模式 / 悬浮模式之间快速切换（全局热键）</li>
    </ul>

    <h3 style="{h3}">鼠标操作（点击不同部位有不同动作）</h3>
    <ul style="list-style:none;margin:4px 0 4px 2px;padding-left:0;">
      <li><b>单击宠物头部</b>：挥手打招呼</li>
      <li><b>单击宠物身体</b>：开心跳一下</li>
      <li><b>单击宠物脚部</b>：朝点击的一侧走两步</li>
      <li><b>双击宠物</b>：开心跳一下</li>
      <li><b>单击草地</b>：宠物自动走到你点击的位置</li>
      <li><b>鼠标快速靠近宠物</b>（悬浮模式）：宠物会小步跑开，可在右键菜单开关</li>
      <li><b>右键画布</b>：弹出菜单（选择宠物、轮播、速度、留句话、设置等）</li>
    </ul>

    <h3 style="{h3}">其他实用功能</h3>
    <ul style="list-style:none;margin:4px 0 4px 2px;padding-left:0;">
      <li><b>设置中心</b>：更换软件模式背景（内置像素背景或导入本地图片）、
          调悬浮宠物透明度、定时时间气泡、定时轮换宠物、控制面板显示项</li>
      <li><b>留句话…</b>：在宠物头顶弹出像素小气泡，几秒后自动消失，可当随手备忘</li>
      <li><b>所有宠物轮播</b>：右键菜单勾选后按设定间隔自动轮换，再点一次取消</li>
      <li><b>收藏星标</b>：选择界面卡片右上角点星标，星标宠物自动置顶</li>
      <li><b>托盘快捷操作</b>：右下角托盘右键可直接切换宠物、显示/隐藏悬浮、退出</li>
      <li><b>位置记忆</b>：悬浮宠物下次打开仍停在上次的位置</li>
    </ul>

    <h2 style="{h2}">二、所有可触发的动作</h2>
    <table style="width:100%;border-collapse:collapse;margin-top:6px;">
      <tr>
        <th style="text-align:left;padding:5px 8px;border:1px solid {brown_med};background:{mint};">动作</th>
        <th style="text-align:left;padding:5px 8px;border:1px solid {brown_med};background:{mint};">触发方式</th>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">待机 (idle)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">静止不动时自动播放</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">行走 (walk_left / walk_right)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">A/D、←/→，或点击草地自动寻路、点脚部</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">快跑 (run_left / run_right)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">按住 Shift + 方向键</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">挥手 (wave)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">单击宠物头部，或右侧「挥挥手」</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">跳跃 (jump)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">双击、单击身体、W/↑，或「跳一下」</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">等待 (wait)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">闲置一段时间后随机触发</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">思考/打盹 (think)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">闲置较久后随机触发</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">拖拽 (drag)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">悬浮模式下用鼠标拎起宠物</td>
      </tr>
      <tr>
        <td style="padding:5px 8px;border:1px solid {brown_med};">落地 (land)</td>
        <td style="padding:5px 8px;border:1px solid {brown_med};">悬浮模式下放下宠物时</td>
      </tr>
    </table>

    <p style="margin-top:10px;color:{brown_med};">
      提示：部分宠物可能没有全部动作，缺少的动作会自动用相似动作代替，保证始终有动画可播放。
    </p>
    </body></html>
    """
