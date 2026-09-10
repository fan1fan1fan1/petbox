# -*- coding: utf-8 -*-
"""PetBox - 桌面宠物软件。

用法：
    python main.py

- 桌面悬浮模式：透明无边框置顶窗口，支持拖拽拎起、抛掷惯性滑行、落地动画、
  点击互动、右键菜单（切换宠物 / 缩放 / 动画速度 / 置顶 / 重置位置 / 隐藏 / 退出）
- 软件模式：多层背景场景 + 草地平面交互，WASD 移动、点击自动行走
- 全局快捷键 Ctrl+Alt+P 在两种模式间快速切换
- 配置独立保存在 config/config.json
"""
import os
import sys

# 保证双击运行时也能找到项目内模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    from petbox.app import PetBoxApp

    app = PetBoxApp(sys.argv)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
