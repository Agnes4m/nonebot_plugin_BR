import random
from typing import Optional, cast

from .model import GameData, StateDecide


class Weapon:
    @classmethod
    async def use_knife(cls, game_data: GameData) -> GameData:
        game_data["one_choice"]["damage"] = 2
        return game_data

    @classmethod
    async def use_handcuffs(cls, game_data: GameData) -> GameData:
        game_data["one_choice"]["skip"] = 2 if game_data["round_self"] else 1
        return game_data

    @classmethod
    async def use_cigarettes(cls, game_data: GameData) -> GameData:
        if game_data["round_self"]:
            game_data["lives"] += 1
        else:
            game_data["enemy_lives"] += 1
        return game_data

    @classmethod
    async def use_glass(cls, game_data: GameData):
        return game_data, game_data["weapon_if"][0]

    @classmethod
    async def use_drink(cls, game_data: GameData):
        game_data["hidden"] = True
        game_data["revealed"] = None
        game_data["weapon_if"].pop(0)
        game_data["weapon_all"] -= 1
        return game_data

    @classmethod
    async def new_item(
        cls,
        game_data: GameData,
        out_data: Optional[StateDecide] = None,
    ):
        """生成新道具"""
        if out_data is None:
            out_data = cast(
                "StateDecide",
                {
                    "msg": "",
                    "is_finish": False,
                    "bullet": False,
                    "weapon": 0,
                },
            )
        count = random.randint(0, 4)
        keys = ["knife", "handcuffs", "cigarettes", "glass", "drink"]

        def distribute(inventory):
            available = max(0, 8 - sum(inventory.values()))
            added = []
            for _ in range(min(count, available)):
                key = random.choice(keys)
                inventory[key] += 1
                added.append(keys.index(key))
            return added

        return (
            game_data,
            out_data,
            distribute(game_data["items"]),
            distribute(game_data["eneny_items"]),
        )


ITEMS = {
    "刀": "knife",
    "手铐": "handcuffs",
    "香烟": "cigarettes",
    "放大镜": "glass",
    "饮料": "drink",
}


async def apply_item(data: GameData, key: str) -> str:
    inventory = data["items"] if data["round_self"] else data["eneny_items"]
    if key not in ITEMS.values() or inventory[key] <= 0:
        raise ValueError("没有该道具")
    if key == "knife" and data["one_choice"]["damage"] > 1:
        raise ValueError("刀已生效，无需重复使用")
    if key == "handcuffs" and data["one_choice"]["skip"]:
        raise ValueError("手铐已生效，无需重复使用")
    if key in ("drink", "glass") and not data["weapon_if"]:
        raise ValueError("请先装弹")
    if key == "glass":
        if data.get("revealed") is not None:
            raise ValueError("当前弹药已经查看过了")
        _, live = await Weapon.use_glass(data)
        data["revealed"] = live
        text = "放大镜：实弹" if live else "放大镜：空弹"
    else:
        actions = {
            "knife": (Weapon.use_knife, "刀已使用，下一枪若为实弹，伤害为 2"),
            "handcuffs": (Weapon.use_handcuffs, "手铐已使用，跳过对方一回合"),
            "cigarettes": (Weapon.use_cigarettes, "香烟已使用，血量加 1"),
            "drink": (Weapon.use_drink, "饮料已使用，退弹一发"),
        }
        action, text = actions[key]
        await action(data)
    inventory[key] -= 1
    return text
