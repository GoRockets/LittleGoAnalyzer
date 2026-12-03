# -*- coding: utf-8 -*-
"""
go_core.py — 围棋数子助手核心逻辑（跨平台，无 tkinter / 无 cv2 依赖）

包含：
  * Stone / GoBoard      规则引擎（落子/提子/气/数子）
  * SGFParser            SGF 解析（兼容 9/13/19 路，只取主线）
  * MoveAdvisor          启发式 AI 推荐
  * ImageRecognizer      纯 Pillow 图像识别（适合 Android 打包）

本模块只依赖 Python 标准库 + Pillow，可在桌面与 Android(p4a) 上运行。
"""

from __future__ import annotations

import re
from enum import IntEnum
from typing import List, Tuple, Optional, Dict, Set, Any

try:
    from PIL import Image
    _HAS_PIL = True
except ImportError:
    Image = None
    _HAS_PIL = False


# ---------------------------------------------------------------------------
# 基础
# ---------------------------------------------------------------------------
class Stone(IntEnum):
    EMPTY = 0
    BLACK = 1
    WHITE = 2


def opposite(c: int) -> int:
    return Stone.WHITE if c == Stone.BLACK else Stone.BLACK


def color_name(c: int) -> str:
    return {Stone.BLACK: '黑', Stone.WHITE: '白', Stone.EMPTY: '空'}.get(c, '?')


KOMI = 3.75  # 中国规则黑贴目（子）


# ---------------------------------------------------------------------------
# 棋盘
# ---------------------------------------------------------------------------
class GoBoard:
    def __init__(self, size: int = 19):
        self.size = size
        self.grid: List[List[int]] = [[Stone.EMPTY] * size for _ in range(size)]
        self.dead: Set[Tuple[int, int]] = set()
        self.last_move: Optional[Tuple[int, int]] = None
        self.move_number = 0

    def reset(self, size: Optional[int] = None):
        if size is not None:
            self.size = size
        self.grid = [[Stone.EMPTY] * self.size for _ in range(self.size)]
        self.dead = set()
        self.last_move = None
        self.move_number = 0

    def clone(self) -> 'GoBoard':
        b = GoBoard(self.size)
        b.grid = [row[:] for row in self.grid]
        b.dead = set(self.dead)
        b.last_move = self.last_move
        b.move_number = self.move_number
        return b

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.size and 0 <= y < self.size

    def get(self, x: int, y: int) -> int:
        return self.grid[y][x] if self.in_bounds(x, y) else -1

    def set_stone(self, x: int, y: int, color: int):
        if self.in_bounds(x, y):
            self.grid[y][x] = color
            if color == Stone.EMPTY:
                self.dead.discard((x, y))

    def neighbors(self, x: int, y: int):
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = x + dx, y + dy
            if self.in_bounds(nx, ny):
                yield nx, ny

    def get_group(self, x: int, y: int, grid: Optional[List[List[int]]] = None):
        grid = grid if grid is not None else self.grid
        if not self.in_bounds(x, y):
            return None
        color = grid[y][x]
        if color == Stone.EMPTY:
            return None
        stones, liberties = set(), set()
        seen = {(x, y)}
        stack = [(x, y)]
        while stack:
            cx, cy = stack.pop()
            stones.add((cx, cy))
            for nx, ny in self.neighbors(cx, cy):
                if grid[ny][nx] == color:
                    if (nx, ny) not in seen:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
                elif grid[ny][nx] == Stone.EMPTY:
                    liberties.add((nx, ny))
        return {'color': color, 'stones': stones, 'liberties': liberties}

    def liberties_of(self, x: int, y: int) -> int:
        g = self.get_group(x, y)
        return len(g['liberties']) if g else 0

    def is_legal(self, x: int, y: int, color: int) -> bool:
        if not self.in_bounds(x, y) or self.grid[y][x] != Stone.EMPTY:
            return False
        opp = opposite(color)
        grid = [row[:] for row in self.grid]
        grid[y][x] = color
        captured = 0
        for nx, ny in self.neighbors(x, y):
            if grid[ny][nx] == opp:
                g = self.get_group(nx, ny, grid)
                if g is not None and not g['liberties']:
                    captured += len(g['stones'])
                    for sx, sy in g['stones']:
                        grid[sy][sx] = Stone.EMPTY
        own = self.get_group(x, y, grid)
        return bool(own and own['liberties']) or captured > 0

    def play(self, x: int, y: int, color: int) -> bool:
        if not self.is_legal(x, y, color):
            return False
        opp = opposite(color)
        self.grid[y][x] = color
        for nx, ny in self.neighbors(x, y):
            if self.grid[ny][nx] == opp:
                g = self.get_group(nx, ny)
                if g is not None and not g['liberties']:
                    for sx, sy in g['stones']:
                        self.grid[sy][sx] = Stone.EMPTY
                        self.dead.discard((sx, sy))
        self.last_move = (x, y)
        self.move_number += 1
        return True

    def legal_moves(self, color: int) -> List[Tuple[int, int]]:
        return [(x, y) for y in range(self.size) for x in range(self.size)
                if self.is_legal(x, y, color)]

    def toggle_dead(self, x: int, y: int):
        if self.get(x, y) in (Stone.BLACK, Stone.WHITE):
            if (x, y) in self.dead:
                self.dead.discard((x, y))
            else:
                self.dead.add((x, y))

    def count(self, komi: float = KOMI) -> Dict[str, Any]:
        """中国规则数子：死子计为对方的子。"""
        eff = [row[:] for row in self.grid]
        for (x, y) in self.dead:
            c = eff[y][x]
            if c in (Stone.BLACK, Stone.WHITE):
                eff[y][x] = opposite(c)

        black_stones = sum(1 for row in eff for c in row if c == Stone.BLACK)
        white_stones = sum(1 for row in eff for c in row if c == Stone.WHITE)

        visited, black_territory, white_territory, neutral = set(), 0, 0, 0
        for y in range(self.size):
            for x in range(self.size):
                if eff[y][x] != Stone.EMPTY or (x, y) in visited:
                    continue
                stack = [(x, y)]
                visited.add((x, y))
                region, borders = [], set()
                while stack:
                    cx, cy = stack.pop()
                    region.append((cx, cy))
                    for nx, ny in self.neighbors(cx, cy):
                        nc = eff[ny][nx]
                        if nc == Stone.EMPTY:
                            if (nx, ny) not in visited:
                                visited.add((nx, ny))
                                stack.append((nx, ny))
                        else:
                            borders.add(nc)
                if borders == {Stone.BLACK}:
                    black_territory += len(region)
                elif borders == {Stone.WHITE}:
                    white_territory += len(region)
                else:
                    neutral += len(region)

        black_score = black_stones + black_territory
        white_score = white_stones + white_territory + komi
        diff = black_score - white_score
        result = f'黑胜 {diff:.2f} 子' if diff > 0 else (
                 f'白胜 {-diff:.2f} 子' if diff < 0 else '平局')

        return {
            'black_stones': black_stones, 'white_stones': white_stones,
            'black_territory': black_territory, 'white_territory': white_territory,
            'neutral': neutral, 'black_score': black_score, 'white_score': white_score,
            'komi': komi, 'diff': diff, 'result': result, 'dead_count': len(self.dead),
        }

    def coord_to_label(self, x: int, y: int) -> str:
        letters = 'ABCDEFGHJKLMNOPQRST'
        letter = letters[x] if 0 <= x < len(letters) else str(x)
        return f'{letter}{self.size - y}'


# ---------------------------------------------------------------------------
# SGF
# ---------------------------------------------------------------------------
class SGFParser:
    @staticmethod
    def _tokenize(content: str) -> List[Tuple[str, List[str]]]:
        n = len(content)

        def parse_prop(i):
            while i < n and content[i].isspace():
                i += 1
            if i >= n or not content[i].isalpha():
                return None
            j = i
            while j < n and content[j].isalpha():
                j += 1
            prop = content[i:j]
            values, k = [], j
            while k < n and content[k] == '[':
                m, buf = k + 1, []
                while m < n:
                    ch = content[m]
                    if ch == '\\' and m + 1 < n:
                        buf.append(content[m + 1]); m += 2; continue
                    if ch == ']':
                        break
                    buf.append(ch); m += 1
                values.append(''.join(buf)); k = m + 1
            return prop, values, k

        def skip_tree(i):
            depth = 0
            while i < n:
                ch = content[i]
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                    if depth == 0:
                        return i + 1
                i += 1
            return i

        root = content.find('(')
        if root < 0:
            return []
        tokens, i = [], root + 1
        while i < n:
            while True:
                r = parse_prop(i)
                if r is None:
                    break
                prop, values, i = r
                if values:
                    tokens.append((prop, values))
            while i < n and content[i].isspace():
                i += 1
            if i >= n:
                break
            ch = content[i]
            if ch == '(':
                i = skip_tree(i)
            elif ch == ')':
                break
            elif ch == ';':
                i += 1
            else:
                i += 1
        return tokens

    @staticmethod
    def _coord(s: str, size: int) -> Optional[Tuple[int, int]]:
        if not s or s == 'tt' or len(s) < 2:
            return None
        x = ord(s[0]) - ord('a')
        y = ord(s[1]) - ord('a')
        return (x, y) if 0 <= x < size and 0 <= y < size else None

    @staticmethod
    def _infer_size(tokens) -> int:
        max_coord = -1
        props = ('AB', 'AW', 'AE', 'B', 'W', 'TB', 'TW', 'MA', 'TR', 'CR')
        for prop, values in tokens:
            if prop in props:
                for v in values:
                    if len(v) >= 2 and v != 'tt' and v[0].islower() and v[1].islower():
                        max_coord = max(max_coord, ord(v[0]) - ord('a'), ord(v[1]) - ord('a'))
        if max_coord < 0:
            return 19
        n = max(9, max_coord + 1)
        if n <= 11:
            return 9
        if n <= 15:
            return 13
        return 19

    @classmethod
    def parse(cls, content: str) -> GoBoard:
        tokens = cls._tokenize(content)
        size = None
        for prop, values in tokens:
            if prop == 'SZ':
                m = re.search(r'(\d+)', values[0])
                if m:
                    size = int(m.group(1))
                    if size > 52:
                        size = 19
                break
        if size is None:
            size = cls._infer_size(tokens)
        board = GoBoard(size)

        for prop, values in tokens:
            if prop in ('AB', 'AW', 'AE'):
                color = Stone.BLACK if prop == 'AB' else (Stone.WHITE if prop == 'AW' else Stone.EMPTY)
                for v in values:
                    c = cls._coord(v, size)
                    if c:
                        board.set_stone(c[0], c[1], color)

        for prop, values in tokens:
            if prop in ('B', 'W'):
                color = Stone.BLACK if prop == 'B' else Stone.WHITE
                for v in values:
                    c = cls._coord(v, size)
                    if c:
                        board.play(c[0], c[1], color)
        return board

    @classmethod
    def parse_file(cls, path: str) -> GoBoard:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            return cls.parse(f.read())


# ---------------------------------------------------------------------------
# AI 推荐
# ---------------------------------------------------------------------------
class MoveAdvisor:
    def __init__(self, board: GoBoard):
        self.b = board

    def suggest(self, color: int, top_n: int = 5) -> List[Dict[str, Any]]:
        b = self.b
        own = [(x, y) for y in range(b.size) for x in range(b.size) if b.get(x, y) == color]
        opponents = [(x, y) for y in range(b.size) for x in range(b.size)
                     if b.get(x, y) == opposite(color)]
        candidates = b.legal_moves(color)
        if not candidates:
            return []
        scored = []
        for x, y in candidates:
            score, reasons = 0.0, []
            captured = self._captures_if_played(x, y, color)
            if captured:
                score += captured * 6.0
                reasons.append(f'吃{captured}子')
            atari = self._creates_atari(x, y, color)
            if atari:
                score += atari * 3.0
                reasons.append('打吃')
            if self._saves_own(x, y, color):
                score += 5.0
                reasons.append('逃棋')
            conn = self._connection_value(x, y, color)
            if conn > 0:
                score += conn * 1.2
                reasons.append('连接')
            score += self._territory_value(x, y, color, own, opponents)
            adj = sum(1 for nx, ny in b.neighbors(x, y)
                      if b.get(nx, ny) == opposite(color))
            score += adj * 0.6
            c = (b.size - 1) / 2
            score += (1 - (abs(x - c) + abs(y - c)) / b.size) * 0.8
            edge = min(x, y, b.size - 1 - x, b.size - 1 - y)
            if edge == 0:
                score -= 1.5
            elif edge in (2, 3):
                score += 0.8
            score += (hash((x, y, b.move_number)) % 100) / 1000.0
            scored.append({'x': x, 'y': y, 'score': score,
                           'reason': '、'.join(reasons) or '扩张/布局',
                           'label': b.coord_to_label(x, y)})
        scored.sort(key=lambda d: -d['score'])
        return scored[:top_n]

    def _simulate(self, x, y, color):
        b = self.b
        grid = [row[:] for row in b.grid]
        grid[y][x] = color
        opp = opposite(color)
        captured = 0
        for nx, ny in b.neighbors(x, y):
            if grid[ny][nx] == opp:
                g = b.get_group(nx, ny, grid)
                if g is not None and not g['liberties']:
                    captured += len(g['stones'])
                    for sx, sy in g['stones']:
                        grid[sy][sx] = Stone.EMPTY
        return grid, captured

    def _captures_if_played(self, x, y, color):
        return self._simulate(x, y, color)[1]

    def _creates_atari(self, x, y, color):
        grid, _ = self._simulate(x, y, color)
        opp = opposite(color)
        count = 0
        for nx, ny in self.b.neighbors(x, y):
            if grid[ny][nx] == opp:
                g = self.b.get_group(nx, ny, grid)
                if g is not None and len(g['liberties']) == 1:
                    count += 1
        return count

    def _saves_own(self, x, y, color):
        for nx, ny in self.b.neighbors(x, y):
            if self.b.get(nx, ny) == color:
                g = self.b.get_group(nx, ny)
                if g is not None and len(g['liberties']) <= 1:
                    return True
        return False

    def _connection_value(self, x, y, color):
        groups = set()
        for nx, ny in self.b.neighbors(x, y):
            if self.b.get(nx, ny) == color:
                g = self.b.get_group(nx, ny)
                if g:
                    groups.add(frozenset(g['stones']))
        return max(0, len(groups) - 1)

    def _territory_value(self, x, y, color, own, opponents):
        empties = sum(1 for nx, ny in self.b.neighbors(x, y)
                      if self.b.get(nx, ny) == Stone.EMPTY)
        near_own = sum(1 for ox, oy in own if abs(ox - x) <= 2 and abs(oy - y) <= 2)
        return empties * 0.2 + min(near_own, 6) * 0.25


# ---------------------------------------------------------------------------
# 图像识别（纯 Pillow，适合 Android 打包）
# ---------------------------------------------------------------------------
class ImageRecognizer:
    """
    从棋盘照片识别局面。纯 Pillow 实现投影法检测网格线：
      1) 灰度化、可选自动对比度
      2) 沿 x/y 方向统计"暗像素"投影，找周期性峰值作为网格线
      3) 在每个交点附近采样亮度，判别黑/白/空
    """

    def __init__(self):
        if not _HAS_PIL:
            raise RuntimeError('缺少 Pillow，无法识别图片。')

    def recognize_file(self, path: str, size: int = 19) -> GoBoard:
        with Image.open(path) as im:
            img = im.convert('RGB')
        return self.recognize_image(img, size)

    def recognize_image(self, img, size: int = 19) -> GoBoard:
        img = img.convert('L')
        # 限制尺寸以控制计算量
        max_dim = 1000
        if max(img.size) > max_dim:
            scale = max_dim / max(img.size)
            img = img.resize((int(img.width * scale), int(img.height * scale)))
        w, h = img.size
        px = img.load()

        # 二值化为"墨迹"："暗"像素 = 1。用全局阈值 + 局部自适应补充
        # 先估算背景亮度（取图像四角平均）
        corners = [px[2, 2], px[w - 3, 2], px[2, h - 3], px[w - 3, h - 3]]
        bg = sum(corners) / 4
        threshold = max(40, min(200, bg * 0.72))

        col = [0] * w
        row = [0] * h
        for y in range(h):
            for x in range(w):
                if px[x, y] < threshold:
                    col[x] += 1
                    row[y] += 1

        x_lines = self._find_lines(col, size, w)
        y_lines = self._find_lines(row, size, h)
        if len(x_lines) < size or len(y_lines) < size:
            raise ValueError(
                f'网格线检测不足：横向 {len(y_lines)}、纵向 {len(x_lines)}，'
                f'需要各 {size} 条。请裁剪图片只留棋盘、改善光线，或确认所选路数正确。')

        x_lines = self._resample(x_lines, size)
        y_lines = self._resample(y_lines, size)

        spacing_x = max(1, (x_lines[-1] - x_lines[0]) // max(1, size - 1))
        spacing_y = max(1, (y_lines[-1] - y_lines[0]) // max(1, size - 1))
        radius = max(3, int(min(spacing_x, spacing_y) * 0.32))

        board = GoBoard(size)
        for gy in range(size):
            for gx in range(size):
                cx, cy = x_lines[gx], y_lines[gy]
                vals = []
                for dy in range(-radius, radius + 1):
                    yy = cy + dy
                    if not (0 <= yy < h):
                        continue
                    for dx in range(-radius, radius + 1):
                        xx = cx + dx
                        if 0 <= xx < w:
                            vals.append(px[xx, yy])
                if not vals:
                    continue
                mean = sum(vals) / len(vals)
                if mean < threshold * 0.55:
                    board.set_stone(gx, gy, Stone.BLACK)
                elif mean > bg * 0.92:
                    board.set_stone(gx, gy, Stone.WHITE)
        return board

    @staticmethod
    def _smooth(arr, k=3):
        n = len(arr)
        out = [0.0] * n
        half = k // 2
        for i in range(n):
            s, c = 0.0, 0
            for j in range(max(0, i - half), min(n, i + half + 1)):
                s += arr[j]; c += 1
            out[i] = s / c if c else 0.0
        return out

    @classmethod
    def _find_lines(cls, proj, expected, length):
        sm = cls._smooth(proj, 3)
        mx = max(sm) or 1
        threshold = mx * 0.30
        candidates = []
        for i in range(1, len(sm) - 1):
            if sm[i] >= threshold and sm[i] >= sm[i - 1] and sm[i] >= sm[i + 1]:
                candidates.append((sm[i], i))
        candidates.sort(reverse=True)
        min_gap = max(4, length // (expected * 2))
        picked = []
        for _, pos in candidates:
            if all(abs(pos - p) >= min_gap for p in picked):
                picked.append(pos)
            if len(picked) >= expected:
                break
        picked.sort()
        return picked

    @staticmethod
    def _resample(lines, n):
        if len(lines) == n:
            return lines
        out = []
        for i in range(n):
            idx = i * (len(lines) - 1) / (n - 1) if n > 1 else 0
            out.append(lines[int(round(idx))])
        return out


def star_points(n: int) -> List[Tuple[int, int]]:
    if n == 19:
        pts = [3, 9, 15]
        return [(x, y) for x in pts for y in pts]
    if n == 13:
        return [(3, 3), (3, 9), (9, 3), (9, 9), (6, 6)]
    if n == 9:
        return [(2, 2), (2, 6), (6, 2), (6, 6), (4, 4)]
    return []
