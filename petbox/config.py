# -*- coding: utf-8 -*-
"""PetBox 配置模块。

配置文件独立存放在项目根目录的 config/ 文件夹内，与素材目录 (src/) 完全分离。
所有右键菜单配置项（缩放、速度、置顶、宠物、模式、位置）都会持久保存，
下次启动自动读取。
"""
import json
import os
import sys

APP_NAME = "PetBox"
APP_VERSION = "2.0.0"
APP_AUTHOR = "2282090729@qq.com"

# 目录解析：兼容源码运行与 PyInstaller 打包运行。
# - 源码运行：资源(src) 与配置(config) 都在项目根目录
# - 打包运行：只读资源从解压目录(sys._MEIPASS)读取，配置等可写数据放 exe 同目录
if getattr(sys, "frozen", False):
    _APP_DIR = os.path.dirname(sys.executable)          # exe 所在目录（可写）
    _RES_DIR = getattr(sys, "_MEIPASS", _APP_DIR)       # 资源解压目录（只读）
else:
    _APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _RES_DIR = _APP_DIR

# 可写数据根目录（config 等）
ROOT_DIR = _APP_DIR
SRC_DIR = os.path.join(_RES_DIR, "src")
PET_DIR = os.path.join(SRC_DIR, "pet")
BG_PATH = os.path.join(SRC_DIR, "bgc", "bgc.png")
ICON_PATH = os.path.join(SRC_DIR, "app.png")

# 配置独立存放，不与素材混在一起
CONFIG_DIR = os.path.join(ROOT_DIR, "config")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

DEFAULTS = {
    "mode": "floating",        # floating = 桌面悬浮模式 / software = 软件模式
    "pet_id": "",              # 当前宠物 id（文件夹名）
    "scale": 1.0,              # 缩放，悬浮/软件两种模式共用同一个数值
    "speed": 1.0,              # 动画速度倍率，全局保存，切换宠物后保留
    "always_on_top": True,     # 悬浮模式置顶开关
    "follow_mouse": False,     # 悬浮模式跟随鼠标移动
    "floating_pos": None,      # 悬浮宠物窗口位置 [x, y]
    "stage_geo": None,         # 软件模式窗口 [x, y, w, h]
    "selector_geo": None,      # 选择界面窗口 [w, h]
    "first_run_done": False,   # 是否已完成首次引导
    "pet_speeds": {},          # 每只宠物独立速度：{pet_id: {"idle":x,"blink":x,"move":x}}
    "opacity": 1.0,            # 悬浮宠物不透明度（0.2 ~ 1.0）
    "favorites": [],           # 收藏星标的 pet_id 列表
    "bg_source": "default",    # 软件模式背景：default / 预设id / custom
    "bubble_time_enabled": False,  # 定时弹出时间气泡
    "rotation_enabled": False,     # 定时自动轮换宠物
    "rotation_minutes": 10,        # 轮换间隔（分钟）
    # 软件模式右侧面板各分组是否显示（偏好设置里控制）
    "panel_items": {"info": True, "actions": True, "tips": True},
    # 悬浮宠物右键菜单各项是否显示（偏好设置里控制）
    # 核心项（设置、退出）不可隐藏，不在此列
    "menu_items": {
        "select": True,       # 选择宠物
        "rotation": True,     # 所有宠物轮播
        "mode_switch": True,  # 切换模式
        "zoom": True,         # 缩放大小
        "speed": True,        # 速度设置
        "topmost": True,      # 窗口置顶
        "follow": True,       # 跟随鼠标
        "bubble": True,       # 留句话
        "reset": True,        # 重置位置
        "hide": True,         # 隐藏宠物
    },
}

# 每宠物速度倍率的默认值与取值范围
# idle=待机动（站立时的身体动作） blink=眨眼睛/表情（张望/思考/挥手） move=移动（走路/快跑/跳跃）
PET_SPEED_DEFAULT = {"idle": 1.0, "blink": 1.0, "move": 1.0}
PET_SPEED_MIN = 0.3
PET_SPEED_MAX = 3.0
PET_SPEED_OPTIONS = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]   # 右键子菜单里的档位

# 右侧面板可独立显隐的分组
PANEL_ITEMS_KEYS = ("info", "actions", "tips")

# 悬浮宠物右键菜单可独立显隐的功能项
MENU_ITEMS_KEYS = ("select", "rotation", "mode_switch", "zoom", "speed",
                   "topmost", "follow", "bubble", "reset", "hide")


class Config:
    """简单的 JSON 配置读写封装。"""

    def __init__(self):
        self._data = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k, v in data.items():
                    if k in DEFAULTS:
                        self._data[k] = v
        except (OSError, ValueError):
            # 配置缺失或损坏时静默使用默认值
            self._data = dict(DEFAULTS)

    def save(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key):
        return self._data.get(key, DEFAULTS.get(key))

    def set(self, key, value, autosave=True):
        self._data[key] = value
        if autosave:
            self.save()

    # ---------- 每宠物速度配置 ----------

    def get_pet_speeds(self, pet_id: str) -> dict:
        """获取某只宠物的速度倍率，缺失时返回默认值。"""
        speeds = self._data.get("pet_speeds") or {}
        v = speeds.get(pet_id)
        if not isinstance(v, dict):
            return dict(PET_SPEED_DEFAULT)
        result = dict(PET_SPEED_DEFAULT)
        for k in PET_SPEED_DEFAULT:
            try:
                result[k] = max(PET_SPEED_MIN,
                                min(PET_SPEED_MAX, float(v.get(k, PET_SPEED_DEFAULT[k]))))
            except (TypeError, ValueError):
                result[k] = PET_SPEED_DEFAULT[k]
        return result

    def set_pet_speeds(self, pet_id: str, speeds: dict, autosave=True):
        """保存某只宠物的速度倍率。"""
        all_speeds = self._data.get("pet_speeds")
        if not isinstance(all_speeds, dict):
            all_speeds = {}
        clean = dict(PET_SPEED_DEFAULT)
        for k in PET_SPEED_DEFAULT:
            try:
                clean[k] = max(PET_SPEED_MIN,
                               min(PET_SPEED_MAX, float(speeds.get(k, PET_SPEED_DEFAULT[k]))))
            except (TypeError, ValueError):
                clean[k] = PET_SPEED_DEFAULT[k]
        all_speeds[pet_id] = clean
        self._data["pet_speeds"] = all_speeds
        if autosave:
            self.save()

    def set_pet_speed(self, pet_id: str, group: str, value: float, autosave=True):
        """只修改某只宠物某一组（idle/blink/move）的速度倍率。"""
        if group not in PET_SPEED_DEFAULT:
            return
        speeds = self.get_pet_speeds(pet_id)
        speeds[group] = value
        self.set_pet_speeds(pet_id, speeds, autosave=autosave)

    # ---------- 收藏星标 ----------

    def favorites(self) -> list:
        v = self._data.get("favorites")
        return list(v) if isinstance(v, list) else []

    def is_favorite(self, pet_id: str) -> bool:
        return pet_id in self.favorites()

    def toggle_favorite(self, pet_id: str, autosave=True) -> bool:
        favs = self.favorites()
        if pet_id in favs:
            favs.remove(pet_id)
            on = False
        else:
            favs.append(pet_id)
            on = True
        self._data["favorites"] = favs
        if autosave:
            self.save()
        return on

    # ---------- 面板显示项 ----------

    def get_panel_items(self) -> dict:
        """右侧面板各分组显隐状态，缺失项默认显示。"""
        v = self._data.get("panel_items")
        result = {k: True for k in PANEL_ITEMS_KEYS}
        if isinstance(v, dict):
            for k in PANEL_ITEMS_KEYS:
                if k in v:
                    result[k] = bool(v[k])
        return result

    def set_panel_items(self, items: dict, autosave=True):
        """保存面板各分组显隐状态。"""
        current = self.get_panel_items()
        for k in PANEL_ITEMS_KEYS:
            if k in items:
                current[k] = bool(items[k])
        self._data["panel_items"] = current
        if autosave:
            self.save()

    def get_menu_items(self) -> dict:
        """悬浮宠物右键菜单各项显隐状态，缺失项默认显示。"""
        v = self._data.get("menu_items")
        result = {k: True for k in MENU_ITEMS_KEYS}
        if isinstance(v, dict):
            for k in MENU_ITEMS_KEYS:
                if k in v:
                    result[k] = bool(v[k])
        return result

    def set_menu_items(self, items: dict, autosave=True):
        """保存悬浮宠物右键菜单各项显隐状态。"""
        current = self.get_menu_items()
        for k in MENU_ITEMS_KEYS:
            if k in items:
                current[k] = bool(items[k])
        self._data["menu_items"] = current
        if autosave:
            self.save()
