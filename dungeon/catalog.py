"""Read client snapshot without importing or changing the tavern game."""
from pathlib import Path
import html
import json
import re

ROOT = Path(__file__).resolve().parents[1]
CARDS = {c['id']: c for c in json.loads((ROOT / 'cards.251952.zhCN.json').read_text(encoding='utf-8'))}
CLASSES = {'MAGE': '法师', 'HUNTER': '猎人', 'PALADIN': '圣骑士', 'PRIEST': '牧师',
           'ROGUE': '潜行者', 'SHAMAN': '萨满祭司', 'WARLOCK': '术士', 'WARRIOR': '战士',
           'DRUID': '德鲁伊', 'DEMONHUNTER': '恶魔猎手', 'DEATHKNIGHT': '死亡骑士', 'NEUTRAL': '中立'}
HEROES = list(CLASSES)[:9]
OLD_SETS = {'LEGACY', 'EXPERT1', 'NAXX', 'GVG', 'BRM', 'TGT', 'LOE', 'OG', 'KARA', 'GANGS', 'UNGORO', 'ICECROWN', 'LOOTAPALOOZA'}
COLLECTIBLE = [cid for cid, c in CARDS.items() if c.get('collectible') and c.get('type') in
               ('MINION', 'SPELL', 'WEAPON', 'HERO', 'LOCATION') and c.get('set') not in ('BATTLEGROUNDS', 'LETTUCE', 'HERO_SKINS')]
# Include special treasure rewards and Quel'Delar parts, not enchantments or its internal crafting spell.
TREASURES = [cid for cid, c in CARDS.items() if re.fullmatch(r'LOOTA_8\d\d[ab]?', cid)
             and c['type'] in ('SPELL', 'MINION', 'WEAPON')]
BOSSES = [cid for cid, c in CARDS.items() if cid.startswith('LOOTA_BOSS_') and c['type'] == 'HERO']


def text(cid):
    return html.unescape(re.sub(r'<[^>]+>', '', CARDS[cid].get('text', ''))).replace('$', '').replace('#', '').replace('\n', ' ')


def passive(cid):
    return 'DUNGEON_PASSIVE_BUFF' in CARDS[cid].get('mechanics', [])


def search(query='', kind='cards', hero='ALL', era='ALL'):
    pool = TREASURES if kind == 'treasures' else COLLECTIBLE
    words = query.casefold().split()
    return sorted((cid for cid in pool if (hero == 'ALL' or CARDS[cid].get('cardClass') == hero)
                   and (era == 'ALL' or CARDS[cid].get('set') in OLD_SETS)
                   and all(w in (CARDS[cid]['name'] + ' ' + cid + ' ' + text(cid)).casefold() for w in words)),
                  key=lambda cid: (not passive(cid), CARDS[cid].get('cost', 0), CARDS[cid]['name'], cid))
