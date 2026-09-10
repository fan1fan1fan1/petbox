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
