# -*- coding: utf-8 -*-
"""PetBox 界面主题。

配色取自软件图标 app.png 的像素宠物小屋画风：
暖奶油底色 + 棕色描边/文字 + 薄荷绿点缀，圆润可爱。
"""

CREAM = "#f6efdd"        # 奶油底
CREAM_LIGHT = "#fffdf5"  # 卡片/面板底
BROWN = "#7c4a28"        # 主描边/深色文字
BROWN_MED = "#a9713f"    # 次文字/屋顶色
MINT = "#a9d9c4"         # 薄荷绿（房子主体）
MINT_DARK = "#7fbda1"    # 薄荷绿按下/深描边
ROOF = "#c68a57"         # 屋顶棕

# 右键/托盘菜单
MENU_QSS = f"""
QMenu {{
    background:{CREAM_LIGHT};
    border:2px solid {BROWN};
    border-radius:10px;
    padding:6px;
    color:{BROWN};
    font-size:13px;
}}
QMenu::item {{
    padding:7px 24px 7px 16px;
    border-radius:6px;
    margin:2px 4px;
}}
QMenu::item:selected {{
    background:{MINT};
    color:{BROWN};
}}
QMenu::separator {{
    height:2px;
    background:{CREAM};
    margin:5px 10px;
}}
QMenu::indicator {{
    width:16px; height:16px;
}}
"""

# 全局弹窗（QMessageBox / QInputDialog）样式
# 系统深色模式下 Qt 默认文字为白色，会把弹窗文字"藏"进奶油底色里，必须显式上色
DIALOG_QSS = f"""
QMessageBox, QInputDialog {{
    background:{CREAM_LIGHT};
    color:{BROWN};
}}
QMessageBox QLabel, QInputDialog QLabel {{
    color:{BROWN};
    font-size:13px;
    background:transparent;
}}
QMessageBox QPushButton, QInputDialog QPushButton {{
    background:{CREAM};
    color:{BROWN};
    border:2px solid {BROWN};
    border-radius:8px;
    padding:6px 18px;
    font-size:13px;
    font-weight:600;
    min-width:72px;
}}
QMessageBox QPushButton:hover, QInputDialog QPushButton:hover {{
    background:{MINT};
}}
QInputDialog QLineEdit {{
    background:{CREAM};
    color:{BROWN};
    border:2px solid {BROWN};
    border-radius:8px;
    padding:5px 8px;
    font-size:13px;
    selection-background-color:{MINT};
}}
"""

# 软件模式工具栏
TOOLBAR_QSS = f"""
QToolBar {{
    background:{CREAM};
    border:none;
    border-bottom:3px solid {BROWN};
    padding:6px 10px;
    spacing:8px;
}}
QToolButton {{
    background:{CREAM_LIGHT};
    border:2px solid {BROWN};
    border-radius:8px;
    padding:6px 16px;
    color:{BROWN};
    font-size:13px;
    font-weight:600;
}}
QToolButton:hover {{
    background:{MINT};
}}
QToolButton:pressed {{
    background:{MINT_DARK};
    color:{CREAM_LIGHT};
}}
QToolButton::menu-indicator {{
    image:none;
    width:0px;
}}
"""

# 主按钮（棕色实心）
BTN_PRIMARY_QSS = f"""
QPushButton {{
    background:{BROWN};
    color:{CREAM_LIGHT};
    border:2px solid {BROWN};
    border-radius:10px;
    font-size:15px;
    font-weight:700;
}}
QPushButton:hover {{ background:{BROWN_MED}; border-color:{BROWN_MED}; }}
QPushButton:pressed {{ background:{MINT_DARK}; border-color:{BROWN}; color:{BROWN}; }}
"""

# 次按钮（奶油描边）
BTN_SECONDARY_QSS = f"""
QPushButton {{
    background:{CREAM_LIGHT};
    color:{BROWN};
    border:2px solid {BROWN};
    border-radius:10px;
    font-size:15px;
    font-weight:700;
}}
QPushButton:hover {{ background:{MINT}; }}
QPushButton:pressed {{ background:{MINT_DARK}; }}
"""

# 选择界面卡片
CARD_QSS = f"""
QFrame#petCard {{
    background:{CREAM_LIGHT};
    border:3px solid {CREAM};
    border-radius:14px;
}}
QFrame#petCard[selected="true"] {{
    background:#e7f5ee;
    border:3px solid {BROWN};
}}
QFrame#petCard:hover {{
    border:3px solid {MINT_DARK};
}}
"""

SELECTOR_QSS = f"""
QWidget#selectorRoot {{ background:{CREAM}; }}
QLabel#title {{ color:{BROWN}; font-size:24px; font-weight:800; }}
QLabel#tip {{ color:{BROWN_MED}; font-size:12px; }}
QLabel#cardName {{ color:{BROWN}; font-size:14px; font-weight:700; background:transparent; }}
QScrollArea {{ border:none; background:transparent; }}
QScrollArea > QWidget > QWidget {{ background:transparent; }}
QScrollBar:vertical {{
    background:{CREAM}; width:12px; margin:2px; border-radius:6px;
}}
QScrollBar::handle:vertical {{
    background:{BROWN_MED}; border-radius:6px; min-height:30px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
"""


def checkbox_qss() -> str:
    """复选框指示框样式：黑色粗描边方框 + 粗黑对勾（图标由 ui_assets 生成）。

    注意：这里只写 ::indicator 子控件规则，不写 QCheckBox{} 基础规则。
    经验证，当样式从父窗口级联下来时，QCheckBox{} 基础规则会触发 Qt 的
    一个解析怪癖，导致 indicator 的 image 不生效（退化成细框）。
    文字颜色/字号由继承的字体与调色板处理。
    """
    from .ui_assets import BOX_PATH, CHECK_PATH
    # 必须使用不带 scheme 的原始绝对路径（正斜杠）。
    # 经验证，file:/// URI 写法在本机 QSS 中完全加载不到图片。
    box_p = BOX_PATH.replace("\\", "/")
    check_p = CHECK_PATH.replace("\\", "/")
    return f"""
QCheckBox {{
    color:{BROWN};
}}
QCheckBox::indicator {{
    width:16px; height:16px;
    image:url({box_p});
}}
QCheckBox::indicator:checked {{
    image:url({check_p});
}}
"""


def style_checkbox(chk):
    """把复选框指示框样式直接设在复选框自身。

    必须直接设在自身：经验证，当 ::indicator 的 image 规则只通过父窗口
    级联生效时，:checked 的换图规则不生效（border 等其它属性正常），
    直接设在控件自身则一切正常。
    """
    chk.setStyleSheet(checkbox_qss())
