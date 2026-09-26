import copy
import json
from pathlib import Path
import tempfile
import unittest
from dungeon.catalog import CARDS, COLLECTIBLE, TREASURES, search
from dungeon.battle import Battle, supported, starter
from dungeon.run import Run


class DungeonTests(unittest.TestCase):
    def battle(self, treasures=(), hero='MAGE'):
        b = Battle(starter(hero) * 3, hero, list(treasures), 'LOOTA_BOSS_18h', 1, seed=4)
        b.players[0]['mana'] = b.players[0]['max_mana'] = 10
        return b

    def play(self, b, cid, target=None):
        b.players[0]['hand'] = [cid]
        b.players[0]['mana'] = 10
        b.play(0, 0, target)

    def test_complete_unrestricted_catalog(self):
        self.assertEqual(len(TREASURES), 44)
        self.assertEqual(len(COLLECTIBLE), 7406)
        self.assertFalse(any(CARDS[i].get('set') == 'HERO_SKINS' for i in COLLECTIBLE))
        self.assertEqual(set(search(kind='treasures')), set(TREASURES))
        self.assertTrue(any(CARDS[i]['cardClass'] == 'DEATHKNIGHT' for i in search()))
        self.assertIn('CS2_029', search('火球'))
        self.assertIn('LOOTA_828', search('夺旗', 'treasures'))

    def test_reward_allows_cross_class_duplicates_and_pending(self):
        r = Run('WARRIOR', 2)
        r.phase = 'reward'
        r.choose_card('CS2_029')
        r.choose_card('CS2_029')
        r.choose_card('EX1_016')
        r.choose_treasure('LOOTA_814')
        with self.assertRaises(ValueError):
            r.choose_card('CS2_120')
        r.confirm_reward()
        self.assertEqual(r.stage, 2)
        self.assertIn('LOOTA_814', r.deck)
        self.assertIn('EX1_016', r.deck)
        self.assertIn('LOOTA_814', r.unavailable())
        with self.assertRaises(ValueError):
            r.start_battle()

    def test_incomplete_reward_is_atomic(self):
        r = Run(seed=1)
        r.phase = 'reward'
        r.choose_card('CS2_029')
        before = r.state()
        with self.assertRaises(ValueError):
            r.confirm_reward()
        self.assertEqual(before, r.state())

    def test_treasure_separate_and_combination(self):
        r = Run(seed=1)
        r.phase = 'reward'
        r.reward_cards = ['CS2_120'] * 3
        r.choose_treasure('LOOTA_828')
        r.confirm_reward()
        self.assertIn('LOOTA_828', r.treasures)
        self.assertNotIn('LOOTA_828', r.deck)
        r.stage = 3
        r.phase = 'reward'
        r.deck.append('LOOTA_842a')
        r.reward_cards = ['CS2_120'] * 3
        r.choose_treasure('LOOTA_842b')
        r.confirm_reward()
        self.assertIn('LOOTA_842', r.deck)
        self.assertNotIn('LOOTA_842a', r.deck)

    def test_save_load_pending_rewards_and_battle_rng(self):
        r = Run(seed=66)
        r.start_battle()
        r.battle.summon(0, 'CS2_120')
        with tempfile.TemporaryDirectory() as path:
            f = Path(path) / 'save.json'
            r.save(f)
            loaded = Run.load(f)
            self.assertEqual(r.state(), loaded.state())
            r.battle.end_turn()
            loaded.battle.end_turn()
            r.battle.ai_turn()
            loaded.battle.ai_turn()
            self.assertEqual(r.state(), loaded.state())
            d = json.loads(f.read_text(encoding='utf-8'))
            d['deck'].append('invalid-id')
            with self.assertRaises(ValueError):
                Run.restore(d)

    def test_passives_initial_health_mana_draw(self):
        b = self.battle(['LOOTA_800', 'LOOTA_801', 'LOOTA_804'])
        self.assertEqual(b.players[0]['health'], 40)
        self.assertEqual(len(b.players[0]['hand']), 6)
        # helper sets mana to ten; independent initialization verifies crystal.
        b = Battle(starter('MAGE'), 'MAGE', ['LOOTA_801'], 'LOOTA_BOSS_18h', 1)
        self.assertEqual(b.players[0]['mana'], 2)

    def test_damage_shield_taunt_and_summoning_sickness(self):
        b = self.battle()
        u = b.summon(0, 'CS2_182')
        v = b.summon(1, 'CS2_179')
        self.assertEqual(b.attack_targets(0, u['uid']), [])
        u['sleeping'] = False
        self.assertEqual(b.attack_targets(0, u['uid']), [(1, v['uid'])])
        v['keywords'].append('DIVINE_SHIELD')
        b.attack(0, u['uid'], (1, v['uid']))
        self.assertEqual(v['health'], CARDS[v['id']]['health'])
        self.assertEqual(u['health'], 2)
        self.assertEqual(b.attack_targets(0, u['uid']), [])

    def test_enemy_turn_freeze_skips_owners_next_turn(self):
        b = self.battle()
        u = b.summon(0, 'CS2_182')
        b.end_turn()
        b.freeze((0, u['uid']))
        b.end_turn()
        self.assertEqual(b.attack_targets(0, u['uid']), [])
        b.end_turn()
        b.end_turn()
        self.assertTrue(b.attack_targets(0, u['uid']))

    def test_invalid_target_and_unimplemented_never_consume(self):
        b = self.battle()
        b.players[0]['hand'] = ['CS2_029', 'EX1_016']
        before = b.state()
        with self.assertRaises(ValueError):
            b.play(0, 0, (1, 99999))
        self.assertEqual(before, b.state())
        with self.assertRaises(ValueError):
            b.play(0, 1)
        self.assertEqual(before, b.state())

    def test_spell_power_discount_and_stealth(self):
        b = self.battle(['LOOTA_824', 'LOOTA_825', 'LOOTA_832'])
        self.assertEqual(b.cost(0, 'CS2_029'), 3)
        b.players[1]['health'] = 30
        self.play(b, 'CS2_029', (1, 'hero'))
        self.assertEqual(b.players[1]['health'], 21)
        u = b.summon(0, 'CS2_120')
        self.assertNotIn((0, u['uid']), b.legal_spell_targets(1, 'CS2_029'))

    def test_battlecry_and_deathrattle_totems(self):
        b = self.battle(['LOOTA_846', 'LOOTA_845'])
        self.play(b, 'EX1_015')
        self.assertEqual(len(b.players[0]['hand']), 2)
        u = b.summon(0, 'LOOTA_840')
        u['health'] = 0
        b.settle()
        self.assertEqual(sum(u['id'] == 'LOOTA_840' for u in b.players[0]['board']), 2)

    def test_silence_destroy_prevents_wax_deathrattle(self):
        b = self.battle()
        b.summon(1, 'LOOTA_840')
        self.play(b, 'LOOTA_806')
        self.assertEqual(b.players[1]['board'], [])

    def test_control_and_mirror_permanent_collection(self):
        b = self.battle(['LOOTA_828'])
        u = b.summon(1, 'CS2_182')
        self.play(b, 'LOOTA_805', (1, u['uid']))
        self.assertEqual(u['attack'], 5)
        self.assertEqual(b.permanent, ['CS2_182'])
        self.play(b, 'LOOTA_813', (0, u['uid']))
        self.assertEqual(b.permanent, ['CS2_182', 'CS2_182'])
        self.assertEqual(b.players[0]['board'][1]['attack'], 5)

    def test_extra_turn_and_haste_expiration(self):
        b = self.battle()
        self.play(b, 'LOOTA_812')
        self.assertEqual(b.cost(0, 'CS2_200'), 0)
        self.play(b, 'LOOTA_830')
        b.end_turn()
        self.assertEqual(b.active, 0)
        self.assertEqual(b.cost(0, 'CS2_200'), CARDS['CS2_200']['cost'])

    def test_full_board_rejects_and_full_hand_burns(self):
        b = self.battle()
        for _ in range(7):
            b.summon(0, 'CS2_120')
        b.players[0]['hand'] = ['CS2_120'] * 10
        before = b.state()
        with self.assertRaises(ValueError):
            b.play(0, 0)
        self.assertEqual(before, b.state())
        size = len(b.players[0]['deck'])
        b.draw(0)
        self.assertEqual(len(b.players[0]['hand']), 10)
        self.assertEqual(len(b.players[0]['deck']), size - 1)

    def test_hero_weapon_and_queldelar(self):
        b = self.battle()
        b.players[1]['health'] = 50
        self.play(b, 'LOOTA_842')
        b.summon(1, 'CS2_120')
        b.attack(0, 'hero', (1, 'hero'))
        self.assertEqual(b.players[1]['health'], 38)
        self.assertEqual(b.players[1]['board'], [])
        self.assertEqual(b.players[0]['weapon']['durability'], 5)

    def test_nine_hero_powers_and_upgraded_totem(self):
        for hero in ['MAGE', 'HUNTER', 'PALADIN', 'PRIEST', 'ROGUE', 'SHAMAN', 'WARLOCK', 'WARRIOR', 'DRUID']:
            b = self.battle(['LOOTA_802'], hero)
            target = 'NEW1_009' if hero == 'SHAMAN' else (0, 'hero')
            b.hero_power(0, target)
            self.assertEqual(b.players[0]['mana'], 9)
            self.assertTrue(b.players[0]['power_used'])
        self.assertEqual(b.players[0]['armor'], 2)

    def test_dungeon_terminal_states(self):
        for result, stage, expected in [('win', 1, 'reward'), ('loss', 1, 'defeat'), ('draw', 1, 'defeat'), ('win', 8, 'complete')]:
            r = Run(seed=3)
            r.stage = stage
            r.start_battle()
            r.battle.result = result
            r.finish_battle()
            self.assertEqual(r.phase, expected)

    def test_all_supported_boss_skills_execute(self):
        from dungeon.run import POOLS
        for pool in POOLS:
            for n in pool:
                b = self.battle()
                b.boss = f'LOOTA_BOSS_{n:02d}h'
                b.players[1]['mana'] = 10
                b.summon(0, 'CS2_182')
                b.summon(1, 'CS2_182')
                b.boss_power()
                self.assertLessEqual(len(b.players[1]['board']), 7)

    def test_every_supported_treasure_executes(self):
        from dungeon.catalog import passive
        for cid in TREASURES:
            if not supported(cid) or passive(cid):
                continue
            with self.subTest(cid=cid):
                b = self.battle()
                u = b.summon(1, 'CS2_182')
                targets = b.legal_spell_targets(0, cid)
                self.play(b, cid, targets[0] if targets else None)
                self.assertTrue(all(len(p['board']) <= 7 and len(p['hand']) <= 10 for p in b.players))

    def test_eight_encounters_reward_cycle_uses_real_lethal(self):
        r = Run(seed=19)
        # Controlled board fixture; the real play/damage/result path drives each victory.
        for stage in range(1, 9):
            r.start_battle()
            b = r.battle
            b.players[1]['health'] = 1
            b.players[0]['mana'] = 10
            b.players[0]['hand'] = ['CS2_029']
            b.play(0, 0, (1, 'hero'))
            self.assertEqual(b.result, 'win')
            r.finish_battle()
            if stage < 8:
                for cid in ['CS2_029', 'CS2_120', 'CS2_182']:
                    r.choose_card(cid)
                if r.needs_treasure:
                    r.choose_treasure('LOOTA_828')
                r = Run.restore(json.loads(json.dumps(r.state())))
                r.confirm_reward()
        self.assertEqual(r.phase, 'complete')
        self.assertEqual(len(r.deck), 31)
        self.assertEqual(len(r.treasures), 4)

    def test_legal_autoplay_reaches_result_for_multiple_seeds(self):
        for seed in range(12):
            b = Battle(starter('MAGE') * 3, 'MAGE', ['LOOTA_828'], 'LOOTA_BOSS_18h', 1, seed)
            for _ in range(150):
                if b.result:
                    break
                if b.active == 1:
                    b.ai_turn()
                    continue
                for _ in range(10):
                    options = [(idx, cid) for idx, cid in enumerate(b.players[0]['hand'])
                               if b.cost(0, cid) <= b.players[0]['mana'] and
                               (CARDS[cid]['type'] != 'MINION' or len(b.players[0]['board']) < 7)]
                    if not options or b.result:
                        break
                    idx, cid = options[0]
                    targets = b.legal_spell_targets(0, cid)
                    target = (1, 'hero') if (1, 'hero') in targets else targets[0] if targets else None
                    b.play(0, idx, target)
                for u in list(b.players[0]['board']):
                    if b.result:
                        break
                    targets = b.attack_targets(0, u['uid'])
                    if targets:
                        b.attack(0, u['uid'], (1, 'hero') if (1, 'hero') in targets else targets[0])
                if not b.result:
                    b.end_turn()
                self.assertTrue(all(len(p['board']) <= 7 and len(p['hand']) <= 10 for p in b.players))
            self.assertIn(b.result, ('win', 'loss', 'draw'))


if __name__ == '__main__':
    unittest.main()
