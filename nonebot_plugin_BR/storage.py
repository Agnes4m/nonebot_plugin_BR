import asyncio
import json
import time
from uuid import uuid4
from weakref import WeakValueDictionary
import random
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import cast

from nonebot_plugin_uninfo import Session

from .config import config
from .model import GameData


def magazine(size: int) -> list[bool]:
    rounds = [True, False] + random.choices([True, False], k=size - 2)
    random.shuffle(rounds)
    return rounds


class CorruptSave(ValueError):
    """存档已隔离。"""


def validate(data: dict):
    if not isinstance(data, dict):
        raise ValueError
    for key in ("round_self", "is_start", "is_robot_game", "hidden"):
        if type(data[key]) is not bool:
            raise ValueError
    for key in ("player_id", "player_id2", "match_id"):
        if not isinstance(data[key], str):
            raise ValueError
    if not data["match_id"] or not data["player_id"] or (data["is_start"] and not data["player_id2"]):
        raise ValueError
    for key in ("player_name", "player_name2"):
        if not data.get(key):
            data[key] = data["player_id" if key == "player_name" else "player_id2"]
        if not isinstance(data[key], str):
            raise ValueError
    for key in ("round_num", "revision", "lives", "enemy_lives", "weapon_all"):
        if type(data[key]) is not int or data[key] < (0 if key == "revision" else 1):
            raise ValueError
    rounds = data["weapon_if"]
    if not isinstance(rounds, list) or len(rounds) != data["weapon_all"] or not all(type(x) is bool for x in rounds):
        raise ValueError
    if data["revealed"] is not None and data["revealed"] is not rounds[0]:
        raise ValueError
    for side in ("items", "eneny_items"):
        if not isinstance(data[side], dict):
            raise ValueError
        for key in ("knife", "handcuffs", "cigarettes", "glass", "drink"):
            n = data[side][key]
            if type(n) is not int or n < 0:
                raise ValueError
    choice = data["one_choice"]
    if choice["damage"] not in (1, 2) or choice["skip"] not in (0, 1, 2):
        raise ValueError


def atomic_json(path, game_data):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(game_data, ensure_ascii=False, indent=4)
    with NamedTemporaryFile(delete=False, dir=path.parent) as f:
        temp = Path(f.name)
    try:
        temp.write_text(data, encoding="utf8")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class LocalData:
    """本地数据"""

    _locks = WeakValueDictionary()

    @classmethod
    def lock(cls, key: str) -> asyncio.Lock:
        """锁覆盖完整的读、校验、结算和保存，不覆盖聊天等待。"""
        return cls._locks.setdefault(key, asyncio.Lock())

    @classmethod
    async def new_data(cls, game_id: str, session: Session, is_robot_game: bool):
        weapon_size = random.randint(2, 8)
        game_data = {
            "first": game_id,
            "invited": "",
            "initial_hp": 3,
            "moves": [],
            "match_id": uuid4().hex,
            "revision": 0,
            "hidden": False,
            "revealed": None,
            "is_robot_game": is_robot_game,
            "is_start": False,
            "player_id": game_id,
            "player_id2": "",
            "player_name": (session.user.nick or session.user.name or game_id),
            "player_name2": "",
            "round_num": 1,
            "round_self": True,
            "lives": 3,
            "enemy_lives": 3,
            "weapon_all": weapon_size,
            "weapon_if": magazine(weapon_size),
            "items": {
                "knife": 0,
                "handcuffs": 0,
                "cigarettes": 0,
                "glass": 0,
                "drink": 0,
            },
            "eneny_items": {
                "knife": 0,
                "handcuffs": 0,
                "cigarettes": 0,
                "glass": 0,
                "drink": 0,
            },
            "one_choice": {
                "damage": 1,
                "skip": 0,
            },
        }
        return cast("GameData", game_data)

    @staticmethod
    def path(session_uid: str) -> Path:
        return Path(config.br_path) / "player" / f"{session_uid}.json"

    @classmethod
    async def read_data(cls, session_uid: str, *, quarantine=True) -> GameData:
        path = cls.path(session_uid)
        try:
            data = json.loads(path.read_text("utf8"))
            if not isinstance(data, dict):
                raise ValueError
            if "match_id" not in data:
                data["match_id"] = f"legacy-{path.stat().st_mtime_ns}"
            data.setdefault("round_num", 1)
            data.setdefault("revision", 0)
            data.setdefault("hidden", False)
            data.setdefault("revealed", None)
            data.setdefault("first", data["player_id"])
            data.setdefault("invited", "")
            data.setdefault("initial_hp", min(8, max(data["lives"], data["enemy_lives"])))
            data.setdefault("moves", [])
            validate(data)
            if not isinstance(data["moves"], list) or not all(isinstance(x, str) for x in data["moves"]):
                raise ValueError
            if type(data["initial_hp"]) is not int or not 1 <= data["initial_hp"] <= 8:
                raise ValueError
            if not isinstance(data["invited"], str):
                raise ValueError
            if data["invited"] and (data["is_start"] or data["player_id2"] or data["invited"] == data["player_id"]):
                raise ValueError
            if not data["first"] or data["first"] not in (data["player_id"], data["player_id2"], data["invited"]):
                raise ValueError
            return data
        except (ValueError, KeyError, TypeError) as exc:
            if not quarantine:
                raise CorruptSave("存档损坏") from exc
            backup = path.parent.parent / "backup"
            backup.mkdir(parents=True, exist_ok=True)
            path.rename(backup / f"{path.stem}-{uuid4().hex}.json")
            raise CorruptSave("存档损坏，原文件已备份，请重新开始。") from exc

    @classmethod
    def expired(cls, key, data):
        limit = config.br_expire_seconds if data["is_start"] else config.br_wait_seconds
        return limit > 0 and time.time() - cls.path(key).stat().st_mtime >= limit

    @classmethod
    async def current(cls, key):
        try:
            from .history import History

            data = await cls.read_data(key)
            if cls.expired(key, data) or (
                data["is_start"] and History.load(key)["last"].get("match_id") == data["match_id"]
            ):
                # 若战绩已落盘、清档前进程退出，重启后不再结算同一局。
                await cls.delete_data(key)
                return None
            return data
        except FileNotFoundError:
            return None

    @classmethod
    async def save_data(cls, session_uid: str, game_data: GameData):
        path = cls.path(session_uid)
        atomic_json(path, game_data)

    @classmethod
    async def delete_data(cls, session_uid: str):
        cls.path(session_uid).unlink(missing_ok=True)

    @classmethod
    async def switch_life(
        cls,
        game_data: GameData,
        session_uid: str,
        player_lives: int,
    ):
        if not 1 <= player_lives <= 8:
            raise ValueError("血量范围为1-8")
        game_data["initial_hp"] = player_lives
        game_data["lives"] = player_lives
        game_data["enemy_lives"] = player_lives
        await LocalData.save_data(session_uid, game_data)
