import random

from .action import Action
from .model import GameData


def ai_action(game_state: GameData):
    """只使用双方可见的信息。退弹后的未知弹序不参与判断。"""
    effects = game_state["one_choice"]
    known = game_state.get("revealed")
    if known is not None:
        return Action("开枪", "1" if known else "2")
    if game_state["eneny_items"]["glass"] and (
        game_state["hidden"] or 0 < sum(game_state["weapon_if"]) < game_state["weapon_all"]
    ):
        return Action("使用", "glass")
    available = [
        key for key, count in game_state["eneny_items"].items()
        if count and key in ("handcuffs", "knife", "drink", "cigarettes")
        and not (key == "knife" and effects["damage"] == 2)
        and not (key == "handcuffs" and effects["skip"])
    ]
    if available and random.choice([True, False]):
        return Action("使用", random.choice(available))
    if not game_state["hidden"] and not any(game_state["weapon_if"]):
        return Action("开枪", "2")
    return Action("开枪", "1")
