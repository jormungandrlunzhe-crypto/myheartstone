"""Adventure state machine and atomic, validated JSON saves."""
import copy
import json
import os
import random
import secrets
import tempfile
from pathlib import Path
from .catalog import CARDS, COLLECTIBLE, TREASURES, HEROES, passive
from .battle import Battle, starter, supported

POOLS = [[18, 44, 45], [5, 9, 10, 11, 12, 40, 42], [39, 43, 46], [28, 30], [34]]


class Run:
    def __init__(self, hero='MAGE', seed=None):
        if hero not in HEROES:
            raise ValueError('请选择原版九职业之一。')
        self.seed = secrets.randbits(48) if seed is None else seed
        self.hero = hero
        self.stage = 1
        self.phase = 'camp'
        self.deck = starter(hero)
        self.treasures = []
        self.reward_cards = []
        self.reward_treasure = None
        self.battle = None
        rng = random.Random(self.seed)
        middle = rng.sample(POOLS[1], 3) + rng.sample(POOLS[2], 2) + [rng.choice(POOLS[3])]
        self.route = [f'LOOTA_BOSS_{n:02d}h' for n in [rng.choice(POOLS[0]), *middle, 34]]

    @property
    def needs_treasure(self):
        return self.stage in (1, 3, 5, 7)

    def choose_card(self, cid):
        if self.phase != 'reward' or cid not in COLLECTIBLE:
            raise ValueError('只能在战后选牌时选择可收集卡牌。')
        if len(self.reward_cards) >= 3:
            raise ValueError('本次奖励为3张牌；请先移除一张再更换。')
        self.reward_cards.append(cid)

    def choose_treasure(self, cid):
        if self.phase != 'reward' or not self.needs_treasure or cid not in TREASURES:
            raise ValueError('当前没有宝藏奖励，或所选卡牌不是本冒险宝藏。')
        self.reward_treasure = cid

    def confirm_reward(self):
        if self.phase != 'reward' or len(self.reward_cards) != 3 or (self.needs_treasure and not self.reward_treasure):
            raise ValueError('请选择3张卡牌，并完成本关的宝藏选择。')
        self.deck.extend(self.reward_cards)
        if self.reward_treasure:
            cid = self.reward_treasure
            if passive(cid):
                self.treasures.append(cid)
            else:
                self.deck.append(cid)
        # Combining the two components replaces both with the completed weapon.
        if 'LOOTA_842a' in self.deck and 'LOOTA_842b' in self.deck:
            self.deck.remove('LOOTA_842a')
            self.deck.remove('LOOTA_842b')
            self.deck.append('LOOTA_842')
        self.reward_cards = []
        self.reward_treasure = None
        self.stage += 1
        self.phase = 'camp'
        self.battle = None

    def unavailable(self):
        return list(dict.fromkeys(i for i in self.deck + self.treasures if not supported(i)))

    def start_battle(self):
        if self.phase != 'camp':
            raise ValueError('请先完成当前对战或奖励选择。')
        missing = self.unavailable()
        if missing:
            names = '、'.join(CARDS[i]['name'] for i in missing[:8])
            raise ValueError(f'这些卡牌可以自由收藏，但效果尚未接入：{names}。请在营地替换后再对战；套牌可以照常保存。')
        self.battle = Battle(self.deck, self.hero, self.treasures, self.route[self.stage - 1], self.stage,
                             self.seed + self.stage * 1009)
        self.phase = 'battle'

    def finish_battle(self):
        if self.phase != 'battle' or not self.battle.result:
            raise ValueError('对战尚未结束。')
        self.deck.extend(self.battle.permanent)
        self.phase = ('complete' if self.stage == 8 else 'reward') if self.battle.result == 'win' else 'defeat'

    def edit_deck(self, index, cid=None):
        if self.phase != 'camp':
            raise ValueError('请在营地编辑套牌。')
        if cid is not None and cid not in COLLECTIBLE + TREASURES:
            raise ValueError('卡牌不在本地目录中。')
        if index is None:
            if cid is None or passive(cid):
                raise ValueError('被动宝藏请从宝藏页加入。')
            self.deck.append(cid)
        elif cid is None:
            if len(self.deck) <= 1:
                raise ValueError('至少保留一张牌。')
            self.deck.pop(index)
        else:
            if passive(cid):
                raise ValueError('被动宝藏不能放入牌库。')
            self.deck[index] = cid

    def state(self):
        return {'version': 1, 'source_build': '251952', **copy.deepcopy({k: v for k, v in self.__dict__.items() if k != 'battle'}),
                'battle': self.battle.state() if self.battle else None}

    @classmethod
    def restore(cls, d):
        try:
            if not isinstance(d, dict) or d.get('version') != 1 or d.get('source_build') != '251952':
                raise ValueError('不支持的存档版本。')
            if d['hero'] not in HEROES or type(d['stage']) is not int or not 1 <= d['stage'] <= 8:
                raise ValueError('英雄或关卡无效。')
            if d['phase'] not in ('camp', 'battle', 'reward', 'complete', 'defeat') or type(d['seed']) is not int:
                raise ValueError('冒险状态无效。')
            for key in ('deck', 'treasures', 'reward_cards', 'route'):
                if not isinstance(d[key], list) or len(d[key]) > 10000 or any(not isinstance(i, str) or i not in CARDS for i in d[key]):
                    raise ValueError('存档含有未知卡牌。')
            if not d['deck'] or any(not passive(i) or i not in TREASURES for i in d['treasures']):
                raise ValueError('套牌或被动宝藏无效。')
            if len(d['reward_cards']) > 3 or any(i not in COLLECTIBLE for i in d['reward_cards']):
                raise ValueError('奖励卡牌无效。')
            if d['reward_treasure'] is not None and d['reward_treasure'] not in TREASURES:
                raise ValueError('奖励宝藏无效。')
            allowed_bosses = {f'LOOTA_BOSS_{n:02d}h' for pool in POOLS for n in pool}
            if len(d['route']) != 8 or any(i not in allowed_bosses for i in d['route']):
                raise ValueError('首领路线无效。')
            if d['phase'] == 'battle' and not d['battle']:
                raise ValueError('缺少对战状态。')
            obj = cls(d['hero'], d['seed'])
            for key in ('stage', 'phase', 'deck', 'treasures', 'reward_cards', 'reward_treasure', 'route'):
                setattr(obj, key, copy.deepcopy(d[key]))
            if d['battle']:
                b = d['battle']
                if b['active'] not in (0, 1) or b['result'] not in (None, 'win', 'loss', 'draw') or len(b['players']) != 2:
                    raise ValueError('对战状态无效。')
                if b['hero'] != obj.hero or b['stage'] != obj.stage or b['boss'] != obj.route[obj.stage - 1]:
                    raise ValueError('对战与冒险记录不匹配。')
                for p in b['players']:
                    if len(p['hand']) > 10 or len(p['board']) > 7:
                        raise ValueError('手牌或战场超过容量。')
                    if any(i not in CARDS for i in p['hand'] + p['deck'] + p['passives']):
                        raise ValueError('对战含有未知卡牌。')
                    for u in p['board']:
                        if u['id'] not in CARDS or type(u['uid']) is not int or type(u['health']) is not int:
                            raise ValueError('随从数据无效。')
                    for key in ('health', 'max_health', 'mana', 'max_mana', 'armor', 'turns', 'fatigue'):
                        if type(p[key]) is not int or abs(p[key]) > 10000000:
                            raise ValueError('对战数值无效。')
                obj.battle = Battle.restore(b)
            return obj
        except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
            raise ValueError('存档内容不完整或格式错误。') from exc

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(self.state(), ensure_ascii=False, indent=2)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                             prefix=path.name + '.', suffix='.tmp', delete=False) as f:
                temp = f.name
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, path)
        finally:
            if temp and os.path.exists(temp):
                os.unlink(temp)

    @classmethod
    def load(cls, path):
        if Path(path).stat().st_size > 10_000_000:
            raise ValueError('存档过大。')
        return cls.restore(json.loads(Path(path).read_text(encoding='utf-8')))
