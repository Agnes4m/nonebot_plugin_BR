"""从 devbot 虚拟环境单独运行。所有数据和网络响应均在本地模拟。"""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import nonebot
from nonebot.adapters.onebot.v11 import Adapter


def setUpModule():
    work = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(work.cleanup)
    unittest.addModuleCleanup(os.chdir, Path.cwd())
    os.chdir(work.name)
    nonebot.init(localstore_use_cwd=True)
    nonebot.get_driver().register_adapter(Adapter)
    plugin = nonebot.load_plugin("nonebot_plugin_BR")
    if (
        plugin is None
        or Path(plugin.module.__file__).resolve().parent
        != Path(__file__).resolve().parent / "nonebot_plugin_BR"
    ):
        raise AssertionError("未加载本地插件")


class LocalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from nonebot_plugin_BR.storage import LocalData

        self.store = LocalData
        self.data = await LocalData.new_data(
            "1", Obj(user=Obj(nick="A", name="a")), True
        )
        self.data.update(
            player_id2="2",
            player_name2="B",
            is_start=True,
            weapon_if=[True, False],
            weapon_all=2,
        )
        await self.store.save_data("test", self.data)

    async def test_status(self):
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.weapon import apply_item

        d = self.data
        d["items"].update(knife=1, handcuffs=1)
        await apply_item(d, "knife")
        await apply_item(d, "handcuffs")
        await Game.state(d, "test", read=True)
        self.assertEqual(d["one_choice"], {"damage": 2, "skip": 2})
        await Game.start(d, False)
        await Game.state(d, "test", shot=True)
        self.assertTrue(d["round_self"])
        self.assertEqual(d["enemy_lives"], 1)
        self.assertEqual(d["one_choice"], {"damage": 1, "skip": 0})

    async def test_inventory(self):
        from nonebot_plugin_BR.weapon import Weapon, apply_item

        d = self.data
        d["items"]["knife"] = 8
        d["eneny_items"]["knife"] = 7
        with patch("random.randint", return_value=4):
            await Weapon.new_item(d)
        for key in ("items", "eneny_items"):
            self.assertEqual(sum(d[key].values()), 8)
        with self.assertRaises(ValueError):
            await apply_item(d, "drink")

    async def test_recovery(self):
        from nonebot_plugin_BR.__main__ import game_rule

        session = Obj(get_id=lambda _: "test")
        self.assertTrue(await game_rule(Obj(get_user_id=lambda: "1"), session))
        self.assertFalse(await game_rule(Obj(get_user_id=lambda: "3"), session))
        await self.store.delete_data("test")
        await self.store.delete_data("test")
        self.assertFalse(await game_rule(Obj(get_user_id=lambda: "1"), session))

    async def test_ai(self):
        from nonebot_plugin_BR.__main__ import ai_do
        from nonebot_plugin_BR.action import Action

        d = self.data
        d.update(round_self=False, enemy_lives=1)
        await self.store.save_data("test", d)
        with patch(
            "nonebot_plugin_BR.__main__.ai_action", return_value=Action("开枪", "2")
        ):
            await ai_do(d, {}, AsyncMock(), "test", None)
        self.assertEqual(d["enemy_lives"], 0)
        self.assertFalse(self.store.path("test").exists())

    async def test_hp(self):
        for lives in (0, 9):
            with self.assertRaises(ValueError):
                await self.store.switch_life(self.data, "test", lives)

    async def test_reload(self):
        from nonebot_plugin_BR.storage import magazine

        for size in range(2, 9):
            rounds = magazine(size)
            self.assertEqual(len(rounds), size)
            self.assertEqual(set(rounds), {False, True})


    async def test_concurrent_action(self):
        import asyncio
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action

        self.data["weapon_if"] = [False, True]
        await self.store.save_data("test", self.data)
        version = Game.version(self.data)
        async def submit():
            return await Game.play("test", "1", version, Action("开枪", "2"))
        results = await asyncio.gather(submit(), submit(), return_exceptions=True)
        self.assertEqual(sum(isinstance(x, ValueError) for x in results), 1)
        saved = await self.store.read_data("test")
        self.assertEqual(saved["weapon_if"], [True])
        self.assertTrue(saved["round_self"])
        self.assertEqual(saved["round_num"], 2)

    async def test_old_reply(self):
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action

        old = Game.version(self.data)
        new = await self.store.new_data("1", Obj(user=Obj(name="A", nick="A")), False)
        new.update(is_start=True, player_id2="2", player_name2="B")
        await self.store.save_data("test", new)
        with self.assertRaises(ValueError):
            await Game.play("test", "1", old, Action("开枪", "1"))
        self.assertEqual(await self.store.read_data("test"), new)

    async def test_drink_and_reload(self):
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action

        self.data["items"]["drink"] = 2
        await self.store.save_data("test", self.data)
        for hidden in (True, False):
            d = await self.store.read_data("test")
            updated, text, finished = await Game.play("test", "1", Game.version(d), Action("使用", "drink"))
            self.assertFalse(finished)
            self.assertEqual(updated["hidden"], hidden)
            self.assertTrue(updated["round_self"])
            self.assertEqual("实弹数: 未知" in text, hidden)
            if hidden:
                status = await Game.state(updated, "test", read=True)
                self.assertIn("实弹数: 未知", status["msg"])
            else:
                self.assertEqual(set(updated["weapon_if"]), {True, False})

    async def test_bad_save(self):
        from nonebot_plugin_BR.storage import CorruptSave
        path = self.store.path("test")
        for content in ("{", "{}", '{"weapon_if": null}'):
            path.write_text(content, encoding="utf8")
            with self.assertRaises(CorruptSave):
                await self.store.read_data("test")
            self.assertFalse(path.exists())
            self.assertIn(content, [p.read_text("utf8") for p in (path.parent.parent / "backup").glob("*.json")])

    async def test_legacy_save(self):
        from nonebot_plugin_BR.game import Game
        for key in ("match_id", "hidden", "revision", "round_num"):
            self.data.pop(key, None)
        await self.store.save_data("test", self.data)
        path = self.store.path("test")
        original = path.read_bytes()
        d = await self.store.read_data("test")
        await Game.state(d, "test", read=True)
        self.assertEqual(d["round_num"], 1)
        self.assertEqual(d["match_id"], (await self.store.read_data("test"))["match_id"])
        self.assertEqual(original, path.read_bytes())

    async def test_item_invalidates_prompt(self):
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action
        self.data["items"]["knife"] = 2
        await self.store.save_data("test", self.data)
        version = Game.version(self.data)
        d, _, _ = await Game.play("test", "1", version, Action("使用", "knife"))
        self.assertEqual(d["round_num"], 1)
        for v, action in [(version, Action("开枪","1")), (Game.version(d), Action("使用", "knife"))]:
            with self.assertRaises(ValueError):
                await Game.play("test", "1", v, action)
        self.assertEqual(await self.store.read_data("test"), d)


    async def test_join_and_first_move(self):
        from nonebot_plugin_BR.__main__ import room, control
        from nonebot_plugin_BR.action import Action
        from nonebot_plugin_BR.game import Game

        key = "two"
        profile = Obj(user=Obj(nick="Beta", name="Beta"))
        with self.assertRaises(ValueError):
            await room(key, "1", profile, "resume")
        await room(key, "1", profile, "join")
        await room(key, "2", profile, "join")
        await control(key, "2", "hp", "5")
        d = await self.store.read_data(key)
        old = Game.version(d)
        started, _, _ = await Game.play(key, "2", old, Action("开枪"))
        self.assertEqual(started["weapon_if"], d["weapon_if"])
        self.assertEqual(started["enemy_lives"], 5)
        self.assertEqual(Game.actor(started), "2")
        with self.assertRaises(ValueError):
            await Game.play(key, "1", old, Action("开枪"))
        with self.assertRaises(ValueError):
            await control(key, "2", "hp", "8")
        with self.assertRaises(ValueError):
            await control(key, "3", "end")
        await control(key, "3", "end", admin=True)
        self.assertIsNone(await self.store.current(key))

    async def test_prompt_unlock(self):
        import asyncio
        from nonebot_plugin_BR.__main__ import choose_target, control, _pending
        from nonebot_plugin_BR.game import Game

        version = Game.version(self.data)
        async def fake_prompt(*args, **kwargs):
            with self.assertRaises(ValueError):
                await choose_target("test", version, "1")
            event = Obj(get_user_id=lambda: "1", get_message=lambda: Obj(extract_plain_text=lambda: "2"))
            self.assertTrue(await kwargs["rule"](event))
            await asyncio.wait_for(control("test", "1", "end"), timeout=1)
            self.assertFalse(await kwargs["rule"](event))
            return None
        with patch("nonebot_plugin_BR.__main__.prompt", fake_prompt):
            with self.assertRaisesRegex(ValueError, "超时"):
                await choose_target("test", version, "1")
        self.assertFalse(_pending)

    async def test_ai_chain(self):
        from nonebot_plugin_BR.__main__ import ai_do
        from nonebot_plugin_BR.action import Action
        self.data.update(round_self=False, weapon_if=[False, True, True], weapon_all=3)
        await self.store.save_data("test", self.data)
        matcher = AsyncMock()
        with patch("nonebot_plugin_BR.__main__.ai_action",
                   side_effect=[Action("开枪","2"), Action("开枪","1")]):
            await ai_do(self.data, {}, matcher, "test", None)
        d = await self.store.read_data("test")
        self.assertTrue(d["round_self"])
        self.assertEqual(d["lives"], 2)
        self.assertEqual(d["round_num"], 3)
        self.assertEqual(matcher.send.await_count, 2)

    async def test_cuffs_after_blank(self):
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action
        self.data.update(weapon_if=[False, True, True], weapon_all=3)
        self.data["one_choice"].update(skip=2, damage=2)
        await self.store.save_data("test", self.data)
        d, _, _ = await Game.play("test", "1", Game.version(self.data), Action("开枪","2"))
        self.assertEqual(d["one_choice"], {"skip": 2, "damage": 1})
        d, _, _ = await Game.play("test", "1", Game.version(d), Action("开枪","1"))
        self.assertEqual(d["enemy_lives"], 2)
        self.assertTrue(d["round_self"])
        self.assertEqual(d["one_choice"]["skip"], 0)

    async def test_ai_visible_information(self):
        from nonebot_plugin_BR.robot import ai_action
        from nonebot_plugin_BR.game import Game
        self.data.update(round_self=False, hidden=True)
        self.data["eneny_items"]["glass"] = 1
        await self.store.save_data("test", self.data)
        action = ai_action(self.data)
        self.assertEqual(action.argument, "glass")
        d, _, _ = await Game.play("test", "2", Game.version(self.data), action)
        self.assertEqual(ai_action(d).argument, "1")
        d, _, _ = await Game.play("test", "2", Game.version(d), ai_action(d))
        self.assertIsNone(d["revealed"])

    async def test_handler_snapshot(self):
        import asyncio
        from nonebot_plugin_BR.__main__ import game_shut, game_rule

        self.data.update(weapon_if=[False, True])
        await self.store.save_data("test", self.data)
        event = Obj(get_user_id=lambda: "1")
        session = Obj(get_id=lambda _: "test")
        state = {}
        self.assertTrue(await game_rule(event, session, state))
        matcher = AsyncMock()
        command = game_shut.handlers[0].call
        args = Obj(extract_plain_text=lambda: "2")
        await asyncio.gather(*(command(event, matcher, session, state.copy(), args) for _ in range(2)))
        self.assertEqual(matcher.send.await_count, 1)
        self.assertEqual(matcher.finish.await_count, 1)
        self.assertEqual((await self.store.read_data("test"))["weapon_if"], [True])

    async def test_seeded_reload(self):
        import random
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action
        saved = random.getstate()
        self.data.update(weapon_if=[False], weapon_all=1)
        async def replay():
            random.seed(187)
            await self.store.save_data("test", self.data)
            return await Game.play("test", "1", Game.version(self.data), Action("开枪", "2"))
        try:
            self.assertEqual(await replay(), await replay())
        finally:
            random.setstate(saved)


    async def test_lobby_expiry_and_cancel(self):
        from nonebot_plugin_BR.__main__ import room, control
        from nonebot_plugin_BR.config import config
        p = Obj(user=Obj(nick="小蓝", name="A"))
        k = "lobby"
        with self.assertRaises(ValueError):
            await room(k, "2", p, "enter")
        await room(k, "1", p, "create")
        with self.assertRaises(ValueError):
            await control(k, "3", "cancel")
        os.utime(self.store.path(k), (1, 1))
        with patch.object(config, "br_wait_seconds", 30):
            self.assertIsNone(await self.store.current(k))
        await room(k, "1", p, "create")
        await control(k, "1", "cancel")
        self.assertIsNone(await self.store.current(k))

    async def test_finish_review_rematch(self):
        from nonebot_plugin_BR.__main__ import room, control
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.history import History
        from nonebot_plugin_BR.action import Action
        k = "duel"
        self.data.update(is_robot_game=False, enemy_lives=1)
        await self.store.save_data(k, self.data)
        d, text, done = await Game.play(k, "1", Game.version(self.data), Action("开枪","1"))
        self.assertTrue(done)
        self.assertIn("br再战", text)
        History.record(k, d, "1", "正常结束")
        self.assertEqual(History.load(k)["pvp"]["1"]["wins"], 1)
        self.assertIn("对方", History.review(k))
        self.assertFalse(History.load("different")["pvp"])
        p = Obj(user=Obj(nick="A", name="A"))
        with self.assertRaises(ValueError):
            await room(k, "9", p, "again")
        invite, _ = await room(k, "1", p, "again")
        self.assertFalse(invite["is_start"])
        with self.assertRaises(ValueError):
            await room(k, "3", p, "enter")
        fresh, _ = await room(k, "2", p, "again")
        self.assertNotEqual(fresh["match_id"], d["match_id"])
        self.assertTrue(fresh["is_start"])
        self.assertEqual(Game.actor(fresh), "2")
        await control(k, "1", "resign")
        self.assertEqual(History.load(k)["pvp"]["1"]["losses"], 1)

    async def test_robot_rematch_and_reset(self):
        from nonebot_plugin_BR.__main__ import room, control
        from nonebot_plugin_BR.history import History
        k = "solo"
        p = Obj(user=Obj(nick="A", name="A"))
        d, _ = await room(k, "1", p, "robot")
        await control(k, "1", "resign")
        self.assertEqual(History.load(k)["ai"]["1"]["losses"], 1)
        self.assertFalse(History.load(k)["pvp"])
        fresh, _ = await room(k, "1", p, "again")
        self.assertTrue(fresh["is_robot_game"])
        self.assertNotEqual(d["match_id"], fresh["match_id"])
        await control(k, "1", "end")
        self.assertEqual(History.load(k)["ai"]["1"]["losses"], 1)
        History.reset(k)
        self.assertFalse(History.load(k)["ai"])

    async def test_archive_expiry(self):
        from nonebot_plugin_BR.history import History
        from nonebot_plugin_BR.config import config
        for i in range(12):
            self.data["match_id"] = str(i)
            History.record("archive", self.data, "1", "测试")
        self.assertEqual(History.replay("archive", 10)["match_id"], "2")
        with self.assertRaises(ValueError):
            History.replay("archive", 11)
        os.utime(self.store.path("test"), (1, 1))
        with patch.object(config, "br_expire_seconds", 10):
            self.assertIsNone(await self.store.current("test"))

    async def test_idle_reminder(self):
        from nonebot_plugin_BR.timers import remind
        from nonebot_plugin_BR.game import Game
        bot = AsyncMock()
        version = Game.version(self.data)
        await remind("test", version, bot, None, 0)
        bot.send.assert_awaited_once()
        self.data["revision"] += 1
        await self.store.save_data("test", self.data)
        await remind("test", version, bot, None, 0)
        bot.send.assert_awaited_once()

    async def test_rematch_decline_and_switch(self):
        from nonebot_plugin_BR.__main__ import room, control
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action
        k = "invite"
        p = Obj(user=Obj(nick="A", name="A"))
        await room(k, "1", p, "create")
        await room(k, "2", p, "enter")
        await control(k, "2", "hp", "6")
        d = await self.store.current(k)
        await Game.play(k, "2", Game.version(d), Action("开枪"))
        await control(k, "2", "resign")
        await room(k, "2", p, "again")
        with self.assertRaises(ValueError):
            await control(k, "3", "decline")
        await control(k, "1", "decline")
        await room(k, "1", p, "again")
        d, _ = await room(k, "2", p, "again")
        self.assertEqual(Game.actor(d), "1")
        self.assertEqual(d["lives"], 6)
        await control(k, "1", "resign")
        await room(k, "1", p, "again")
        d, _ = await room(k, "2", p, "again")
        self.assertEqual(Game.actor(d), "2")

    async def test_restart_after_commit(self):
        from nonebot_plugin_BR.history import History
        k = "commit"
        await self.store.save_data(k, self.data)
        History.record(k, self.data, "1", "认输")
        self.assertIsNone(await self.store.current(k))
        self.assertFalse(self.store.path(k).exists())
        self.assertEqual(History.load(k)["ai"]["1"]["wins"], 1)

    async def test_full_matches(self):
        import random
        from nonebot_plugin_BR.__main__ import room
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.robot import ai_action
        from nonebot_plugin_BR.action import Action
        from nonebot_plugin_BR.history import History
        saved = random.getstate()
        profile = Obj(user=Obj(nick="小蓝", name="A"))
        try:
            for seed in range(12):
                random.seed(seed)
                d, _ = await room("series", "1", profile, "robot")
                for step in range(140):
                    actor = Game.actor(d)
                    a = Action("开枪", "1") if actor == "1" else ai_action(d)
                    d, text, finished = await Game.play("series", actor, Game.version(d), a)
                    if finished:
                        break
                    self.assertEqual(d["weapon_all"], len(d["weapon_if"]))
                    self.assertGreater(d["weapon_all"], 0)
                    self.assertEqual(d, await self.store.current("series"))
                self.assertTrue(finished)
                self.assertIsNone(await self.store.current("series"))
            record = History.load("series")["ai"]["1"]
            self.assertEqual(record["wins"] + record["losses"], 12)
        finally:
            random.setstate(saved)

    async def test_waiting_timer(self):
        from nonebot_plugin_BR.__main__ import room
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.timers import remind
        p = Obj(user=Obj(nick="A", name="A"))
        d, _ = await room("timed", "1", p, "create")
        bot = AsyncMock()
        os.utime(self.store.path("timed"), (1,1))
        await remind("timed", Game.version(d), bot, None, 0)
        bot.send.assert_awaited_once()
        self.assertFalse(self.store.path("timed").exists())

    async def test_hidden_panel(self):
        import copy
        from io import BytesIO
        from PIL import Image
        from nonebot_plugin_BR.panel import board, font
        from nonebot_plugin_BR.config import config
        try:
            font(21, False, config.br_font)
        except OSError:
            self.skipTest("本机缺少中文字体")
        d = self.data
        d.update(weapon_if=[False, False], hidden=True, player_name="很长的昵称" * 35)
        original = copy.deepcopy(d)
        first = board(d)
        self.assertEqual(d, original)
        d["weapon_if"] = [True, True]
        self.assertEqual(board(d), first)
        d["revealed"] = True
        self.assertNotEqual(board(d), first)
        d.update(hidden=False, revealed=None, weapon_if=[True, False])
        image = board(d)
        d["weapon_if"].reverse()
        self.assertEqual(board(d), image)
        with Image.open(BytesIO(image)) as im:
            self.assertEqual(im.size, (960, 1040))
            im.verify()

    async def test_picture_delivery(self):
        from nonebot_plugin_BR.delivery import current_bot, publish
        from nonebot_plugin_BR.config import config
        bot = Obj(adapter=Adapter)
        token = current_bot.set(bot)
        try:
            matcher = AsyncMock()
            with patch("nonebot_plugin_BR.panel.board", return_value=b"image"):
                await publish(matcher, "状态", "board", self.data)
                self.assertEqual(matcher.send.await_args.args[0].type, "image")
                matcher.send.side_effect = [RuntimeError("图片发送失败"), None]
                await publish(matcher, "状态", "board", self.data)
                matcher.send.assert_awaited_with("状态")
            matcher = AsyncMock()
            with patch("nonebot_plugin_BR.panel.board", side_effect=OSError):
                await publish(matcher, "无字体", "board", self.data)
                matcher.send.assert_awaited_once_with("无字体")
            with patch.object(config, "br_images", False):
                await publish(matcher, "文字模式", "board", self.data)
                matcher.send.assert_awaited_with("文字模式")
        finally:
            current_bot.reset(token)

    async def test_result_and_ranking(self):
        from nonebot_plugin_BR import panel
        from nonebot_plugin_BR.config import config
        from nonebot_plugin_BR.game import Game
        from nonebot_plugin_BR.action import Action
        from nonebot_plugin_BR.history import History
        try:
            panel.font(21, False, config.br_font)
        except OSError:
            self.skipTest("本机缺少中文字体")
        k = "render"
        self.data.update(enemy_lives=1, is_robot_game=False, moves=["使用道具"]*11)
        await self.store.save_data(k, self.data)
        frame = {}
        await Game.play(k, "1", Game.version(self.data), Action("开枪","1"), frame)
        self.assertEqual(frame, History.load(k)["last"])
        sections = History.standings(k, "1")
        for image in (panel.result(frame), panel.result(frame, True), panel.ranking(sections, "1")):
            self.assertTrue(image.startswith(b"\x89PNG"))

if __name__ == "__main__":
    unittest.main()
