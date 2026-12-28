import random

from .model import GameData, StateDecide
from .storage import LocalData as LocalData
from .storage import magazine
from .utils import Format
from .weapon import Weapon, apply_item
from .action import Action
from .history import History


class Game:
    @classmethod
    async def start(cls, game_data: GameData, shut_self: bool):
        """开枪判定"""
        reround = False
        if game_data["round_self"]:
            msg = f"{game_data['player_name']}开枪了!"
        else:
            msg = f"{game_data['player_name2']}开枪了!"
        damage = game_data["one_choice"]["damage"] if game_data["weapon_if"][0] else 0
        if shut_self:
            msg += "目标是自己。"
            if damage == 0:
                msg += "\n是空弹,你获得额外一回合行动"
                reround = True
            else:
                msg += f"造成{damage}点伤害"

        else:
            msg += "目标是对方。"
            if damage == 0:
                msg += "\n是空弹。"
            else:
                msg += f"造成{damage}点伤害"

        # 伤害计算
        if (game_data["round_self"] and shut_self) or (
            not game_data["round_self"] and not shut_self
        ):
            game_data["lives"] -= damage
        else:
            game_data["enemy_lives"] -= damage

        # 删除开枪的子弹
        game_data["weapon_if"].pop(0)
        game_data["weapon_all"] -= 1
        game_data["round_num"] += 1
        game_data["revealed"] = None

        # 是否重复回合
        if not reround:
            game_data["round_self"] = not game_data["round_self"]

        return game_data, msg

    @classmethod
    async def state(
        cls,
        game_data: GameData,
        session_uid: str,
        read: bool = False,
        *,
        shot: bool = False,
    ):
        """当前状态结算"""
        out_data: StateDecide = {
            "is_finish": False,
            "msg": "⭐状态结算⭐",
            "bullet": False,
            "weapon": 0,
            "is_robot_game": game_data["is_robot_game"],
        }

        # 判断是否死亡
        if game_data["lives"] <= 0:
            out_data["msg"] += f"\n{game_data['player_name']} 血量归零，{game_data['player_name2']} 获胜。"
            out_data["is_finish"] = True
            return out_data
        if game_data["enemy_lives"] <= 0:
            out_data["is_finish"] = True
            out_data["msg"] += f"\n{game_data['player_name2']} 血量归零，{game_data['player_name']} 获胜。"
            return out_data

        if not game_data["is_start"]:
            if game_data["player_id2"]:
                hint = "双方已就绪，发送“开枪”决定先手"
            elif game_data["invited"]:
                hint = "等待原对手发送 br再战，或用 br拒绝 取消邀请"
            else:
                hint = "等待另一位玩家发送 br加入"
            out_data["msg"] = f"{game_data['player_name']} 的房间 · 初始血量 {game_data['lives']}\n{hint}\nbr取消 可取消候场"
            return out_data
        out_data["msg"] = (
            f"{game_data['player_name']}  ♥ {game_data['lives']}     "
            f"{game_data['player_name2']}  ♥ {game_data['enemy_lives']}"
        )
        # 判断当前枪支子弹
        if game_data["weapon_all"] <= 0 and not read:
            new_nub = random.randint(2, 8)
            game_data["weapon_all"] = new_nub
            game_data["hidden"] = False

            game_data["weapon_if"] = magazine(new_nub)
            out_data["msg"] += f"""
🔫子弹打完,已重置子弹
当前子弹数: {new_nub}
实弹数: {'未知' if game_data.get('hidden') else sum(game_data['weapon_if'])}
"""
            out_data["bullet"] = True
            if game_data["moves"]:
                game_data["moves"][-1] += " · 已重装"
            # 道具生成
            game_data, out_data, new_weapon1, new_weapon2 = await Weapon.new_item(
                game_data,
                out_data,
            )

            out_data["msg"] += f"""
🎁道具新增:
{game_data["player_name"]}: {await Format.creat_item(new_weapon1)}
{game_data["player_name2"]}: {await Format.creat_item(new_weapon2)}
"""
        else:
            out_data["msg"] += f"""
🔫当前子弹数: {game_data['weapon_all']}
实弹数: {'未知' if game_data.get('hidden') else sum(game_data['weapon_if'])}
"""
            out_data["bullet"] = False

        from .weapon import ITEMS
        for owner, side in (("player_name", "items"), ("player_name2", "eneny_items")):
            bag = game_data[side]
            items = "  ".join(f"{label}×{bag[k]}" for label,k in ITEMS.items() if bag[k])
            out_data["msg"] += f"{game_data[owner]} · {items or '暂无道具'}\n"
        if not read:
            if shot and (await cls.rest_one_choice(game_data))[1]:
                out_data["msg"] += "\n道具“手铐”已使用,跳过对手回合"
            game_data["revision"] += 1
            await LocalData.save_data(session_uid, game_data)
        if game_data["is_start"]:
            who = game_data["player_name" if game_data["round_self"] else "player_name2"]
            out_data["msg"] += f"\n第 {game_data['round_num']} 回合 · 轮到 {who}"
            if game_data.get("revealed") is not None:
                out_data["msg"] += " · 已查看：" + ("实弹" if game_data["revealed"] else "空弹")
            effect = game_data["one_choice"]
            if effect["damage"] == 2:
                out_data["msg"] += " · 刀已生效"
            if effect["skip"]:
                out_data["msg"] += " · 手铐已生效"
            if not game_data["is_robot_game"] or game_data["round_self"]:
                out_data["msg"] += "\n开枪 1 对方 · 开枪 2 自己 · 使用 道具名"
        return out_data

    @classmethod
    async def rest_one_choice(cls, game_data: GameData):
        game_data["one_choice"]["damage"] = 1
        outmsg = False

        # 若手铐使用则跳过对方回合
        if (game_data["one_choice"]["skip"] == 1 and game_data["round_self"]) or (
            game_data["one_choice"]["skip"] == 2 and not game_data["round_self"]
        ):
            game_data["round_self"] = not game_data["round_self"]
            outmsg = True
            game_data["one_choice"]["skip"] = 0

        return game_data, outmsg


    @staticmethod
    def version(data):
        return data["match_id"], data["round_num"], data["revision"]

    @staticmethod
    def actor(data):
        return data["player_id" if data["round_self"] else "player_id2"]

    @classmethod
    def check(cls, data, player, expected):
        if data is None or cls.version(data) != expected:
            raise ValueError("对局或回合已变化，请重新操作")
        if player not in (data["player_id"], data["player_id2"]):
            raise ValueError("你不是游戏中的玩家")
        if not data["player_id2"]:
            raise ValueError("请先等待对手发送“br加入”")
        if data["is_start"] and cls.actor(data) != player:
            name = data["player_name" if data["round_self"] else "player_name2"]
            raise ValueError(f"现在是 {name} 的回合")

    @classmethod
    async def begin(cls, data, key, player):
        data["round_self"] = player == data["player_id"]
        data["is_start"] = True
        data["first"] = player
        data["initial_hp"] = data["lives"]
        await Weapon.new_item(data)
        state = await cls.state(data, key)
        return "先手已确定。\n" + state["msg"]

    @classmethod
    async def play(cls, key, player, expected, action: Action, frame=None):
        """同一份状态快照只允许成功提交一次。"""
        async with LocalData.lock(key):
            data = await LocalData.current(key)
            cls.check(data, player, expected)
            shot = action.action_type == "开枪"
            if not data["is_start"]:
                if not shot:
                    raise ValueError("请先发送“开枪”确定先手")
                return data, await cls.begin(data, key, player), False
            name = data["player_name" if data["round_self"] else "player_name2"]
            turn = data["round_num"]
            if shot:
                if action.argument not in ("1", "2"):
                    raise ValueError("目标应为 1（对方）或 2（自己）")
                data, text = await cls.start(data, action.argument == "2")
            elif action.action_type == "使用":
                text = await apply_item(data, action.argument)
            else:
                raise ValueError("无效操作")
            if not shot:
                text = f"{name} · {text}"
            short_name = " ".join(name.split())
            if len(short_name) > 10:
                short_name = short_name[:9] + "…"
            move = short_name + text[len(name):].replace("\n", " ")
            data["moves"] = (data["moves"] + [f"第{turn}回合 " + move])[-12:]
            status = await cls.state(data, key, shot=shot)
            if status["is_finish"]:
                winner = data["player_id"] if data["enemy_lives"] <= 0 else data["player_id2"]
                summary = History.record(key, data, winner, "正常结束", frame)
                await LocalData.delete_data(key)
                return data, text + "\n" + summary + "\nbr复盘 · br战绩 · br再战", True
            if shot or action.argument == "drink":
                text += "\n" + status["msg"]
            else:
                inventory = data["items" if data["round_self"] else "eneny_items"]
                text += f"\n该道具剩余 {inventory[action.argument]} 件，仍由 {name} 行动。"
            return data, text, status["is_finish"]
