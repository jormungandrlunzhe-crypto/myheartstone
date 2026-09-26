"""Small runtime compositor for client art, frames and board textures.

The exported textures stay unmodified; all fitting and masking is only for the
current Tk canvas size. Fallbacks keep the UI usable when a portrait is absent.
"""
import json
from pathlib import Path
from PIL import Image, ImageTk, ImageOps, ImageDraw, ImageEnhance
from .catalog import ROOT

UI = ROOT / 'assets/dungeon/ui'
TAVERN = ROOT / 'assets/tavern-skin'


class Art:
    def __init__(self, master):
        self.master = master
        self.cache = {}
        self.sources = {}
        try:
            self.cards = json.loads((ROOT / 'assets/dungeon/card-art.json').read_text(encoding='utf-8'))['cards']
        except (OSError, ValueError):
            self.cards = {}

    def source(self, path):
        if path not in self.sources:
            try:
                with Image.open(path) as im:
                    self.sources[path] = im.convert('RGBA')
            except OSError:
                self.sources[path] = None
        return self.sources[path]

    def photo(self, key, image):
        if key not in self.cache:
            self.cache[key] = ImageTk.PhotoImage(image, master=self.master) if image else None
        return self.cache[key]

    def get(self, cid, width, height):
        key = ('portrait', cid, width, height)
        rec = self.cards.get(cid)
        path = ROOT / 'assets/dungeon' / rec['path'] if rec else None
        src = self.source(path) if path else None
        return self.photo(key, ImageOps.fit(src, (width, height), method=Image.Resampling.LANCZOS) if src else None)

    def surface(self, name, width, height, *, crop=None, dim=1.0):
        key = ('surface', name, width, height, crop, dim)
        path = (UI / name) if (UI / name).is_file() else (TAVERN / name)
        src = self.source(path)
        if src is None:
            return None
        if crop:
            src = src.crop(crop)
        image = ImageOps.fit(src, (max(1, width), max(1, height)), method=Image.Resampling.LANCZOS)
        if dim != 1:
            image = ImageEnhance.Brightness(image).enhance(dim)
        return self.photo(key, image)

    def card(self, cid, width, height, kind='hand'):
        key = ('card', cid, width, height, kind)
        if key in self.cache:
            return self.cache[key]
        rec = self.cards.get(cid)
        src = self.source(ROOT / 'assets/dungeon' / rec['path']) if rec else None
        if src is None and cid == 'HERO_08':
            src = self.source(UI / 'Jaina.png')
        canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        if kind == 'board':
            box = (int(width * .16), int(height * .10), int(width * .84), int(height * .78))
            frame_name = 'minion.png'
        elif kind == 'hero':
            box = (int(width * .13), int(height * .13), int(width * .87), int(height * .83))
            frame_name = 'hero-frame.png'
        else:
            box = (int(width * .20), int(height * .07), int(width * .81), int(height * .58))
            frame_name = 'spell.png' if kind == 'spell' else 'hand-minion.png'
        x1, y1, x2, y2 = box
        if src is not None:
            portrait = ImageOps.fit(src, (x2-x1, y2-y1), method=Image.Resampling.LANCZOS)
            mask = Image.new('L', portrait.size)
            draw = ImageDraw.Draw(mask)
            draw.ellipse((1, 1, portrait.width-1, portrait.height-1), fill=255)
            canvas.paste(portrait, (x1, y1), mask)
        else:
            draw = ImageDraw.Draw(canvas)
            draw.ellipse(box, fill='#5e4931', outline='#e1c280', width=2)
        frame = self.source(TAVERN / frame_name)
        if frame:
            frame = frame.resize((width, height), Image.Resampling.LANCZOS)
            canvas.alpha_composite(frame)
        return self.photo(key, canvas)


HERO_IDS = {
    'MAGE': 'HERO_08', 'HUNTER': 'HERO_05', 'PALADIN': 'HERO_04',
    'PRIEST': 'HERO_09', 'ROGUE': 'HERO_03', 'SHAMAN': 'HERO_02',
    'WARLOCK': 'HERO_07', 'WARRIOR': 'HERO_01', 'DRUID': 'HERO_06',
}
