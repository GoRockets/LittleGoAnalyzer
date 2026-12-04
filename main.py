# -*- coding: utf-8 -*-
"""
围棋数子助手 — Android 版 (Kivy)

功能：
  * 多路棋盘（多标签页）
  * 轮到黑/白切换
  * 落子 / 标记死子 / 查看 三种模式
  * 拍照识别 / 相册选图识别（纯 Pillow 识别）
  * 导入 SGF（系统文件选择器 或 粘贴 SGF 文本）
  * 数子判胜负（中国规则）
  * AI 辅助推荐下一步

打包：见同目录 README.md / .github/workflows/build-apk.yml
"""

from __future__ import annotations

import os
import tempfile
from typing import Optional

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.graphics import Color, Rectangle, Line, Ellipse
from kivy.metrics import dp, sp
from kivy.core.window import Window
from kivy.core.text import LabelBase
from kivy.utils import platform
from kivy.resources import resource_find

from go_core import (Stone, GoBoard, SGFParser, MoveAdvisor, ImageRecognizer,
                     opposite, color_name, star_points)


# ---------------------------------------------------------------------------
# 中文字体注册
# Android 上 Kivy 默认字体 Roboto 不含中文，按钮文字会显示成"豆腐块"。
# 构建时 workflow 会把 NotoSansSC-Regular.otf 下载到本目录，这里把它注册为
# 默认字体（覆盖 Roboto），使所有 Button/Label/Spinner/TextInput 自动用中文字体。
# 桌面本地运行若没有字体文件则静默跳过，不影响使用。
# ---------------------------------------------------------------------------
def _register_chinese_font():
    font_file = 'NotoSansSC-Regular.otf'
    path = None
    # Android 上资源被打包进 assets，用 resource_find 查找
    try:
        path = resource_find(font_file)
    except Exception:
        path = None
    # 兜底：脚本同目录
    if not path:
        local = os.path.join(os.path.dirname(os.path.abspath(__file__)), font_file)
        if os.path.exists(local):
            path = local
    if path and os.path.exists(path):
        try:
            # 覆盖默认字体族，所有未显式指定 font_name 的控件都会用中文字体
            LabelBase.register(name='Roboto', fn_regular=path)
            LabelBase.register(name='RobotoMono', fn_regular=path)
            return True
        except Exception:
            pass
    return False


_HAS_CN_FONT = _register_chinese_font()

# plyer 提供 Android 的相机/文件选择器；桌面可能没有，做优雅降级
# 记录导入失败原因，方便在 App 里显示具体诊断信息
_PLYER_ERR = ''
try:
    from plyer import camera as plyer_camera
    from plyer import filechooser as plyer_filechooser
    _HAS_PLYER = True
except Exception as _e:
    plyer_camera = None
    plyer_filechooser = None
    _HAS_PLYER = False
    _PLYER_ERR = str(_e)

IS_ANDROID = platform == 'android'


# ---------------------------------------------------------------------------
# Android 运行时权限（Android 6.0+/API 23+ 危险权限必须运行时申请）
# buildozer.spec 里声明的权限只是写进 Manifest，还需在运行时 request。
# ---------------------------------------------------------------------------
def _request_android_permissions():
    """
    按系统版本申请权限，避免在 Android 15 上出现"权限与系统版本不一致"的提示。

    关键：plyer 的 filechooser 走 SAF（系统文件选择器），选中的文件会自动获得
    临时 URI 授权，根本不需要 READ/WRITE_EXTERNAL_STORAGE 或 READ_MEDIA_IMAGES。
    Android 13+ 申请这些存储权限反而是多余且被系统废弃的，容易触发兼容性警告。
    因此：
      - 相册选图：不申请任何存储权限（SAF 自带授权）
      - 拍照：只申请 CAMERA（Android 6+ 危险权限）
    """
    if not IS_ANDROID:
        return
    try:
        from android.permissions import request_permissions, Permission
        # 只申请相机权限。存储权限对 SAF 选图无必要，且在 Android 13+ 已废弃。
        request_permissions([Permission.CAMERA])
    except Exception:
        # 权限模块不可用时静默跳过，实际调用时会给出明确提示
        pass


def _resolve_file_path(path: str):
    """
    把 plyer 文件选择器返回的路径转换成可直接读取的真实文件路径。
    图片识别和 SGF 导入都要用（都受 content:// URI 问题影响）。

    Android 上的坑：SAF 文件选择器（相册/SGF）返回的常是 content:// URI，
    它不是真实文件路径，open()/Image.open() 会报 "No such file"。
    必须用 ContentResolver.openInputStream(uri) 读取字节流，另存为临时文件。

    返回 (真实路径, 需清理的临时文件路径或 None)。调用方用完后清理临时文件。
    """
    if not path:
        return path, None
    # file:// 前缀去掉 scheme
    if path.startswith('file://'):
        from urllib.parse import urlparse, unquote
        return unquote(urlparse(path).path), None
    # 普通路径且存在，直接用
    if not path.startswith('content://'):
        return path, None
    # content:// URI → 用 ContentResolver 读流并落盘到临时文件
    try:
        from jnius import autoclass
        PythonActivity = autoclass('org.kivy.android.PythonActivity')
        activity = PythonActivity.mActivity
        Uri = autoclass('android.net.Uri')
        uri = Uri.parse(path)
        resolver = activity.getContentResolver()
        stream = resolver.openInputStream(uri)
        if stream is None:
            raise RuntimeError('无法打开文件流（授权可能已失效）')
        import tempfile as _tf
        suffix = os.path.splitext(path)[1] or '.tmp'
        tmp = _tf.NamedTemporaryFile(suffix=suffix, delete=False)
        tmp_path = tmp.name
        try:
            buf = bytearray(8192)
            while True:
                n = stream.read(buf)
                if n is None or n <= 0:
                    break
                tmp.write(buf[:n])
        finally:
            tmp.close()
            stream.close()
        return tmp_path, tmp_path
    except Exception as e:
        raise RuntimeError(f'读取选中文件失败：{e}')


# ---------------------------------------------------------------------------
# 棋盘绘制控件
# ---------------------------------------------------------------------------
class BoardWidget(Widget):
    def __init__(self, state: 'BoardState', **kwargs):
        super().__init__(**kwargs)
        self.state = state
        self.bind(size=self._on_size, pos=self._on_size)

    def _on_size(self, *args):
        self.draw()

    def _metrics(self):
        side = min(self.width, self.height)
        margin = side * 0.055
        n = self.state.board.size
        cell = (side - 2 * margin) / max(1, n - 1)
        ox = self.x + (self.width - side) / 2 + margin
        oy = self.y + (self.height - side) / 2 + margin
        return ox, oy, cell

    def draw(self):
        self.canvas.clear()
        if self.width <= 0 or self.height <= 0:
            return
        b = self.state.board
        n = b.size
        ox, oy, cell = self._metrics()
        side = (n - 1) * cell

        with self.canvas:
            # 棋盘底色
            Color(0.86, 0.70, 0.42, 1)
            pad = cell * 0.55
            Rectangle(pos=(ox - pad, oy - pad), size=(side + 2 * pad, side + 2 * pad))
            # 网格
            Color(0.15, 0.12, 0.09, 1)
            for i in range(n):
                Line(points=[ox + i * cell, oy, ox + i * cell, oy + side], width=1.2)
                Line(points=[ox, oy + i * cell, ox + side, oy + i * cell], width=1.2)
            # 星位
            r = max(dp(2), cell * 0.09)
            for sx, sy in star_points(n):
                Ellipse(pos=(ox + sx * cell - r, oy + sy * cell - r), size=(2 * r, 2 * r))

            # 棋子
            rad = cell * 0.45
            for gy in range(n):
                for gx in range(n):
                    c = b.get(gx, gy)
                    if c == Stone.EMPTY:
                        continue
                    cx, cy = ox + gx * cell, oy + gy * cell
                    if c == Stone.BLACK:
                        Color(0.07, 0.07, 0.07, 1)
                    else:
                        Color(0.98, 0.98, 0.96, 1)
                    Ellipse(pos=(cx - rad, cy - rad), size=(2 * rad, 2 * rad))
                    if (gx, gy) in b.dead:  # 死子红叉
                        Color(0.85, 0.20, 0.20, 1)
                        d = rad * 0.55
                        Line(points=[cx - d, cy - d, cx + d, cy + d], width=2)
                        Line(points=[cx + d, cy - d, cx - d, cy + d], width=2)

            # 最后一手
            if b.last_move:
                lx, ly = b.last_move
                cx, cy = ox + lx * cell, oy + ly * cell
                Color(0.85, 0.20, 0.20, 1)
                d = rad * 0.32
                Line(circle=(cx, cy, d), width=2)

            # 推荐点
            for i, s in enumerate(self.state.suggestions[:5]):
                gx, gy = s['x'], s['y']
                cx, cy = ox + gx * cell, oy + gy * cell
                rr = cell * 0.42
                Color(0.90, 0.45, 0.10, 1)
                Line(circle=(cx, cy, rr), width=3)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        ox, oy, cell = self._metrics()
        n = self.state.board.size
        gx = int(round((touch.x - ox) / cell))
        gy = int(round((touch.y - oy) / cell))
        if 0 <= gx < n and 0 <= gy < n:
            self.state.on_point(gx, gy)
            self.draw()
            return True
        return super().on_touch_down(touch)


# ---------------------------------------------------------------------------
# 每个标签页的状态
# ---------------------------------------------------------------------------
class BoardState:
    def __init__(self, size: int, title: str):
        self.board = GoBoard(size)
        self.title = title
        self.turn = Stone.BLACK
        self.mode = 'play'   # play / dead / inspect
        self.suggestions = []
        self.board_widget: Optional[BoardWidget] = None
        self.info_label: Optional[Label] = None

    def refresh(self):
        if self.board_widget:
            self.board_widget.draw()
        if self.info_label:
            self.info_label.text = (
                f'{self.title} · {self.board.size}路 · '
                f'轮到{color_name(self.turn)}棋 · 第{self.board.move_number}手 · '
                f'模式:{self.play_mode_name()}')

    def play_mode_name(self):
        return {'play': '落子', 'dead': '标死子', 'inspect': '查看'}.get(self.mode, self.mode)

    def on_point(self, x, y):
        if self.mode == 'dead':
            self.board.toggle_dead(x, y)
            self.suggestions = []
        elif self.mode == 'play':
            if self.board.get(x, y) == Stone.EMPTY:
                if self.board.play(x, y, self.turn):
                    self.turn = opposite(self.turn)
                    self.suggestions = []
                else:
                    App.get_running_app().toast('此处落子不合法（自杀/劫）')
        self.refresh()


# ---------------------------------------------------------------------------
# 弹窗：粘贴 SGF / 显示结果
# ---------------------------------------------------------------------------
class TextPopup(Popup):
    def __init__(self, title, text, editable=False, on_ok=None, **kwargs):
        super().__init__(title=title, size_hint=(0.9, 0.8), **kwargs)
        layout = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(8))
        self.input = TextInput(text=text, readonly=not editable, font_size=sp(14),
                               size_hint_y=1)
        layout.add_widget(self.input)
        btn = Button(text='关闭' if not editable else '导入并关闭', size_hint_y=None, height=dp(44))
        btn.bind(on_press=lambda _: (on_ok(self.input.text) if on_ok else None, self.dismiss()))
        layout.add_widget(btn)
        self.add_widget(layout)


# ---------------------------------------------------------------------------
# 主应用
# ---------------------------------------------------------------------------
class GoAndroidApp(App):
    def build(self):
        self.title = '围棋数子助手'
        self.states: list[BoardState] = []
        if not IS_ANDROID:
            Window.size = (520, 860)
        else:
            # 界面构建完成后再申请权限，避免阻塞首屏
            from kivy.clock import Clock
            Clock.schedule_once(lambda _dt: _request_android_permissions(), 0.5)

        root = BoxLayout(orientation='vertical')
        self.tabs = TabbedPanel(do_default_tab=False, tab_height=dp(44))
        root.add_widget(self.tabs)

        bar = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(50), spacing=dp(4),
                        padding=[dp(4), dp(4)])
        self._build_bottom_bar(bar)
        root.add_widget(bar)

        self.add_board(19, '棋盘1')
        return root

    # ---------- 底部操作栏 ----------
    def _build_bottom_bar(self, bar):
        b1 = Button(text='新建棋盘', font_size=sp(13))
        b1.bind(on_press=lambda _: self.add_board_dialog())
        bar.add_widget(b1)

        b2 = Button(text='导入SGF', font_size=sp(13))
        b2.bind(on_press=lambda _: self.import_sgf())
        bar.add_widget(b2)

        b3 = Button(text='拍照识别', font_size=sp(13))
        b3.bind(on_press=lambda _: self.capture_photo())
        bar.add_widget(b3)

        b4 = Button(text='数子', font_size=sp(13))
        b4.bind(on_press=lambda _: self.count_board())
        bar.add_widget(b4)

        b5 = Button(text='推荐', font_size=sp(13))
        b5.bind(on_press=lambda _: self.suggest())
        bar.add_widget(b5)

    # ---------- 标签页 ----------
    def add_board(self, size: int, title: str = None):
        idx = len(self.states) + 1
        title = title or f'棋盘{idx}'
        st = BoardState(size, title)
        self.states.append(st)

        item = TabbedPanelItem(text=f'{title}（{size}路）')
        layout = BoxLayout(orientation='vertical', spacing=dp(4))

        # 顶部控制区
        top = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(42), spacing=dp(4))
        turn_btn = ToggleButton(text=f'● 轮到黑', font_size=sp(13))
        turn_btn.bind(on_press=lambda _: self.toggle_turn(st, turn_btn))
        top.add_widget(turn_btn)
        st.turn_btn = turn_btn

        mode_sp = Spinner(text='落子', values=('落子', '标死子', '查看'), font_size=sp(13))
        mode_sp.bind(text=lambda sp, val: self.change_mode(st, val))
        top.add_widget(mode_sp)
        layout.add_widget(top)

        # 棋盘
        bw = BoardWidget(st, size_hint_y=1)
        st.board_widget = bw
        layout.add_widget(bw)

        # 信息条
        info = Label(text='', size_hint_y=None, height=dp(30), font_size=sp(12))
        st.info_label = info
        layout.add_widget(info)

        # 本页小工具
        tools = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(42), spacing=dp(4))
        clear_btn = Button(text='清空', font_size=sp(12))
        clear_btn.bind(on_press=lambda _: self.clear_board(st))
        tools.add_widget(clear_btn)
        photo_btn = Button(text='相册识别', font_size=sp(12))
        photo_btn.bind(on_press=lambda _: self.pick_photo(st))
        tools.add_widget(photo_btn)
        txt_btn = Button(text='粘贴SGF', font_size=sp(12))
        txt_btn.bind(on_press=lambda _: self.paste_sgf(st))
        tools.add_widget(txt_btn)
        layout.add_widget(tools)

        item.add_widget(layout)
        self.tabs.add_widget(item)
        self.tabs.switch_to(item)
        st.refresh()
        return st

    def add_board_dialog(self):
        def do_ok(text):
            try:
                size = int(text.strip())
                if 5 <= size <= 25:
                    self.add_board(size)
                else:
                    self.toast('请输入 5~25 之间的路数')
            except ValueError:
                self.toast('请输入数字')
        TextPopup(title='新建棋盘', text='19', editable=True, on_ok=do_ok).open()

    @property
    def cur(self) -> BoardState:
        item = self.tabs.current_tab
        if item is None:
            return self.states[0]
        for st in self.states:
            if st.title in item.text:
                return st
        return self.states[0]

    # ---------- 控制 ----------
    def toggle_turn(self, st, btn):
        st.turn = opposite(st.turn)
        btn.text = f'● 轮到黑' if st.turn == Stone.BLACK else '○ 轮到白'
        st.suggestions = []
        st.refresh()

    def change_mode(self, st, val):
        st.mode = {'落子': 'play', '标死子': 'dead', '查看': 'inspect'}.get(val, 'play')
        st.refresh()

    def clear_board(self, st):
        st.board.reset()
        st.turn = Stone.BLACK
        st.suggestions = []
        st.turn_btn.text = '● 轮到黑'
        st.refresh()

    # ---------- SGF ----------
    def import_sgf(self):
        st = self.cur
        if _HAS_PLYER and plyer_filechooser:
            try:
                plyer_filechooser.open_file(
                    filters=['*.sgf', '*.*'],
                    on_selection=lambda sel: self._on_sgf_file(st, sel))
                return
            except Exception:
                pass
        self.paste_sgf(st)

    def _on_sgf_file(self, st, selection):
        if not selection or not selection[0]:
            return
        tmp_to_remove = None
        try:
            # Android 相册/文件选择器返回 content:// URI，先转成真实文件
            real_path, tmp_to_remove = _resolve_file_path(selection[0])
            with open(real_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            self._apply_sgf(st, content)
        except Exception as e:
            self.toast(f'SGF 读取失败：{e}')
        finally:
            if tmp_to_remove:
                try:
                    os.unlink(tmp_to_remove)
                except Exception:
                    pass

    def paste_sgf(self, st=None):
        st = st or self.cur
        TextPopup(title='粘贴 SGF 内容', text='', editable=True,
                  on_ok=lambda txt: self._apply_sgf(st, txt)).open()

    def _apply_sgf(self, st, content):
        try:
            board = SGFParser.parse(content)
            st.board = board
            st.turn = Stone.BLACK
            st.suggestions = []
            st.turn_btn.text = '● 轮到黑'
            # 更新标签文字为实际路数
            st.title = st.title.split('（')[0]
            st.refresh()
            for item in self.tabs.tab_list:
                if st.title in item.text:
                    item.text = f'{st.title}（{board.size}路）'
            self.toast(f'已导入 SGF（{board.size}路）')
        except Exception as e:
            self.toast(f'SGF 解析失败：{e}')

    # ---------- 照片 ----------
    def capture_photo(self):
        st = self.cur
        if not _HAS_PLYER or not plyer_camera:
            self.toast(f'相机模块未加载：{_PLYER_ERR or "缺少 plyer 依赖"}')
            return
        try:
            path = os.path.join(tempfile.gettempdir(), 'go_board_photo.jpg')
            plyer_camera.take_picture(
                filename=path,
                on_complete=lambda p: self._on_photo(st, p))
        except Exception as e:
            self.toast(f'相机启动失败：{e}')

    def pick_photo(self, st=None):
        st = st or self.cur
        if not _HAS_PLYER or not plyer_filechooser:
            self.toast(f'文件选择模块未加载：{_PLYER_ERR or "缺少 plyer 依赖"}')
            return
        try:
            plyer_filechooser.open_file(
                filters=['*.jpg', '*.jpeg', '*.png', '*.*'],
                on_selection=lambda sel: self._on_photo(st, sel[0] if sel else None))
        except Exception as e:
            self.toast(f'选图失败：{e}')

    def _on_photo(self, st, path):
        if not path:
            return
        def do_ok(text):
            try:
                size = int(text.strip())
                self._recognize(st, path, size)
            except ValueError:
                self.toast('请输入数字路数')
        TextPopup(title='照片路数', text=str(st.board.size), editable=True,
                  on_ok=do_ok).open()

    def _recognize(self, st, path, size):
        real_path = None
        tmp_to_remove = None
        try:
            # Android 相册返回 content:// URI，先转成 PIL 可读的真实文件
            real_path, tmp_to_remove = _resolve_file_path(path)
            board = ImageRecognizer().recognize_file(real_path, size)
            st.board = board
            st.turn = Stone.BLACK
            st.suggestions = []
            st.turn_btn.text = '● 轮到黑'
            st.title = st.title.split('（')[0]
            st.refresh()
            for item in self.tabs.tab_list:
                if st.title in item.text:
                    item.text = f'{st.title}（{board.size}路）'
            stones = board.count()['black_stones'] + board.count()['white_stones']
            if stones == 0:
                self.toast(f'已识别{size}路网格，但未识别到棋子。请确认照片清晰、光线均匀、路数正确，或改用手动落子')
            else:
                self.toast(f'识别完成（{size}路，{stones}枚棋子），请人工校对')
        except Exception as e:
            self.toast(f'识别失败：{e}')
        finally:
            # 清理从 content:// URI 导出的临时文件
            if tmp_to_remove:
                try:
                    os.unlink(tmp_to_remove)
                except Exception:
                    pass

    # ---------- 数子 / 推荐 ----------
    def count_board(self):
        st = self.cur
        r = st.board.count()
        text = (f'黑子:{r["black_stones"]}  白子:{r["white_stones"]}\n'
                f'黑地:{r["black_territory"]}  白地:{r["white_territory"]}\n'
                f'公气:{r["neutral"]}  死子标记:{r["dead_count"]}\n'
                f'--------------------\n'
                f'黑方:{r["black_score"]:.2f}\n'
                f'白方:{r["white_score"]:.2f}（贴目{r["komi"]}）\n'
                f'--------------------\n'
                f'★ {r["result"]}\n\n'
                f'数子前请用"标死子"标记死子。')
        TextPopup(title='数子结果', text=text).open()

    def suggest(self):
        st = self.cur
        tips = MoveAdvisor(st.board).suggest(st.turn, top_n=5)
        st.suggestions = tips
        st.board_widget.draw()
        lines = [f'轮到{color_name(st.turn)}棋，推荐：', '']
        for i, t in enumerate(tips, 1):
            lines.append(f'{i}. {t["label"]:<6} {t["score"]:5.1f} ({t["reason"]})')
        lines.append('\n（启发式建议，仅供参考）')
        TextPopup(title='AI 推荐落子', text='\n'.join(lines)).open()

    # ---------- 提示 ----------
    def toast(self, message):
        popup = Popup(title='提示',
                      content=Label(text=message, font_size=sp(15)),
                      size_hint=(0.8, 0.28))
        popup.open()


if __name__ == '__main__':
    GoAndroidApp().run()
