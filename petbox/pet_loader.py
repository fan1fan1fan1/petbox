# -*- coding: utf-8 -*-
"""PetBox 素材解析模块。

负责：
- 扫描 src/pet 下所有宠物文件夹（每个文件夹固定含 pet.json + spritesheet.webp）
- 读取 pet.json 配置；读取 webp 精灵大图
- 按 Petdex 固定网格自动裁切每一帧（192x208，8 列，行数按图片高度推断）
- 每行动画帧数自动检测（扫描空格子），pet.json 里显式给出 frameCount 时优先使用
- 将 Petdex 标准行映射为语义动画状态（idle/walk/drag/poke/land 等），含缺行回退
"""
import gc
import json
import os

from PySide6.QtCore import QObject
from PySide6.QtGui import QImage, QPixmap

from .config import PET_DIR

# ---- Petdex 标准网格（v1: 8x9，v2: 8x11），每帧 192x208 ----
CELL_W = 192
CELL_H = 208
COLS = 8

# Petdex 标准行语义
ROW_IDLE = 0
ROW_RUN_RIGHT = 1
ROW_RUN_LEFT = 2
ROW_WAVING = 3
ROW_JUMPING = 4
ROW_FAILED = 5
ROW_WAITING = 6
ROW_RUNNING = 7
ROW_REVIEW = 8
# v2 8x11 图集额外两行，由客户端自定义：本程序约定 row9 = 拖拽、row10 = 落地/点击
ROW_DRAG = 9
ROW_LAND = 10

# 各状态基准帧率（fps），实际播放再乘全局速度倍率
STATE_FPS = {
    "idle": 6.0,
    "walk": 10.0,
    "wave": 8.0,
    "jump": 9.0,
    "drag": 9.0,
    "land": 10.0,
    "poke": 8.0,
    "fail": 8.0,
    "wait": 6.0,
    "think": 5.0,
    "run": 14.0,
}


class PetLoadError(Exception):
    """素材加载失败（webp 损坏 / json 缺失等），用于弹出友好提示而非崩溃。"""


def _row_action_frames(data: dict) -> dict:
    """从 pet.json 的 animationRows 里提取 row -> frameCount（若提供）。"""
    result = {}
    for item in data.get("animationRows") or []:
        try:
            row = int(item.get("row"))
            cnt = int(item.get("frameCount", 0))
        except (TypeError, ValueError):
            continue
        if cnt > 0:
            result[row] = cnt
    return result


class PetAssets(QObject):
    """一只宠物的全部素材：精灵表 + 裁切帧缓存 + 动画映射。

    切换宠物时调用 cleanup() 释放所有帧缓存与精灵表引用，避免内存持续上涨。
    """

    def __init__(self, folder: str):
        super().__init__()
        self.folder = folder
        self.pet_id = os.path.basename(folder.rstrip("/\\"))
        self.display_name = self.pet_id
        self.description = ""

        json_path = os.path.join(folder, "pet.json")
        sheet_path = None
        for ext in (".webp", ".png"):
            p = os.path.join(folder, "spritesheet" + ext)
            if os.path.exists(p):
                sheet_path = p
                break

        if not os.path.exists(json_path):
            raise PetLoadError(f"缺少配置文件 pet.json：{self.pet_id}")
        if sheet_path is None:
            raise PetLoadError(f"缺少精灵图 spritesheet.webp：{self.pet_id}")

        try:
            with open(json_path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except ValueError as e:
            raise PetLoadError(f"pet.json 解析失败（{self.pet_id}）：{e}")

        self.display_name = str(data.get("displayName") or self.pet_id)
        self.description = str(data.get("description") or "")

        # ---- 读取精灵大图 ----
        sheet = QImage(sheet_path)
        if sheet.isNull():
            raise PetLoadError(f"精灵图加载失败（可能文件损坏）：{sheet_path}")
        self._sheet = sheet.convertToFormat(QImage.Format_ARGB32_Premultiplied)

        sw, sh = self._sheet.width(), self._sheet.height()

        # ---- 网格：json 显式给出则使用，否则按 Petdex 固定网格自动推断 ----
        self.cell_w = int(data.get("cellWidth") or CELL_W)
        self.cols = int(data.get("columns") or max(1, round(sw / self.cell_w)))
        if self.cell_w <= 0 or self.cols <= 0 or self.cell_w * self.cols != sw:
            self.cell_w = CELL_W
            self.cols = max(1, round(sw / CELL_W))

        rows_guess = max(1, round(sh / CELL_H))
        self.cell_h = int(data.get("cellHeight") or (sh / rows_guess))
        self.rows = int(data.get("rows") or rows_guess)
        if self.cell_h <= 0 or self.rows <= 0 or abs(self.cell_h * self.rows - sh) > self.cell_h / 2:
            self.cell_h = sh / self.rows if self.rows else CELL_H

        # ---- 每行帧数：json 显式声明优先，否则扫描空格子自动检测 ----
        declared = _row_action_frames(data)
        self.row_frame_counts = {}
        for r in range(self.rows):
            if r in declared:
                self.row_frame_counts[r] = min(declared[r], self.cols)
            else:
                self.row_frame_counts[r] = self._detect_frames(r)

        # ---- 语义动画映射（含缺行回退）----
        self._anim_map = self._build_anim_map()

        self._frame_cache = {}
        self._mirror_cache = {}

    # ---------- 帧检测与裁切 ----------

    def _detect_frames(self, row: int) -> int:
        """扫描一行里的非空格子数（全透明视为空帧）。"""
        count = 0
        for c in range(self.cols):
            x, y = c * self.cell_w, row * self.cell_h
            cell = self._sheet.copy(int(x), int(y), int(self.cell_w), int(self.cell_h))
            if not self._cell_empty(cell):
                count += 1
            else:
                # 帧必须是连续的：遇到第一个空格子就停（中间空帧罕见，容忍尾部）
                if count and count < self.cols:
                    break
        return count

    @staticmethod
    def _cell_empty(cell: QImage) -> bool:
        """判断格子是否为空：全部像素 alpha 为 0。"""
        try:
            ptr = cell.constBits()
            ptr.setsize(cell.height() * cell.bytesPerLine())
            buf = bytes(ptr)
        except Exception:
            return cell.allGray() and cell.pixelColor(0, 0).alpha() == 0
        step = cell.bytesPerLine()
        # 每行末尾可能有 padding，逐行检查 alpha 字节（ARGB32: 每 4 字节一个像素，B/G/R/A）
        a_index = 3
        for y in range(cell.height()):
            line = buf[y * step: (y + 1) * step]
            for x in range(cell.width()):
                if line[x * 4 + a_index] != 0:
                    return False
        return True

    def frame(self, row: int, col: int, mirror: bool = False) -> QPixmap | None:
        """获取某行某列的帧 QPixmap（mirror=True 返回水平镜像帧）。"""
        if row < 0 or row >= self.rows or col < 0 or col >= self.row_frame_counts.get(row, 0):
            return None
        cache = self._mirror_cache if mirror else self._frame_cache
        key = (row, col)
        if key in cache:
            return cache[key]
        x, y = col * self.cell_w, row * self.cell_h
        img = self._sheet.copy(int(x), int(y), int(self.cell_w), int(self.cell_h))
        if mirror:
            img = img.mirrored(True, False)
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(1.0)
        cache[key] = pm
        return pm

    # ---------- 动画映射 ----------

    def _row_alive(self, row: int) -> bool:
        return row in self.row_frame_counts and self.row_frame_counts[row] > 0

    def _build_anim_map(self) -> dict:
        """语义状态 -> (行号, 是否镜像)。

        完整对应 Petdex 九行规范：
        idle / running-right / running-left / waving / jumping /
        failed / waiting / running / review，v2 额外两行用作 drag / land。
        行缺失时逐级回退，保证永远能播放。
        """

        def pick(*rows):
            for r in rows:
                if r is not None and self._row_alive(r):
                    return r, False
            return None, False

        idle_row, _ = pick(ROW_IDLE, ROW_WAITING, ROW_RUNNING)
        walk_right_row, _ = pick(ROW_RUN_RIGHT, ROW_RUNNING, ROW_IDLE)
        walk_left_row, _ = pick(ROW_RUN_LEFT)
        wave_row, _ = pick(ROW_WAVING, ROW_JUMPING)
        jump_row, _ = pick(ROW_JUMPING, ROW_WAVING)
        fail_row, _ = pick(ROW_FAILED, ROW_WAITING)
        wait_row, _ = pick(ROW_WAITING, ROW_IDLE)
        think_row, _ = pick(ROW_REVIEW, ROW_WAITING, ROW_IDLE)
        run_row, _ = pick(ROW_RUNNING, ROW_RUN_RIGHT)
        drag_row, _ = pick(ROW_DRAG, ROW_JUMPING, ROW_WAVING)
        land_row, _ = pick(ROW_LAND, ROW_JUMPING)

        return {
            "idle": (idle_row, False),
            "walk_right": (walk_right_row, False),
            # 左行若缺独立行，用右行镜像
            "walk_left": (walk_left_row if walk_left_row is not None else walk_right_row,
                          walk_left_row is None),
            "wave": (wave_row, False),                 # 挥手/打招呼（单击宠物）
            "jump": (jump_row, False),                 # 跳跃（双击 / W 键）
            "fail": (fail_row, False),                 # 摔晕/沮丧（重摔落地）
            "wait": (wait_row, False),                 # 等待（闲置一会儿）
            "think": (think_row, False),               # 思考/打盹（闲置很久）
            "run_right": (run_row, False),             # 快跑（Shift+方向）
            "run_left": (run_row, True),
            "drag": (drag_row, False),                 # 被拎起
            "land": (land_row, False),                 # 落地
            "poke": (wave_row, False),                 # 点击互动 = 挥手
        }

    def has_state(self, state: str) -> bool:
        row, _ = self._anim_map.get(state, (None, False))
        return row is not None

    def state_frames(self, state: str) -> int:
        row, _ = self._anim_map.get(state, (None, False))
        return self.row_frame_counts.get(row, 0) if row is not None else 0

    def state_fps(self, state: str) -> float:
        return STATE_FPS.get(state, 8.0)

    def anim_info(self, state: str):
        """返回 (row, mirror, frames)。"""
        row, mirror = self._anim_map.get(state, (None, False))
        return row, mirror, (self.row_frame_counts.get(row, 0) if row is not None else 0)

    def frame_of_state(self, state: str, index: int) -> QPixmap | None:
        row, mirror, n = self.anim_info(state)
        if row is None or n == 0:
            return None
        return self.frame(row, index % n, mirror)

    def cleanup(self):
        """释放全部图片资源（切换宠物时调用）。"""
        self._frame_cache.clear()
        self._mirror_cache.clear()
        self._sheet = QImage()
        gc.collect()


# ---------- 宠物发现 ----------

def list_pets() -> tuple[list[PetAssets], list[tuple[str, str]]]:
    """扫描 src/pet，返回 (可用宠物列表, 坏掉宠物[(名字, 原因)])。

    单只宠物损坏只影响它自己，程序弹出提示继续运行，不会崩溃。
    """
    pets, broken = [], []
    if not os.path.isdir(PET_DIR):
        return pets, [("src/pet", "宠物素材目录不存在")]
    for name in sorted(os.listdir(PET_DIR)):
        folder = os.path.join(PET_DIR, name)
        if not os.path.isdir(folder):
            continue
        try:
            pets.append(PetAssets(folder))
        except PetLoadError as e:
            broken.append((name, str(e)))
    return pets, broken
