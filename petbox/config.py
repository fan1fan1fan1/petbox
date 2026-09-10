# -*- coding: utf-8 -*-
"""PetBox 配置模块。

配置文件独立存放在项目根目录的 config/ 文件夹内，与素材目录 (src/) 完全分离。
所有右键菜单配置项（缩放、速度、置顶、宠物、模式、位置）都会持久保存，
下次启动自动读取。
"""
import json
import os

APP_NAME = "PetBox"
APP_VERSION = "1.0.0"

# 项目根目录（petbox/ 的上一级）
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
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
}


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
