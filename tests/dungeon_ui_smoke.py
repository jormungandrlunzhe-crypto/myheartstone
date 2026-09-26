"""Exercise real Tk callbacks without global keyboard/mouse automation."""
import sys
import tempfile
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dungeon.ui as ui
from dungeon.run import Run

with tempfile.TemporaryDirectory() as folder:
    ui.AUTO = Path(folder) / 'autosave.json'
    app = ui.App(auto_load=False)
    app.withdraw()
    notices = []
    ui.messagebox.showinfo = lambda *a, **k: notices.append(a)
    try:
        app.update()
        assert app.art.surface('AdventureDungeonCrawl_Paper.png', 400, 300) is not None
        assert app.art.card('HERO_08', 96, 108, 'hero') is not None
        picker = app.picker('treasures')
        picker.withdraw()
        app.update()
        assert len(picker.ids) == 44
        picker.query.set('夺旗')
        picker.refresh(reset=True)
        app.update()
        assert picker.ids == ['LOOTA_828']
        picker.selected = 'LOOTA_828'
        picker.pick()
        assert app.run.treasures == ['LOOTA_828']
        picker.destroy()
        app.undo()
        assert not app.run.treasures
        app.run.phase = 'reward'
        app.render()
        picker = app.picker('cards')
        picker.withdraw()
        assert len(picker.ids) == 7406
        picker.selected = 'CS2_029'
        for _ in range(3):
            picker.pick()
        assert len(app.run.reward_cards) == 3
        picker.pick()
        assert notices and len(app.run.reward_cards) == 3
        app.action(lambda: app.run.reward_cards.pop())
        picker.selected = 'CS2_120'
        picker.pick()
        assert app.run.reward_cards[-1] == 'CS2_120'
        picker.destroy()
        picker = app.picker('treasures')
        picker.withdraw()
        picker.selected = 'LOOTA_828'
        picker.pick()
        picker.destroy()
        assert app.action(app.run.confirm_reward)
        assert app.run.phase == 'camp' and app.run.stage == 2
        assert app.action(app.run.start_battle)
        app.update()
        b = app.run.battle
        b.players[0]['mana'] = 10
        b.players[0]['hand'] = ['CS2_029']
        app.hand_click(0)
        assert app.selected == ('play', 0)
        hp = b.players[1]['health']
        app.target_click((1, 'hero'))
        assert app.run.battle.players[1]['health'] == hp - 6
        assert Run.load(ui.AUTO).state() == app.run.state()
        app.undo()
        assert app.run.battle.players[1]['health'] == hp
        for size in ('1100x760', '1340x880', '1600x1000'):
            app.geometry(size)
            app.update()
            app.draw_board()
            assert app.canvas.find_all()
            assert app.canvas.bbox('hand:0')[3] <= app.canvas.winfo_height()
        b = app.run.battle
        b.players[1]['board'] = []
        b.players[0]['hand'] = ['CS2_029']
        b.players[0]['mana'] = 10
        app.render()
        app.update()
        hand_box = app.canvas.bbox('hand:0')
        target_box = app.canvas.bbox('target:1:hero')
        assert hand_box and target_box
        hand = SimpleNamespace(x=(hand_box[0] + hand_box[2]) // 2, y=(hand_box[1] + hand_box[3]) // 2)
        target = SimpleNamespace(x=(target_box[0] + target_box[2]) // 2, y=(target_box[1] + target_box[3]) // 2)
        health = b.players[1]['health']
        app.board_hover(hand)
        assert app.canvas.find_withtag('tooltip')
        app.board_press(hand)
        app.board_drag(target)
        app.board_release(target)
        assert app.run.battle.players[1]['health'] == health - 6
        assert app.run.battle.players[0]['hand'] == []
        friend = b.summon(0, 'CS2_182')
        enemy = b.summon(1, 'CS2_182')
        friend['sleeping'] = False
        app.draw_board()
        friend_box = app.canvas.bbox(f'target:0:{friend["uid"]}')
        enemy_box = app.canvas.bbox(f'target:1:{enemy["uid"]}')
        assert friend_box and enemy_box
        friend_point = SimpleNamespace(x=(friend_box[0] + friend_box[2]) // 2,
                                       y=(friend_box[1] + friend_box[3]) // 2)
        enemy_point = SimpleNamespace(x=(enemy_box[0] + enemy_box[2]) // 2,
                                      y=(enemy_box[1] + enemy_box[3]) // 2)
        enemy_health = enemy['health']
        app.board_press(friend_point)
        app.board_drag(enemy_point)
        app.board_release(enemy_point)
        assert enemy['health'] < enemy_health
        notice_count = len(notices)
        assert not app.action(lambda: app.run.battle.attack(0, friend['uid'], (1, enemy['uid'])))
        assert len(notices) == notice_count and app.hint.cget('text')
        print('Dungeon UI smoke passed: full catalog, treasure search, selection, duplicate limits, rejected-action recovery, reward confirmation, drag-to-cast, drag-to-attack, hover tooltip, autosave, undo, three window sizes.')
    finally:
        app.destroy()
