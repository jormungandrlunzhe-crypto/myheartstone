"""Native offline adventure UI with searchable, unrestricted local-card selection."""
import json
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
from .catalog import ROOT, CARDS, TREASURES, COLLECTIBLE, CLASSES, HEROES, text, passive, search
from .battle import supported, support_label
from .run import Run
from .visuals import Art, HERO_IDS

BG = '#231913'
PANEL = '#38291d'
PAPER = '#ead9b5'
INK = '#342319'
GOLD = '#f2cd80'
MUTED = '#d2b995'
GREEN = '#a4d395'
RED = '#f4aa93'
AUTO = ROOT / 'data/dungeon-autosave.json'
FONT = 'Microsoft YaHei UI'


def button(parent, title, command, accent=False, **kwargs):
    return tk.Button(parent, text=title, command=command, bg='#d9ac5d' if accent else '#6b4428',
                     fg=INK if accent else '#f6dfaf', activebackground='#efd08b',
                     activeforeground=INK, relief='raised', bd=2, padx=14, pady=7,
                     font=(FONT, 10, 'bold'), cursor='hand2', **kwargs)


def label(parent, title, size=11, color='#eee7da', bg=PANEL, bold=False, **kwargs):
    return tk.Label(parent, text=title, font=(FONT, size, 'bold' if bold else 'normal'),
                    bg=bg, fg=color, **kwargs)


class Picker(tk.Toplevel):
    def __init__(self, app, kind='cards', on_pick=None):
        super().__init__(app)
        self.app, self.kind, self.on_pick = app, kind, on_pick
        self.title('全部地下城宝藏' if kind == 'treasures' else '本机全部版本卡牌 · 跨职业')
        self.configure(bg=BG)
        self.geometry('1100x730')
        self.minsize(950, 640)
        self.transient(app)
        self.query = tk.StringVar()
        self.hero = tk.StringVar(value='全部职业')
        self.ready = tk.BooleanVar(value=False)
        self.page = 0
        self.selected = None
        head = tk.Frame(self, bg=BG)
        head.pack(fill='x', padx=24, pady=(22, 12))
        label(head, '宝藏全览' if kind == 'treasures' else '你的卡牌，你来选择', 22, GOLD, BG, True).pack(side='left')
        label(head, '不受随机三选一或职业限制', 10, MUTED, BG).pack(side='right')
        filters = tk.Frame(self, bg=BG)
        filters.pack(fill='x', padx=24, pady=5)
        self.entry = tk.Entry(filters, textvariable=self.query, font=(FONT, 12), width=34,
                              bg=PAPER, fg=INK, relief='flat')
        self.entry.pack(side='left', ipady=8)
        self.entry.bind('<Return>', lambda e: self.refresh(reset=True))
        button(filters, '搜索名称 / 效果 / ID', lambda: self.refresh(reset=True)).pack(side='left', padx=8)
        choices = ['全部职业'] + list(CLASSES.values())
        combo = ttk.Combobox(filters, values=choices, textvariable=self.hero, state='readonly', width=12)
        combo.pack(side='left', padx=6)
        combo.bind('<<ComboboxSelected>>', lambda e: self.refresh(reset=True))
        tk.Checkbutton(filters, text='只看可对战', variable=self.ready, command=lambda: self.refresh(reset=True),
                       bg=BG, fg=GREEN, selectcolor=PANEL, activebackground=BG,
                       activeforeground=GREEN, font=(FONT, 10)).pack(side='left')
        body = tk.Frame(self, bg=BG)
        body.pack(fill='both', expand=True, padx=24, pady=12)
        self.gallery = tk.Canvas(body, bg='#5a3e26', highlightthickness=2, highlightbackground='#b58348')
        self.gallery.pack(side='left', fill='both', expand=True)
        self.gallery.bind('<Configure>', lambda e: self.draw_cards())
        self.gallery.bind('<MouseWheel>', lambda e: self.turn_page(-1 if e.delta > 0 else 1))
        self.detail = tk.Frame(body, bg=PANEL, width=310)
        self.detail.pack(side='right', fill='y', padx=(18, 0))
        self.detail.pack_propagate(False)
        self.art_label = label(self.detail, '选择一张卡牌', 15, GOLD)
        self.art_label.pack(pady=(12, 4))
        self.info = label(self.detail, '', 12, anchor='nw', justify='left', wraplength=272)
        self.info.pack(fill='both', expand=True, padx=18)
        self.add = button(self.detail, '加入选择', self.pick, accent=True)
        if on_pick:
            self.add.pack(fill='x', padx=18, pady=18)
        bottom = tk.Frame(self, bg=BG)
        bottom.pack(fill='x', padx=24)
        button(bottom, '上一页', lambda: self.turn_page(-1)).pack(side='left')
        button(bottom, '下一页', lambda: self.turn_page(1)).pack(side='left', padx=8)
        self.count = label(bottom, '', 10, MUTED, BG)
        self.count.pack(side='left', padx=10)
        self.selection = label(self, '', 10, GOLD, BG, justify='left', anchor='w', wraplength=1000)
        self.selection.pack(fill='x', padx=24, pady=(12, 20))
        self.refresh()

    def refresh(self, reset=False):
        if reset:
            self.page = 0
        hero = next((k for k, v in CLASSES.items() if v == self.hero.get()), 'ALL')
        self.ids = search(self.query.get(), self.kind, hero)
        if self.ready.get():
            self.ids = [i for i in self.ids if supported(i)]
        self.page = max(0, min(self.page, max(0, (len(self.ids) - 1) // 15)))
        self.selected = None
        self.draw_cards()
        self.count.config(text=f'{len(self.ids):,} 项  ·  第 {self.page + 1} / {max(1, (len(self.ids) + 14) // 15)} 页  ·  滚轮翻页')
        current = self.ids[self.page * 15:(self.page + 1) * 15]
        if current:
            self.select_card(current[0])
        else:
            self.art_label.config(image='', text='没有找到匹配项')
            self.info.config(text='试试更短的名称或清除筛选条件。')
        self.selection_text()

    def draw_cards(self):
        if not hasattr(self, 'gallery') or not self.gallery.winfo_exists():
            return
        c = self.gallery
        w, h = max(620, c.winfo_width()), max(440, c.winfo_height())
        c.delete('all')
        parchment = self.app.art.surface('AdventureDungeonCrawl_Paper.png', w, h,
                                         crop=(60, 95, 950, 625), dim=.92)
        if parchment:
            c.create_image(0, 0, image=parchment, anchor='nw')
        cw = min(115, (w - 40) / 5 - 8)
        ch = min(145, (h - 30) / 3 - 6)
        step_x = (w - 20) / 5
        step_y = (h - 12) / 3
        for idx, cid in enumerate(self.ids[self.page * 15:(self.page + 1) * 15]):
            col, row = idx % 5, idx // 5
            x = 10 + col * step_x + (step_x - cw) / 2
            y = 6 + row * step_y + (step_y - ch) / 2
            tag = f'card:{cid}'
            selected = self.selected == cid
            if selected:
                c.create_rectangle(x - 3, y - 3, x + cw + 3, y + ch + 3,
                                   fill='#f0c454', outline='#fff0aa', width=2, tags=tag)
            kind = 'spell' if CARDS[cid]['type'] == 'SPELL' and not passive(cid) else 'hand'
            picture = self.app.art.card(cid, int(cw), int(ch), kind)
            c.create_image(x, y, image=picture, anchor='nw', tags=tag)
            c.create_text(x + cw / 2, y + ch * .72, text=CARDS[cid]['name'],
                          fill='#38241c', font=(FONT, 8, 'bold'), width=cw - 12,
                          justify='center', tags=tag)
            c.create_oval(x + 1, y + 1, x + 27, y + 27, fill='#245e93' if not passive(cid) else '#98652d',
                          outline='#ebd598', width=2, tags=tag)
            c.create_text(x + 14, y + 14, text='∞' if passive(cid) else str(CARDS[cid].get('cost', 0)),
                          fill='white', font=(FONT, 10, 'bold'), tags=tag)
            if not supported(cid):
                c.create_rectangle(x + 3, y + ch - 18, x + cw - 3, y + ch - 2, fill='#653527', outline='', tags=tag)
                c.create_text(x + cw / 2, y + ch - 10, text='效果待接入',
                              fill='#ffe4cd', font=(FONT, 8, 'bold'), tags=tag)
            c.tag_bind(tag, '<Button-1>', lambda e, card=cid: self.select_card(card))
            c.tag_bind(tag, '<Double-1>', lambda e, card=cid: (self.select_card(card), self.pick()))

    def select_card(self, cid):
        if cid != self.selected:
            self.selected = cid
            self.draw_cards()
        self.show_selected()

    def turn_page(self, delta):
        self.page += delta
        self.refresh()

    def show_selected(self, event=None):
        if not self.selected:
            return
        cid = self.selected
        c = CARDS[cid]
        im = self.app.art.card(cid, 170, 210, 'spell' if c['type'] == 'SPELL' else 'hand')
        self.art_label.config(image=im or '', text='' if im else c['name'])
        stats = f"攻击 {c.get('attack', '—')}  /  生命 {c.get('health', '—')}" if c['type'] in ('MINION', 'WEAPON') else ''
        self.info.config(text=f"{c['name']}\n\n{text(cid) or '无额外效果'}\n\n{stats}\n\n{support_label(cid)}\n{cid}\n版本系列：{c.get('set', '')}")
        self.add.config(text='选择这个宝藏' if self.kind == 'treasures' else '选择这张牌')

    def selection_text(self):
        r = self.app.run
        if r.phase == 'reward':
            names = '、'.join(CARDS[i]['name'] for i in r.reward_cards) or '尚未选择'
            treasure = CARDS[r.reward_treasure]['name'] if r.reward_treasure else '尚未选择'
            self.selection.config(text=f'已选卡牌 {len(r.reward_cards)}/3：{names}' + (f'\n宝藏：{treasure}' if r.needs_treasure else ''))
        else:
            self.selection.config(text='全部卡牌均可选入套牌并保存；标为“效果待接入”的卡牌需要先完成效果实现才能参与对战。')

    def pick(self):
        if not self.selected or not self.on_pick:
            return
        if self.app.action(lambda: self.on_pick(self.selected)):
            self.selection_text()


class App(tk.Tk):
    def __init__(self, auto_load=True):
        super().__init__()
        self.title('地下城冒险 · 狗头人与地下世界 · 自由选择版')
        self.geometry('1280x800')
        self.minsize(1100, 760)
        self.configure(bg=BG)
        self.art = Art(self)
        self.run = Run()
        self.history = []
        self.selected = None
        self.dirty = False
        self.ai_pending = False
        self.status = tk.StringVar(value='独立离线试制版 · 当前本机卡牌数值 · 支持完整目录自由选择')
        if auto_load and AUTO.exists():
            try:
                self.run = Run.load(AUTO)
                self.status.set('已恢复上次自动保存的冒险。')
            except (OSError, ValueError) as exc:
                self.status.set(f'自动存档无法载入，已保留原文件：{exc}')
        self.style()
        self.header()
        self.content = tk.Frame(self, bg=BG)
        self.content.pack(fill='both', expand=True, padx=24, pady=12)
        self.footer = label(self, '', 10, MUTED, BG, anchor='w', padx=24)
        self.footer.config(textvariable=self.status)
        self.footer.pack(fill='x', pady=(0, 14))
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Control-s>', lambda e: self.save())
        self.bind('<Control-z>', lambda e: self.undo())
        self.bind('<Escape>', lambda e: self.cancel())
        self.render()

    def style(self):
        s = ttk.Style(self)
        s.theme_use('clam')
        s.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground='#eee7da',
                    rowheight=34, font=(FONT, 10), borderwidth=0)
        s.configure('Treeview.Heading', background='#343335', foreground=GOLD, font=(FONT, 10, 'bold'))
        s.map('Treeview', background=[('selected', '#66502e')], foreground=[('selected', '#fff5de')])

    def header(self):
        top = tk.Frame(self, bg=BG)
        top.pack(fill='x', padx=24, pady=(18, 0))
        label(top, '地下城冒险', 26, GOLD, BG, True).pack(side='left')
        label(top, '狗头人与地下世界  /  自由选择版', 11, MUTED, BG).pack(side='left', padx=18)
        for name, callback in [('存档', self.save), ('读档', self.load), ('撤销', self.undo), ('新冒险', self.new)]:
            button(top, name, callback).pack(side='right', padx=4)
        nav = tk.Frame(self, bg=BG)
        nav.pack(fill='x', padx=24, pady=(16, 0))
        for name, callback in [('冒险旅程', self.render), ('全部宝藏', lambda: self.picker('treasures')),
                               ('全部卡牌 · 跨职业', lambda: self.picker('cards')), ('我的套牌', self.deck_view)]:
            button(nav, name, callback).pack(side='left', padx=(0, 8))
        button(nav, '复刻进度与说明', self.about).pack(side='right')

    def action(self, fn):
        previous = self.run.state()
        try:
            fn()
        except (ValueError, IndexError) as exc:
            self.run = Run.restore(previous)
            self.status.set(str(exc))
            self.play_sound('error')
            if self.run.phase == 'battle' and hasattr(self, 'hint'):
                self.selected = None
                self.hint.config(text=str(exc))
                self.draw_board()
            else:
                messagebox.showinfo('暂时无法执行', str(exc), parent=self)
            return False
        self.history.append(previous)
        self.history = self.history[-40:]
        self.selected = None
        self.dirty = True
        self.autosave()
        self.play_sound('click')
        self.render()
        return True

    def play_sound(self, name):
        try:
            import winsound
            path = ROOT / 'assets/tavern-skin' / (name + '.wav')
            if path.is_file():
                winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (ImportError, RuntimeError, OSError):
            pass

    def autosave(self):
        try:
            self.run.save(AUTO)
            self.status.set('进度已自动保存  ·  Ctrl+S 另存  ·  Ctrl+Z 撤销  ·  Esc 取消选择')
        except OSError as exc:
            self.status.set(f'自动保存失败：{exc}。请使用“存档”另存。')

    def render(self):
        for w in self.content.winfo_children():
            w.destroy()
        self.selected = None
        if self.run.phase == 'battle':
            self.battle_view()
            return
        self.map_canvas = tk.Canvas(self.content, bg=BG, highlightthickness=0)
        self.map_canvas.pack(fill='both', expand=True)
        self.map_controls = []
        self.map_canvas.bind('<Configure>', lambda e: self.draw_map())
        self.draw_map()

    def map_button(self, x, y, title, command, accent=False, width=16):
        widget = button(self.map_canvas, title, command, accent, width=width)
        self.map_controls.append(widget)
        self.map_canvas.create_window(x, y, window=widget)

    def draw_map(self):
        if not hasattr(self, 'map_canvas') or not self.map_canvas.winfo_exists():
            return
        c = self.map_canvas
        r = self.run
        w, h = max(950, c.winfo_width()), max(560, c.winfo_height())
        for widget in getattr(self, 'map_controls', []):
            widget.destroy()
        self.map_controls = []
        c.delete('all')
        scene = self.art.surface('LOOT_FrameArt.png', w, h, crop=(0, 0, 1024, 630), dim=.59)
        if scene:
            c.create_image(0, 0, image=scene, anchor='nw')
        paper_w = int(w * .61)
        paper = self.art.surface('AdventureDungeonCrawl_Paper.png', paper_w, h - 22,
                                 crop=(38, 75, 980, 655))
        if paper:
            c.create_image(10, 10, image=paper, anchor='nw')
        c.create_text(54, 38, text='狗头人与地下世界', fill='#f8d797',
                      font=(FONT, 20, 'bold'), anchor='nw')
        c.create_text(55, 75, text=f'{CLASSES[r.hero]}的八场冒险', fill='#f3d9a2',
                      font=(FONT, 11, 'bold'), anchor='nw')
        map_left = 90
        map_right = paper_w - 148
        nodes = []
        for idx in range(8):
            x = map_left if idx % 2 == 0 else map_right
            y = 128 + idx * ((h - 230) / 7)
            nodes.append((x, y))
        for p1, p2 in zip(nodes, nodes[1:]):
            c.create_line(*p1, *p2, fill='#996c37', width=6, smooth=True, dash=(9, 7))
        for idx, ((x, y), boss) in enumerate(zip(nodes, r.route), 1):
            passed = idx < r.stage
            active = idx == r.stage
            fill = '#dcad49' if active else '#668453' if passed else '#845c38'
            c.create_oval(x - 26, y - 26, x + 26, y + 26, fill='#52351e', outline='#ddaa5d', width=3)
            c.create_oval(x - 20, y - 20, x + 20, y + 20, fill=fill, outline='#fff0be' if active else '#bd8d54', width=3)
            c.create_text(x, y, text='✓' if passed else str(idx), fill='#2d1d14' if active else '#fff1c7',
                          font=(FONT, 16, 'bold'))
            on_left = (idx - 1) % 2 == 0
            name_x = x + 34 if on_left else x - 34
            c.create_text(name_x, y, text=CARDS[boss]['name'],
                          fill='#29180f' if active else '#39251a', font=(FONT, 10, 'bold'),
                          anchor='w' if on_left else 'e', width=160)
        c.create_text(55, h - 67, text=f'牌库 {len(r.deck)} 张    被动宝藏 {len(r.treasures)} 个',
                      fill='#f3d39d', font=(FONT, 11, 'bold'), anchor='nw')
        c.create_text(55, h - 43, text='试制路线 · 原版首领牌组仍在还原', fill='#d6b889', font=(FONT, 9), anchor='nw')
        sign_x, sign_w = int(w * .63), int(w * .36)
        sign = self.art.surface('WoodenSign_Parchment_LOOT.png', sign_w, h - 18,
                                crop=(110, 205, 1012, 1024))
        if sign:
            c.create_image(sign_x, 10, image=sign, anchor='nw')
        mid = sign_x + sign_w / 2
        inner = sign_w * .73
        if r.phase == 'camp':
            boss = r.route[r.stage - 1]
            c.create_text(mid, 88, text=f'第 {r.stage} 关', fill=GOLD, font=(FONT, 14, 'bold'))
            picture = self.art.card(boss, 170, 180, 'hero')
            c.create_image(mid, 190, image=picture)
            c.create_text(mid, 300, text=CARDS[boss]['name'], fill='#fff0c6', font=(FONT, 17, 'bold'), width=inner)
            power = next((v for v in CARDS.values() if v['dbfId'] == CARDS[boss].get('heroPowerDbfId')), None)
            if power:
                c.create_text(mid, 345, text=f'{power["name"]}\n{text(power["id"])}',
                              fill='#e5ceab', font=(FONT, 10), justify='center', width=inner, anchor='n')
            self.map_button(mid, h - 139, '进入地下城', lambda: self.action(self.run.start_battle), True)
            self.map_button(mid, h - 80, '查看我的套牌', self.deck_view)
        elif r.phase == 'reward':
            c.create_text(mid, 78, text='战利品', fill=GOLD, font=(FONT, 22, 'bold'))
            c.create_text(mid, 113, text='宝藏和卡牌，由你决定', fill='#e6cda5', font=(FONT, 10))
            if r.needs_treasure:
                chosen = r.reward_treasure
                image = self.art.card(chosen, 105, 130) if chosen else self.art.surface('AdventureTreasurePouch.png', 105, 130, crop=(0, 225, 960, 1015))
                if image:
                    c.create_image(mid, 193, image=image)
                title = CARDS[chosen]['name'] if chosen else '尚未选择宝藏'
                c.create_text(mid, 265, text=title, fill='#f6d889', font=(FONT, 11, 'bold'))
                self.map_button(mid, 260, '挑选全部宝藏', lambda: self.picker('treasures'), True)
                cards_y = 315
            else:
                cards_y = 167
            c.create_text(mid, cards_y - 24, text=f'选择卡牌  {len(r.reward_cards)} / 3', fill='#f1d4a4', font=(FONT, 11, 'bold'))
            for idx in range(3):
                cid = r.reward_cards[idx] if idx < len(r.reward_cards) else None
                y = cards_y + idx * 49
                title = f'{idx + 1}.  {CARDS[cid]["name"]}' if cid else f'{idx + 1}.  等待选择'
                c.create_text(mid - inner / 2, y, text=title, fill='#f0ddbf', font=(FONT, 10), anchor='w', width=inner - 42)
                if cid:
                    self.map_button(mid + inner / 2 - 18, y, '×', lambda i=idx: self.action(lambda: self.run.reward_cards.pop(i)), width=2)
            self.map_button(mid, min(h - 105, cards_y + 148), '从全部卡牌中选', lambda: self.picker('cards'))
            self.map_button(mid, h - 63, '确认奖励', lambda: self.action(self.run.confirm_reward), True)
        else:
            title = '冒险通关' if r.phase == 'complete' else '冒险结束'
            c.create_text(mid, 122, text=title, fill=GOLD, font=(FONT, 25, 'bold'))
            c.create_text(mid, 260, text=f'到达第 {r.stage} 关\n套牌 {len(r.deck)} 张 · 宝藏 {len(r.treasures)} 个',
                          fill='#f3ddb6', font=(FONT, 13), justify='center')
            self.map_button(mid, h - 140, '查看这次套牌', self.deck_view)
            self.map_button(mid, h - 80, '重新出发', self.new, True)

    def picker(self, kind, override=None):
        r = self.run
        callback = override
        if callback is None and r.phase == 'reward':
            callback = (lambda cid: self.run.choose_treasure(cid)) if kind == 'treasures' and r.needs_treasure else (lambda cid: self.run.choose_card(cid)) if kind == 'cards' else None
        elif callback is None and r.phase == 'camp':
            def add(cid):
                r = self.run
                if r.phase != 'camp':
                    raise ValueError('请在营地编辑套牌。')
                if passive(cid):
                    if len(r.treasures) >= 12:
                        raise ValueError('自定义被动宝藏上限为12个。')
                    r.treasures.append(cid)
                else:
                    r.edit_deck(None, cid)
            callback = add
        return Picker(self, kind, callback)

    def deck_view(self):
        win = tk.Toplevel(self)
        win.title('我的套牌 · 自由编辑')
        win.geometry('880x650')
        win.configure(bg=BG)
        win.transient(self)
        label(win, '我的套牌', 24, GOLD, BG, True).pack(anchor='w', padx=24, pady=20)
        tree = ttk.Treeview(win, columns=('name', 'cost', 'status'), show='headings')
        for key, title, width in [('name', '卡牌 / 宝藏', 320), ('cost', '费用', 70), ('status', '状态', 210)]:
            tree.heading(key, text=title)
            tree.column(key, width=width)
        scroll = ttk.Scrollbar(win, command=tree.yview)
        scroll.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill='both', expand=True, padx=24)
        def refresh():
            tree.delete(*tree.get_children())
            for kind, ids in [('d', self.run.deck), ('p', self.run.treasures)]:
                for idx, cid in enumerate(ids):
                    tree.insert('', 'end', iid=f'{kind}{idx}', values=(CARDS[cid]['name'], '被动' if kind == 'p' else CARDS[cid].get('cost', 0), support_label(cid)))
        def remove():
            if self.run.phase != 'camp':
                messagebox.showinfo('营地编辑', '请在两场对战之间的营地编辑套牌。', parent=win)
                return
            selected = tree.selection()
            if not selected:
                return
            value = selected[0]
            self.action(lambda: self.run.edit_deck(int(value[1:])) if value[0] == 'd' else self.run.treasures.pop(int(value[1:])))
            refresh()
        def add(kind):
            picker = self.picker(kind)
            win.wait_window(picker)
            refresh()
        controls = tk.Frame(win, bg=BG)
        controls.pack(fill='x', padx=24, pady=16)
        button(controls, '添加卡牌', lambda: add('cards'), True).pack(side='left', padx=4)
        button(controls, '添加宝藏', lambda: add('treasures')).pack(side='left', padx=4)
        button(controls, '移除选中项', remove).pack(side='left', padx=4)
        label(win, '自由编辑只在营地生效。收藏全部开放；对战只执行已接入的卡牌效果。', 10, MUTED, BG).pack(pady=(0, 18))
        refresh()

    def battle_view(self):
        b = self.run.battle
        toolbar = tk.Frame(self.content, bg=BG)
        toolbar.pack(fill='x', pady=(0, 8))
        self.hint = label(toolbar, '点击或拖动手牌出牌；将随从拖向敌人攻击。右键查看详情。', 11, GOLD, BG)
        self.hint.pack(side='left')
        if b.result:
            title = {'win': '胜利 · 领取奖励', 'loss': '失败 · 返回旅程', 'draw': '平局 · 结束冒险'}[b.result]
            button(toolbar, title, lambda: self.action(self.run.finish_battle), True).pack(side='right')
        else:
            label(toolbar, f'第 {self.run.stage} / 8 关', 11, MUTED, BG).pack(side='right', padx=12)
        self.canvas = tk.Canvas(self.content, bg='#292822', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self.draw_board())
        self.drag_from = None
        self.dragging = False
        self.hover_item = None
        self.canvas.bind('<ButtonPress-1>', self.board_press)
        self.canvas.bind('<B1-Motion>', self.board_drag)
        self.canvas.bind('<ButtonRelease-1>', self.board_release)
        self.canvas.bind('<Motion>', self.board_hover)
        self.canvas.bind('<Leave>', lambda e: self.canvas.delete('tooltip'))
        self.canvas.bind('<Button-3>', self.board_right_click)
        self.draw_board()
        if b.active == 1 and not b.result and not self.ai_pending:
            self.ai_pending = True
            self.after(350, self.ai)

    def draw_board(self):
        if not hasattr(self, 'canvas') or not self.canvas.winfo_exists() or self.run.phase != 'battle':
            return
        c, b = self.canvas, self.run.battle
        self.hover_item = None
        w, h = max(1000, c.winfo_width()), max(450, c.winfo_height())
        c.delete('all')
        board = self.art.surface('board.png', w, h, crop=(0, 0, 1600, 870))
        if board:
            c.create_image(0, 0, image=board, anchor='nw')
        c.create_text(27, 17, anchor='nw', text=f'第 {self.run.stage} 关 · 回合 {b.turn} · {"你的回合" if b.active == 0 else "首领回合"}',
                      fill='#ffdf9a', font=(FONT, 11, 'bold'))
        c.create_text(26, 48, anchor='nw', text=f'首领手牌 {len(b.players[1]["hand"])}    牌库 {len(b.players[1]["deck"])}',
                      fill='#f6e3bd', font=(FONT, 10))
        legal = set()
        if self.selected and b.active == 0 and not b.result:
            try:
                kind, value = self.selected
                if kind == 'play':
                    legal = set(b.legal_spell_targets(0, b.players[0]['hand'][value]))
                elif kind == 'attack':
                    legal = set(b.attack_targets(0, value))
                elif kind == 'power':
                    legal = set(b.targets(0) + b.targets(1, visible=True))
            except (ValueError, IndexError):
                self.selected = None
        for side, y in [(1, 69), (0, h * .68)]:
            p = b.players[side]
            name = CARDS[b.boss]['name'] if side else CLASSES[b.hero]
            tag = f'target:{side}:hero'
            x = w / 2
            if (side, 'hero') in legal:
                c.create_oval(x - 60, y - 60, x + 60, y + 60, fill='#b0df5a', outline='#e5ff99', width=3, tags=tag)
            portrait = self.art.card(b.boss if side else HERO_IDS[b.hero], 96, 108, 'hero')
            c.create_image(x, y, image=portrait, tags=tag)
            c.create_oval(x + 36, y + 7, x + 76, y + 46, fill='#ad3131', outline='#f8da9e', width=3, tags=tag)
            c.create_text(x + 56, y + 26, text=str(p['health']), fill='white', font=(FONT, 14, 'bold'), tags=tag)
            if p['armor']:
                c.create_oval(x - 76, y + 7, x - 36, y + 46, fill='#707a87', outline='#f8da9e', width=2, tags=tag)
                c.create_text(x - 56, y + 26, text=str(p['armor']), fill='white', font=(FONT, 12, 'bold'), tags=tag)
            c.create_rectangle(x - 94, y + 49, x + 94, y + 73, fill='#4d3022', outline='#e0ac62', width=2, tags=tag)
            c.create_text(x, y + 61, text=name, fill='#ffe5ac', font=(FONT, 10, 'bold'), tags=tag)
            weapon = p['weapon']
            if weapon:
                c.create_text(x - 130, y + 36, text=f'⚔ {weapon["attack"]}/{weapon["durability"]}', fill='#f8d494',
                              font=(FONT, 11, 'bold'), tags=tag)
            row_y = h * (.23 if side else .43)
            unit_w = min(111, (w - 235) / 7)
            unit_h = min(93, h * .17)
            start = (w - len(p['board']) * (unit_w + 11) + 11) / 2
            for idx, u in enumerate(p['board']):
                x = start + idx * (unit_w + 11)
                tag = f'target:{side}:{u["uid"]}'
                selected = self.selected == ('attack', u['uid'])
                if selected or (side, u['uid']) in legal:
                    c.create_oval(x - 4, row_y - 4, x + unit_w + 4, row_y + unit_h + 4,
                                  fill='#96bf57' if (side, u['uid']) in legal else '#f1cc62', outline='#f4f3aa', width=2, tags=tag)
                im = self.art.card(u['id'], int(unit_w), int(unit_h), 'board')
                c.create_image(x, row_y, image=im, anchor='nw', tags=tag)
                c.create_text(x + unit_w / 2, row_y + unit_h * .72, text=u['name'],
                              width=unit_w * .88, fill='#f5ead4', font=(FONT, 8, 'bold'), tags=tag)
                keys = [('TAUNT', '嘲'), ('DIVINE_SHIELD', '盾'), ('POISONOUS', '毒'), ('LIFESTEAL', '吸'), ('WINDFURY', '风')]
                icons = ''.join(t for k, t in keys if k in u['keywords'])
                if b.frozen(side, u):
                    icons += ' 冰'
                if b.stealth(side, u):
                    icons += ' 隐'
                for delta, number, color in [(-unit_w * .29, u['attack'], '#365e8a'), (unit_w * .29, u['health'], '#a4312c')]:
                    cx, cy = x + unit_w / 2 + delta, row_y + unit_h - 5
                    c.create_oval(cx - 14, cy - 14, cx + 14, cy + 14, fill=color, outline='#f5dfab', width=2, tags=tag)
                    c.create_text(cx, cy, text=str(number), fill='white', font=(FONT, 10, 'bold'), tags=tag)
                if icons:
                    c.create_text(x + unit_w / 2, row_y - 10, text=icons, fill='#f7da88', font=(FONT, 9, 'bold'), tags=tag)
        hand = b.players[0]['hand']
        card_w = min(100, (w - 210) / max(1, len(hand)) - 5)
        card_h = min(142, h * .245)
        start = (w - len(hand) * (card_w + 7) + 7) / 2
        hand_y = h - card_h - 5
        for idx, cid in enumerate(hand):
            x = start + idx * (card_w + 7)
            tag = f'hand:{idx}'
            selected = self.selected == ('play', idx)
            y = hand_y - (14 if selected else 0)
            if selected:
                c.create_rectangle(x - 2, y - 2, x + card_w + 2, y + card_h + 2,
                                   outline='#dff793', width=4, tags=tag)
            kind = 'spell' if CARDS[cid]['type'] == 'SPELL' else 'hand'
            im = self.art.card(cid, int(card_w), int(card_h), kind)
            c.create_image(x, y, image=im, anchor='nw', tags=tag)
            c.create_oval(x + 1, y + 1, x + 27, y + 27, fill='#24619b' if b.cost(0, cid) <= b.players[0]['mana'] else '#71777c',
                          outline='#e9d39c', width=2, tags=tag)
            c.create_text(x + 14, y + 14, text=str(b.cost(0, cid)), fill='white', font=(FONT, 11, 'bold'), tags=tag)
            c.create_text(x + card_w / 2, y + card_h * .73, text=CARDS[cid]['name'],
                          width=card_w - 10, fill='#3d261a', font=(FONT, 8, 'bold'), tags=tag)
            if CARDS[cid]['type'] == 'MINION':
                c.create_text(x + card_w / 2, y + card_h - 11,
                              text=f'{CARDS[cid].get("attack", 0)} / {CARDS[cid].get("health", 0)}',
                              fill='#3d261a', font=(FONT, 9, 'bold'), tags=tag)
        mana = b.players[0]
        c.create_text(w - 28, h - 56, text=f'{mana["mana"]}/{mana["max_mana"]}', fill='#ffecb7',
                      font=(FONT, 12, 'bold'), anchor='e')
        for i in range(10):
            mx = w - 33 - 18 * (9 - i)
            c.create_oval(mx - 7, h - 36, mx + 7, h - 22,
                          fill='#3d8ec7' if i < mana['mana'] else '#273f53', outline='#c6a870', width=1)
        c.create_text(w - 27, h - 13, text=f'牌库 {len(mana["deck"])}', fill='#f4dfb1', font=(FONT, 9), anchor='e')
        if not b.result:
            end_im = self.art.surface('end-turn.png', 142, 71)
            if end_im:
                c.create_image(w - 78, h * .48, image=end_im, tags='action:endturn')
            c.create_text(w - 78, h * .48, text='结束回合' if b.active == 0 else '首领回合',
                          fill='#543715', font=(FONT, 11, 'bold'), tags='action:endturn')
            c.create_oval(w * .5 + 105, h * .68 - 28, w * .5 + 165, h * .68 + 30,
                          fill='#694476' if not mana['power_used'] else '#55505a', outline='#d7b67c', width=3,
                          tags='action:power')
            c.create_text(w * .5 + 135, h * .68, text='技能', fill='#f5e1be', font=(FONT, 10, 'bold'), tags='action:power')
        c.create_text(26, h - 20, text=b.log[-1] if b.log else '', fill='#f6e1b0',
                      font=(FONT, 9), anchor='w', width=min(w * .35, 400))
        if b.result:
            c.create_rectangle(w / 2 - 190, h * .40, w / 2 + 190, h * .49, fill='#35241a', outline=GOLD, width=4)
            c.create_text(w / 2, h * .445, text={'win': '胜利', 'loss': '败北', 'draw': '平局'}[b.result],
                          fill=GOLD, font=(FONT, 27, 'bold'))

    def board_item(self, x, y):
        c = self.canvas
        for item in reversed(c.find_overlapping(x, y, x, y)):
            for tag in c.gettags(item):
                if tag.startswith(('hand:', 'target:', 'action:')):
                    return tag
        return None

    def board_press(self, event):
        self.drag_from = (self.board_item(event.x, event.y), event.x, event.y)
        self.dragging = False
        self.canvas.delete('tooltip')

    def board_drag(self, event):
        if not self.drag_from or not self.drag_from[0]:
            return
        tag, sx, sy = self.drag_from
        if math.hypot(event.x - sx, event.y - sy) < 10:
            return
        if not tag.startswith(('hand:', 'target:0:')):
            return
        self.dragging = True
        self.canvas.delete('drag-line')
        self.canvas.create_line(sx, sy, event.x, event.y, fill='#d1f487', width=5,
                                arrow='last', smooth=True, tags='drag-line')

    def board_release(self, event):
        if not self.drag_from:
            return
        source, sx, sy = self.drag_from
        self.drag_from = None
        self.canvas.delete('drag-line')
        drop = self.board_item(event.x, event.y)
        if not source:
            return
        if source == 'action:endturn' and not self.dragging:
            self.end_turn()
        elif source == 'action:power' and not self.dragging:
            self.select_power()
        elif source.startswith('hand:'):
            index = int(source.split(':')[1])
            if self.dragging and drop and drop.startswith('target:'):
                _, side, uid = drop.split(':')
                self.action(lambda: self.run.battle.play(0, index, (int(side), 'hero' if uid == 'hero' else int(uid))))
            elif self.dragging and not self.run.battle.target_kind(self.run.battle.players[0]['hand'][index]):
                self.action(lambda: self.run.battle.play(0, index))
            else:
                self.hand_click(index)
        elif source.startswith('target:'):
            _, side, uid = source.split(':')
            target = (int(side), 'hero' if uid == 'hero' else int(uid))
            if self.dragging and drop and drop.startswith('target:') and side == '0':
                _, dest_side, dest_uid = drop.split(':')
                final = (int(dest_side), 'hero' if dest_uid == 'hero' else int(dest_uid))
                self.action(lambda: self.run.battle.attack(0, target[1], final))
            elif not self.dragging:
                self.target_click(target)
        self.dragging = False

    def board_hover(self, event):
        if self.dragging:
            return
        item = self.board_item(event.x, event.y)
        if item == self.hover_item:
            return
        self.hover_item = item
        c = self.canvas
        c.delete('tooltip')
        cid = None
        if item and item.startswith('hand:'):
            index = int(item.split(':')[1])
            if index < len(self.run.battle.players[0]['hand']):
                cid = self.run.battle.players[0]['hand'][index]
        elif item and item.startswith('target:'):
            _, side, uid = item.split(':')
            if uid != 'hero':
                try:
                    cid = self.run.battle.get((int(side), int(uid)))['id']
                except ValueError:
                    pass
        if cid:
            w, h = c.winfo_width(), c.winfo_height()
            x = min(event.x + 24, w - 305)
            y = max(14, min(event.y - 165, h - 215))
            c.create_rectangle(x, y, x + 290, y + 205, fill='#e7d2a8', outline='#7f512b', width=3, tags='tooltip')
            kind = 'spell' if CARDS[cid]['type'] == 'SPELL' else 'hand'
            preview = self.art.card(cid, 122, 180, kind)
            c.create_image(x + 12, y + 13, image=preview, anchor='nw', tags='tooltip')
            c.create_text(x + 145, y + 20, text=CARDS[cid]['name'], fill='#3e291b',
                          font=(FONT, 12, 'bold'), width=133, anchor='nw', tags='tooltip')
            c.create_text(x + 145, y + 70, text=text(cid) or '无额外效果',
                          fill='#473224', font=(FONT, 9), width=133, anchor='nw', tags='tooltip')
            c.create_text(x + 145, y + 181, text=support_label(cid), fill='#745738',
                          font=(FONT, 8), width=133, anchor='nw', tags='tooltip')
            c.tag_raise('tooltip')

    def board_right_click(self, event):
        item = self.board_item(event.x, event.y)
        if item and item.startswith('hand:'):
            index = int(item.split(':')[1])
            self.show_card(self.run.battle.players[0]['hand'][index])
        elif item and item.startswith('target:'):
            _, side, uid = item.split(':')
            if uid != 'hero':
                self.show_card(self.run.battle.get((int(side), int(uid)))['id'])

    def hand_click(self, idx):
        b = self.run.battle
        if b.active != 0 or b.result:
            return
        cid = b.players[0]['hand'][idx]
        if b.target_kind(cid) and (b.legal_spell_targets(0, cid) or CARDS[cid]['type'] != 'MINION'):
            self.selected = ('play', idx)
            self.hint.config(text=f'已选择 {CARDS[cid]["name"]}：点击目标，Esc 取消。')
            self.draw_board()
        else:
            self.action(lambda: b.play(0, idx))

    def target_click(self, target):
        b = self.run.battle
        if b.active != 0 or b.result:
            return
        if self.selected:
            kind, value = self.selected
            if kind == 'play':
                self.action(lambda: b.play(0, value, target))
            elif kind == 'attack':
                self.action(lambda: b.attack(0, value, target))
            elif kind == 'power':
                self.action(lambda: b.hero_power(0, target))
        elif target[0] == 0:
            self.selected = ('attack', target[1])
            self.hint.config(text='已选择攻击者：点击敌方随从或首领。')
            self.draw_board()

    def select_power(self):
        b = self.run.battle
        if b.hero in ('MAGE', 'PRIEST'):
            self.selected = ('power', None)
            self.hint.config(text='已选择英雄技能：点击一个目标。')
        elif b.hero == 'SHAMAN' and 'LOOTA_802' in b.players[0]['passives']:
            win = tk.Toplevel(self)
            win.title('选择图腾')
            win.configure(bg=BG)
            for cid in ['CS2_050', 'CS2_051', 'CS2_052', 'NEW1_009']:
                def pick(i=cid):
                    win.destroy()
                    self.action(lambda: b.hero_power(0, i))
                button(win, CARDS[cid]['name'], pick).pack(fill='x', padx=20, pady=5)
        else:
            self.action(lambda: b.hero_power())

    def end_turn(self):
        if self.run.battle.active == 0:
            self.action(self.run.battle.end_turn)

    def ai(self):
        self.ai_pending = False
        if self.run.phase == 'battle' and self.run.battle.active == 1 and not self.run.battle.result:
            self.action(self.run.battle.ai_turn)

    def cancel(self):
        self.selected = None
        if self.run.phase == 'battle':
            self.hint.config(text='已取消选择。点击手牌或我方随从继续。')
            self.draw_board()

    def show_card(self, cid):
        messagebox.showinfo(CARDS[cid]['name'], text(cid) + '\n\n' + support_label(cid) + '\n' + cid, parent=self)

    def new(self):
        win = tk.Toplevel(self)
        win.title('选择英雄')
        win.configure(bg=BG)
        label(win, '选择你的英雄', 22, GOLD, BG, True).pack(padx=35, pady=25)
        label(win, '各职业使用10张试制起始牌。\n自由选牌开放所有职业与全部版本。', 11, MUTED, BG).pack(padx=30)
        grid = tk.Frame(win, bg=BG)
        grid.pack(padx=30, pady=25)
        for idx, hero in enumerate(HEROES):
            def choose(h=hero):
                win.destroy()
                self.action(lambda: setattr(self, 'run', Run(h)))
            button(grid, CLASSES[hero], choose, idx == 0, width=10).grid(row=idx // 3, column=idx % 3, padx=5, pady=5)

    def undo(self):
        if not self.history:
            self.status.set('没有可以撤销的操作。')
            return
        self.run = Run.restore(self.history.pop())
        self.autosave()
        self.render()

    def save(self):
        path = filedialog.asksaveasfilename(parent=self, title='保存冒险', defaultextension='.json',
                                           initialdir=ROOT / 'data', initialfile='地下城冒险.json', filetypes=[('冒险存档', '*.json')])
        if path:
            try:
                self.run.save(path)
                self.status.set(f'已保存：{path}')
            except OSError as exc:
                messagebox.showerror('保存失败', str(exc), parent=self)

    def load(self):
        path = filedialog.askopenfilename(parent=self, title='载入冒险', initialdir=ROOT / 'data', filetypes=[('冒险存档', '*.json')])
        if path:
            try:
                loaded = Run.load(path)
            except (OSError, ValueError) as exc:
                messagebox.showerror('无法载入', str(exc), parent=self)
                return
            self.action(lambda: setattr(self, 'run', loaded))

    def about(self):
        pending = '、'.join(CARDS[i]['name'] for i in TREASURES if not supported(i))
        messagebox.showinfo('当前复刻进度',
            f'这是独立离线试制版，尚非完整原版复刻。\n\n'
            f'自由选择：本机 {len(COLLECTIBLE):,} 条可收集卡牌定义，44项宝藏（含特殊奖励及合成部件）。\n'
            f'可执行：{sum(supported(i) for i in COLLECTIBLE)} 条可收集卡牌定义、{sum(supported(i) for i in TREASURES)} 项宝藏。\n'
            f'待接入宝藏：{pending}。\n\n'
            '16个首领身份与技能组成8关试制路线；首领牌组、初始牌组、匹配权重、完整剧情与动画尚未还原。\n'
            '数值来自本机251952快照，未回滚至2017版。可选择跨职业、重复卡牌和提前编辑套牌。\n'
            '未实现卡牌可选择和存档，进入对战前会提示替换。', parent=self)

    def close(self):
        if self.dirty:
            self.autosave()
        self.destroy()


def main():
    App().mainloop()


if __name__ == '__main__':
    main()
