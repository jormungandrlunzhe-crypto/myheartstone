"""Small explicit turn-based rules engine. Unknown text is never silently executed."""
import copy
import random
import re
from .catalog import CARDS, COLLECTIBLE, text, passive

KEYWORDS = {'TAUNT', 'DIVINE_SHIELD', 'CHARGE', 'RUSH', 'WINDFURY', 'STEALTH', 'POISONOUS', 'LIFESTEAL'}
KEYWORD_WORDS = r'嘲讽|圣盾|冲锋|突袭|风怒|潜行|剧毒|吸血'
PASSIVES = {'LOOTA_' + str(n) for n in (800, 801, 802, 803, 804, 818, 824, 825, 828, 831, 832, 845, 846)}
ACTIVE = {'LOOTA_' + str(n) for n in (805, 806, 811, 812, 813, 821, 822, 823, 826, 827, 829, 830, 834, 835, 836, 837, 838, 839, 840, 842, 843, 847)} | {'LOOTA_842a', 'LOOTA_842b'}
SPECIAL = {'CS2_024', 'CS2_033', 'CS2_022', 'EX1_066', 'CS2_087', 'CS2_009',
           'GAME_005', 'EX1_277', 'EX1_539', 'EX1_246', 'EX1_169', 'CS2_105', 'GVG_110t', 'NEW1_009', 'CS2_052'}


def descriptor(cid):
    c = CARDS[cid]
    t = re.sub(r'\s+', '', text(cid))
    for pattern, kind in (
        (r'(?:对一个角色)?造成(\d+)点伤害。', 'damage'),
        (r'对一个随从造成(\d+)点伤害。', 'minion_damage'),
        (r'对所有敌方随从造成(\d+)点伤害。', 'aoe'),
        (r'为一个角色恢复(\d+)点生命值。', 'heal'),
        (r'为你的英雄恢复(\d+)点生命值。', 'self_heal'),
        (r'使一个随从获得\+(\d+)/\+(\d+)。', 'buff'),
        (r'消灭一个敌方随从。', 'destroy'),
    ):
        m = re.fullmatch(pattern, t)
        if m and c['type'] == 'SPELL':
            return kind, [int(n) for n in m.groups()]
    draws = {'一': 1, '两': 2, '二': 2, '三': 3, '四': 4}
    m = re.fullmatch(r'(战吼：)?抽([一两二三四1234])张牌。', t)
    if m and (c['type'] == 'SPELL' or c['type'] == 'MINION' and m[1]):
        return 'draw', [draws[m[2]] if m[2] in draws else int(m[2])]
    m = re.fullmatch(r'战吼：造成(\d+)点伤害。', t)
    if m and c['type'] == 'MINION':
        return 'damage', [int(m[1])]
    m = re.fullmatch(r'战吼：使一个友方随从获得\+(\d+)/\+(\d+)。', t)
    if m and c['type'] == 'MINION':
        return 'friendly_buff', [int(m[1]), int(m[2])]
    if c.get('runeCost') or c.get('runes') or c.get('modular') or 'COSTS_HEALTH' in c.get('mechanics', []):
        return None
    if c['type'] == 'MINION' and not re.sub(KEYWORD_WORDS + r'|[，。、\s]', '', t) and set(c.get('mechanics', [])) <= KEYWORDS:
        return 'body', []
    if c['type'] == 'WEAPON' and not t:
        return 'weapon', []
    return None


def supported(cid):
    return cid in PASSIVES | ACTIVE | SPECIAL or descriptor(cid) is not None


def support_label(cid):
    return '可对战' if supported(cid) else '可收藏 · 效果待接入'


STARTERS = {
    'MAGE': ['CS2_024', 'CS2_029', 'CS2_023', 'CS2_033'],
    'HUNTER': ['EX1_539', 'CS2_084', 'CS2_084', 'CS2_171'],
    'PALADIN': ['CS2_092', 'CS2_093', 'CS2_087', 'CS2_091'],
    'PRIEST': ['CS1_130', 'CS2_004', 'CS2_004', 'CS2_009'],
    'ROGUE': ['CS2_072', 'CS2_076', 'EX1_581', 'CS2_072'],
    'SHAMAN': ['CS2_037', 'CS2_038', 'EX1_246', 'CS2_053'],
    'WARLOCK': ['CS2_062', 'CS2_061', 'CS2_062', 'CS2_061'],
    'WARRIOR': ['CS2_106', 'EX1_400', 'CS2_105', 'CS2_106'],
    'DRUID': ['CS2_008', 'CS2_009', 'EX1_169', 'CS2_008'],
}


def starter(hero):
    # These are explicitly trial decks, not a claim about the historical starter lists.
    cards = ['CS2_120', 'CS2_120', 'CS2_182', 'CS2_179', 'CS2_171', 'EX1_015']
    return cards + [cid if cid in CARDS and supported(cid) else 'CS2_182' for cid in STARTERS[hero]]


class Battle:
    def __init__(self, deck, hero, treasures, boss, stage, seed=1):
        self.rng = random.Random(seed)
        self.stage = stage
        self.hero = hero
        self.boss = boss
        self.active = 0
        self.turn = 1
        self.serial = 0
        self.result = None
        self.log = []
        self.permanent = []
        self.extra_turns = [0, 0]
        self.players = []
        health = min(40, 15 + stage * 5) * 2 ** treasures.count('LOOTA_800')
        # Enemy decks are trial decks. Hero power data and names come from the local snapshot.
        enemy_deck = ['CS2_171', 'CS2_120', 'CS2_179', 'CS2_182', 'CS2_200', 'CS2_201', 'EX1_015', 'CS2_029'] * 3
        for i, ids in enumerate((deck, enemy_deck)):
            cards = list(ids)
            self.rng.shuffle(cards)
            hp = health if i == 0 else CARDS[boss].get('health', 30)
            self.players.append(dict(health=hp, max_health=hp, armor=0, mana=0, max_mana=0,
                deck=cards, hand=[], board=[], passives=list(treasures) if i == 0 else [],
                weapon=None, fatigue=0, power_used=False, attacks=0, bonus_attack=0,
                frozen_until=-1, turns=0, haste=False))
        self.players[0]['max_mana'] = treasures.count('LOOTA_801')
        self.draw(0, 3 + 2 * treasures.count('LOOTA_804'))
        self.draw(1, 4)
        self.begin_turn(0)
        self.note('试制首领牌组；真实伤害结算。全部卡牌数值来自当前本机快照。')

    def note(self, s):
        self.log.append(s)
        self.log = self.log[-300:]

    def state(self):
        d = copy.deepcopy({k: v for k, v in self.__dict__.items() if k != 'rng'})
        d['rng'] = self.rng.getstate()
        return d

    @classmethod
    def restore(cls, data):
        obj = cls.__new__(cls)
        obj.__dict__.update(copy.deepcopy({k: v for k, v in data.items() if k != 'rng'}))
        def tup(v):
            return tuple(tup(x) for x in v) if isinstance(v, (tuple, list)) else v
        obj.rng = random.Random()
        obj.rng.setstate(tup(data['rng']))
        return obj

    def add_hand(self, side, cid):
        if len(self.players[side]['hand']) < 10:
            self.players[side]['hand'].append(cid)
        else:
            self.note(f'手牌已满：{CARDS[cid]["name"]}被烧毁。')

    def draw(self, side, count=1):
        p = self.players[side]
        for _ in range(count):
            if p['deck']:
                self.add_hand(side, p['deck'].pop())
            else:
                p['fatigue'] += 1
                self.damage((side, 'hero'), p['fatigue'])
                self.note(f'{"你" if side == 0 else "首领"}受到{p["fatigue"]}点疲劳伤害。')
                self.check_result()
                if self.result:
                    break
        self.check_result()

    def unit(self, side, cid):
        c = CARDS[cid]
        self.serial += 1
        bonus = self.players[side]['passives'].count('LOOTA_828')
        growth = self.stage - 1 if cid == 'LOOTA_829' else 0
        return dict(uid=self.serial, id=cid, name=c['name'], attack=c.get('attack', 0) + bonus + growth,
                    health=c.get('health', 1) + bonus + growth, max_health=c.get('health', 1) + bonus + growth,
                    keywords=list(c.get('mechanics', [])), attacks=0, sleeping=True, frozen_until=-1,
                    silenced=False, flag=bonus)

    def summon(self, side, cid):
        if len(self.players[side]['board']) >= 7:
            return None
        u = self.unit(side, cid)
        self.players[side]['board'].append(u)
        return u

    def get(self, target):
        side, uid = target
        if side not in (0, 1):
            raise ValueError('目标无效。')
        if uid == 'hero':
            return self.players[side]
        for u in self.players[side]['board']:
            if u['uid'] == uid:
                return u
        raise ValueError('目标已经离场。')

    def targets(self, side, include_hero=True, visible=False):
        result = [(side, u['uid']) for u in self.players[side]['board'] if not visible or not self.stealth(side, u)]
        if include_hero:
            result.append((side, 'hero'))
        return result

    def stealth(self, side, u):
        return 'STEALTH' in u['keywords'] or 'LOOTA_832' in self.players[side]['passives']

    def spell_power(self, side):
        return 3 * self.players[side]['passives'].count('LOOTA_825') + sum(
            u['id'] == 'CS2_052' and not u['silenced'] for u in self.players[side]['board'])

    def cost(self, side, cid):
        c, p = CARDS[cid], self.players[side]
        n = c.get('cost', 0)
        if c['type'] == 'SPELL':
            n -= p['passives'].count('LOOTA_824')
        if c['type'] == 'MINION':
            if 'LOOTA_803' in p['passives'] and n >= 5:
                n = 5
            n += self.players[1 - side]['passives'].count('LOOTA_831')
            if p['haste']:
                n = 0
        if c['type'] == 'WEAPON' and 'LOOTA_818' in p['passives']:
            n = 1
        if cid == 'LOOTA_830':
            n -= self.stage - 1
        return max(0, n)

    def damage(self, target, amount, source=None):
        u = self.get(target)
        side, uid = target
        amount = max(0, amount)
        if not amount:
            return 0
        if uid != 'hero' and 'DIVINE_SHIELD' in u['keywords']:
            u['keywords'].remove('DIVINE_SHIELD')
            return 0
        dealt = amount
        if uid == 'hero':
            blocked = min(u['armor'], amount)
            u['armor'] -= blocked
            amount -= blocked
        u['health'] -= amount
        if source:
            if uid != 'hero' and 'POISONOUS' in source.get('keywords', []):
                u['health'] = 0
            if source.get('id') in ('CS2_033', 'LOOTA_826') and not source.get('silenced'):
                self.freeze(target)
        return dealt

    def heal(self, target, n):
        u = self.get(target)
        u['health'] = min(u['max_health'], u['health'] + n)

    def freeze(self, target):
        p, u = self.players[target[0]], self.get(target)
        u['frozen_until'] = p['turns'] + int(self.active != target[0] or u['attacks'] > 0)

    def frozen(self, side, u):
        return u['frozen_until'] >= self.players[side]['turns']

    def buff(self, u, attack, health):
        u['attack'] = max(0, u['attack'] + attack)
        u['health'] += health
        u['max_health'] += health

    def settle(self):
        # Remove simultaneous deaths first, then resolve their deathrattles in board order.
        for _ in range(100):
            dead = [(i, u) for i, p in enumerate(self.players) for u in p['board'] if u['health'] <= 0]
            if not dead:
                break
            for side, u in dead:
                self.players[side]['board'].remove(u)
            for side, u in dead:
                if u['silenced']:
                    continue
                repeat = 2 ** self.players[side]['passives'].count('LOOTA_845')
                for _ in range(min(repeat, 16)):
                    if u['id'] == 'LOOTA_840':
                        self.summon(side, u['id'])
                    elif u['id'] == 'GVG_110t':
                        self.damage(self.rng.choice(self.targets(1 - side)), self.rng.randint(1, 4))
        self.check_result()

    def check_result(self):
        a, b = [p['health'] <= 0 for p in self.players]
        if a or b:
            self.result = 'draw' if a and b else 'loss' if a else 'win'

    def begin_turn(self, side):
        self.active = side
        p = self.players[side]
        p['turns'] += 1
        p['max_mana'] = min(10, p['max_mana'] + 1)
        p['mana'] = p['max_mana']
        p['power_used'] = False
        p['attacks'] = 0
        p['bonus_attack'] = 0
        p['haste'] = False
        for u in p['board']:
            u['sleeping'] = False
            u['attacks'] = 0
        self.draw(side)

    def end_turn(self):
        if self.result:
            raise ValueError('本场对战已经结束。')
        side = self.active
        p = self.players[side]
        for u in p['board']:
            if u['id'] == 'NEW1_009' and not u['silenced']:
                for t in self.targets(side, False):
                    self.heal(t, 1)
        p['bonus_attack'] = 0
        p['haste'] = False
        if self.extra_turns[side]:
            self.extra_turns[side] -= 1
            nxt = side
        else:
            nxt = 1 - side
        self.turn += 1
        self.begin_turn(nxt)

    def require_turn(self, side):
        if self.result or self.active != side:
            raise ValueError('现在不能执行此操作。')

    def target_kind(self, cid):
        if cid in ('CS2_024', 'EX1_539'):
            return 'character'
        if cid in ('LOOTA_805',):
            return 'enemy_minion'
        if cid in ('LOOTA_813', 'LOOTA_847', 'LOOTA_842b', 'CS2_022', 'EX1_246', 'CS2_087', 'CS2_009'):
            return 'minion'
        desc = descriptor(cid)
        if desc:
            return {'damage': 'character', 'minion_damage': 'minion', 'heal': 'character',
                    'buff': 'minion', 'friendly_buff': 'friendly_minion', 'destroy': 'enemy_minion'}.get(desc[0])
        return None

    def legal_spell_targets(self, side, cid):
        kind = self.target_kind(cid)
        if not kind:
            return []
        result = self.targets(side, kind == 'character') + self.targets(1 - side, kind == 'character', visible=True)
        if kind == 'friendly_minion':
            result = [t for t in result if t[0] == side]
        if kind == 'enemy_minion':
            result = [t for t in result if t[0] != side]
        return result

    def play(self, side, index, target=None):
        self.require_turn(side)
        p = self.players[side]
        if not 0 <= index < len(p['hand']):
            raise ValueError('手牌位置无效。')
        cid = p['hand'][index]
        if not supported(cid):
            raise ValueError('这张牌的效果尚未接入；不会扣除法力或消耗卡牌。')
        c = CARDS[cid]
        n = self.cost(side, cid)
        if p['mana'] < n:
            raise ValueError('法力值不足。')
        if c['type'] == 'MINION' and len(p['board']) >= 7:
            raise ValueError('战场已满，最多7个随从。')
        legal = self.legal_spell_targets(side, cid)
        if self.target_kind(cid) and target not in legal:
            if c['type'] != 'MINION' or legal:
                raise ValueError('请先选择一个有效目标。')
        if cid == 'LOOTA_805' and len(p['board']) >= 7:
            raise ValueError('战场已满，无法夺取随从。')
        p['mana'] -= n
        p['hand'].pop(index)
        self.note(f'{"你" if side == 0 else "首领"}使用了{c["name"]}。')
        if c['type'] == 'WEAPON':
            p['weapon'] = dict(id=cid, attack=c.get('attack', 0), durability=c.get('durability') or c.get('health', 1),
                               keywords=list(c.get('mechanics', [])))
        elif c['type'] == 'MINION':
            self.summon(side, cid)
            if 'BATTLECRY' in c.get('mechanics', []):
                for _ in range(min(16, 2 ** p['passives'].count('LOOTA_846'))):
                    # A repeated battlecry can lose its target after the first resolution.
                    if target and target not in self.targets(target[0]):
                        break
                    self.effect(side, cid, target, spell=False)
                    self.settle()
        else:
            self.effect(side, cid, target)
        self.settle()

    def effect(self, side, cid, target, spell=True):
        p, other = self.players[side], self.players[1 - side]
        power = self.spell_power(side) if spell else 0
        desc = descriptor(cid)
        if desc:
            kind, args = desc
            if kind in ('damage', 'minion_damage') and target:
                self.damage(target, args[0] + power)
            elif kind == 'aoe':
                for t in self.targets(1 - side, False):
                    self.damage(t, args[0] + power)
            elif kind == 'heal':
                self.heal(target, args[0])
            elif kind == 'self_heal':
                self.heal((side, 'hero'), args[0])
            elif kind in ('buff', 'friendly_buff') and target:
                self.buff(self.get(target), *args)
            elif kind == 'draw':
                self.draw(side, args[0])
            elif kind == 'destroy':
                self.get(target)['health'] = 0
            return
        if cid == 'CS2_024':
            self.damage(target, 3 + power)
            self.freeze(target)
        elif cid in ('CS2_022', 'EX1_246'):
            owner = self.players[target[0]]
            old = self.get(target)
            replacement = self.unit(target[0], 'CS2_tk1' if cid == 'CS2_022' else 'hexfrog')
            owner['board'][owner['board'].index(old)] = replacement
        elif cid == 'EX1_066':
            other['weapon'] = None
        elif cid == 'CS2_087':
            self.buff(self.get(target), 3, 0)
        elif cid == 'CS2_009':
            self.buff(self.get(target), 2, 3)
            if 'TAUNT' not in self.get(target)['keywords']:
                self.get(target)['keywords'].append('TAUNT')
        elif cid in ('GAME_005', 'EX1_169'):
            p['mana'] = min(10, p['mana'] + 1)
        elif cid == 'EX1_277':
            for _ in range(3 + power):
                self.damage(self.rng.choice(self.targets(1 - side)), 1)
                self.settle()
                if self.result:
                    break
        elif cid == 'EX1_539':
            beast = any('BEAST' in CARDS[u['id']].get('races', []) or CARDS[u['id']].get('race') == 'BEAST' for u in p['board'])
            self.damage(target, (5 if beast else 3) + power)
        elif cid == 'CS2_105':
            p['bonus_attack'] += 4
        elif cid == 'LOOTA_805':
            u = self.get(target)
            other['board'].remove(u)
            self.adjust_control(u, side)
            p['board'].append(u)
            if side == 0:
                self.permanent.append(u['id'])
        elif cid == 'LOOTA_806':
            for u in other['board']:
                u['silenced'] = True
                u['health'] = 0
        elif cid == 'LOOTA_811':
            other['max_mana'] = max(0, other['max_mana'] - 2)
            other['mana'] = min(other['mana'], other['max_mana'])
            for _ in range(min(2, len(other['hand']))):
                other['hand'].pop(self.rng.randrange(len(other['hand'])))
        elif cid == 'LOOTA_812':
            p['haste'] = True
        elif cid == 'LOOTA_813':
            u = self.get(target)
            if len(p['board']) < 7:
                clone = copy.deepcopy(u)
                self.serial += 1
                clone['uid'] = self.serial
                self.adjust_control(clone, side)
                p['board'].append(clone)
            if side == 0:
                self.permanent.append(u['id'])
        elif cid == 'LOOTA_823':
            self.draw(side, 10 - len(p['hand']))
        elif cid == 'LOOTA_822':
            for _ in range(1000):
                self.damage(self.rng.choice(self.targets(0) + self.targets(1)), 10 + power)
                self.settle()
                if self.result:
                    break
        elif cid == 'LOOTA_827':
            for _ in range(3):
                self.damage(self.rng.choice(self.targets(1 - side)), 8 + power)
                self.settle()
                if self.result:
                    break
        elif cid == 'LOOTA_830':
            self.extra_turns[side] += 1
        elif cid == 'LOOTA_834':
            for _ in range(min(3, len(other['hand']))):
                self.add_hand(side, other['hand'].pop(self.rng.randrange(len(other['hand']))))
        elif cid == 'LOOTA_836':
            for _ in range(10 - len(p['hand'])):
                self.add_hand(side, 'GAME_005')
        elif cid == 'LOOTA_837':
            candidates = [i for i in p['deck'] if CARDS[i]['type'] == 'MINION']
            for _ in range(min(3, len(candidates), 7 - len(p['board']))):
                chosen = self.rng.choice(candidates)
                candidates.remove(chosen)
                p['deck'].remove(chosen)
                self.summon(side, chosen)
        elif cid == 'LOOTA_838':
            for _ in range(7):
                self.summon(side, 'GVG_110t')
        elif cid == 'LOOTA_839':
            units = p['board'] + other['board']
            p['board'], other['board'] = [], []
            self.rng.shuffle(units)
            for u in units:
                owner = self.rng.randrange(2)
                if len(self.players[owner]['board']) >= 7:
                    owner = 1 - owner
                self.adjust_control(u, owner)
                self.players[owner]['board'].append(u)
        elif cid == 'LOOTA_842b':
            self.buff(self.get(target), 3, 3)
        elif cid == 'LOOTA_843':
            for t in self.targets(1 - side, False):
                self.damage(t, 4 + power)
            p['deck'].append(cid)
            self.rng.shuffle(p['deck'])
        elif cid == 'LOOTA_847':
            chosen = self.get(target)['id']
            p['hand'] = [chosen if CARDS[i]['type'] == 'MINION' else i for i in p['hand']]

    def adjust_control(self, u, side):
        flag = self.players[side]['passives'].count('LOOTA_828')
        self.buff(u, flag - u['flag'], flag - u['flag'])
        u.update(flag=flag, sleeping=True, attacks=0, frozen_until=-1)

    def attack_targets(self, side, uid):
        u = self.get((side, uid))
        p = self.players[side]
        weapon = p['weapon'] if uid == 'hero' else None
        attack = (weapon['attack'] if weapon else 0) + p['bonus_attack'] if uid == 'hero' else u['attack']
        keys = weapon['keywords'] if uid == 'hero' and weapon else u.get('keywords', [])
        limit = 4 if weapon and weapon['id'] == 'LOOTA_821' else 2 if 'WINDFURY' in keys else 1
        if attack <= 0 or u['attacks'] >= limit or self.frozen(side, u) or 'CANT_ATTACK' in keys:
            return []
        sleeping = uid != 'hero' and u['sleeping']
        if sleeping and not ('CHARGE' in keys or 'RUSH' in keys):
            return []
        enemies = self.targets(1 - side, visible=True)
        taunts = [t for t in enemies if t[1] != 'hero' and 'TAUNT' in self.get(t)['keywords']]
        result = taunts or enemies
        if sleeping and 'CHARGE' not in keys:
            result = [t for t in result if t[1] != 'hero']
        return result

    def attack(self, side, uid, target):
        self.require_turn(side)
        if target not in self.attack_targets(side, uid):
            raise ValueError('无法攻击该目标：检查嘲讽、潜行、冻结及本回合攻击次数。')
        u, v = self.get((side, uid)), self.get(target)
        p = self.players[side]
        weapon = p['weapon'] if uid == 'hero' else None
        source = weapon or u
        attack = (weapon['attack'] if weapon else 0) + p['bonus_attack'] if uid == 'hero' else u['attack']
        retaliation = v.get('attack', 0) if target[1] != 'hero' else 0
        u['attacks'] += 1
        if uid != 'hero' and 'STEALTH' in u['keywords']:
            u['keywords'].remove('STEALTH')
        dealt = self.damage(target, attack, source)
        back = self.damage((side, uid), retaliation, v)
        if 'LIFESTEAL' in source.get('keywords', []):
            self.heal((side, 'hero'), dealt)
        if target[1] != 'hero' and 'LIFESTEAL' in v.get('keywords', []):
            self.heal((target[0], 'hero'), back)
        if weapon:
            if weapon['id'] == 'LOOTA_835':
                p['max_mana'] = min(10, p['max_mana'] + 1)
            if weapon['id'] == 'LOOTA_842':
                for t in self.targets(1 - side):
                    self.damage(t, 6)
            weapon['durability'] -= 1
            if weapon['durability'] <= 0:
                p['weapon'] = None
        self.note(f'{"你" if side == 0 else "首领"}发起攻击，造成{attack}点伤害。')
        self.settle()

    def hero_power(self, side=0, target=None):
        self.require_turn(side)
        p = self.players[side]
        upgrade = 'LOOTA_802' in p['passives']
        cost = 1 if upgrade else 2
        if p['power_used'] or p['mana'] < cost:
            raise ValueError('英雄技能已使用或法力不足。')
        if self.hero in ('MAGE', 'PRIEST') and target not in self.targets(side) + self.targets(1 - side, visible=True):
            raise ValueError('请为英雄技能选择一个目标。')
        if self.hero in ('PALADIN', 'SHAMAN') and len(p['board']) >= 7:
            raise ValueError('战场已满。')
        totems = ['CS2_050', 'CS2_051', 'CS2_052', 'NEW1_009']
        if self.hero == 'SHAMAN':
            choices = totems if upgrade else [i for i in totems if i not in {u['id'] for u in p['board']}]
            if not choices:
                raise ValueError('四种基础图腾都已在场。')
            if upgrade and target not in totems:
                raise ValueError('请选择要召唤的基础图腾。')
        p['mana'] -= cost
        p['power_used'] = True
        if self.hero == 'MAGE':
            self.damage(target, 2 if upgrade else 1)
        elif self.hero == 'PRIEST':
            self.heal(target, 4 if upgrade else 2)
        elif self.hero == 'HUNTER':
            self.damage((1 - side, 'hero'), 3 if upgrade else 2)
        elif self.hero == 'WARRIOR':
            p['armor'] += 4 if upgrade else 2
        elif self.hero == 'DRUID':
            p['armor'] += 2 if upgrade else 1
            p['bonus_attack'] += 2 if upgrade else 1
        elif self.hero == 'WARLOCK':
            if not upgrade:
                self.damage((side, 'hero'), 2)
            self.draw(side)
        elif self.hero == 'ROGUE':
            p['weapon'] = dict(id='CS2_082', attack=2 if upgrade else 1, durability=2, keywords=[])
        elif self.hero == 'PALADIN':
            for _ in range(2 if upgrade else 1):
                self.summon(side, 'CS2_101t')
        elif self.hero == 'SHAMAN':
            self.summon(side, target if upgrade else self.rng.choice(choices))
        self.settle()

    def boss_power(self):
        p = self.players[1]
        number = int(self.boss.split('_')[2][:-1])
        costs = {18: 2, 44: 2, 45: 0, 5: 1, 9: 2, 10: 0, 11: 1, 12: 1, 39: 2, 40: 2, 42: 1, 43: 1, 46: 2, 28: 2, 30: 1, 34: 0}
        cost = costs[number]
        if p['mana'] < cost:
            return
        p['mana'] -= cost
        if number == 18:
            self.summon(1, 'LOOTA_BOSS_18t')
            self.summon(1, 'LOOTA_BOSS_18t')
        elif number == 44:
            self.damage(self.rng.choice(self.targets(0)), 2)
        elif number == 45:
            p['mana'] = min(10, p['mana'] + 1)
        elif number in (5, 28):
            targets = self.targets(0)
            for t in self.rng.sample(targets, min(len(targets), 2 if number == 5 else 3)):
                self.damage(t, 1 if number == 5 else 2)
        elif number == 9 and self.players[0]['board']:
            self.freeze(self.rng.choice(self.targets(0, False)))
        elif number == 10:
            for t in self.targets(0, False) + self.targets(1, False):
                self.heal(t, 2)
        elif number in (11, 30) and p['board']:
            u = max(p['board'], key=lambda u: u['health'])
            self.damage((1, u['uid']), 1)
            self.buff(u, 2 if number == 11 else 5, 0)
        elif number == 12 and p['board']:
            self.rng.choice(p['board'])['keywords'].append('CHARGE')
        elif number == 39:
            for t in self.targets(0, False):
                self.damage(t, 1)
        elif number == 40 and self.players[0]['board']:
            self.buff(max(self.players[0]['board'], key=lambda u: u['attack']), -1, 0)
        elif number == 42:
            p['armor'] += 3
        elif number == 43:
            self.draw(1, 3)
            self.draw(0, 3)
        elif number == 46:
            for u in p['board']:
                self.buff(u, 1, 1)
        elif number == 34:
            for _ in range(min(2, len(self.players[0]['deck']))):
                self.players[0]['deck'].pop()
        self.note('首领使用了英雄技能。')
        self.settle()

    def ai_turn(self):
        if self.active != 1 or self.result:
            return
        self.boss_power()
        for _ in range(20):
            if self.result:
                return
            p = self.players[1]
            options = [(self.cost(1, cid), i, cid) for i, cid in enumerate(p['hand'])
                       if supported(cid) and self.cost(1, cid) <= p['mana'] and
                       (CARDS[cid]['type'] != 'MINION' or len(p['board']) < 7)]
            if not options:
                break
            _, idx, cid = max(options)
            targets = self.legal_spell_targets(1, cid)
            target = next((t for t in targets if t[0] == 0), targets[0] if targets else None)
            try:
                self.play(1, idx, target)
            except ValueError:
                break
        for u in list(self.players[1]['board']):
            for _ in range(2):
                if self.result or u not in self.players[1]['board']:
                    break
                targets = self.attack_targets(1, u['uid'])
                if not targets:
                    break
                # Favor a clean trade; otherwise pressure the hero.
                target = next((t for t in targets if t[1] != 'hero' and self.get(t)['health'] <= u['attack']
                               and self.get(t)['attack'] < u['health']),
                              (0, 'hero') if (0, 'hero') in targets else targets[0])
                self.attack(1, u['uid'], target)
        if not self.result:
            self.end_turn()
