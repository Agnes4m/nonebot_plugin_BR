"""群内战绩与最近一局复盘，在房间锁内提交。"""
import json
from pathlib import Path

from .config import config
from .storage import atomic_json


class History:
    @staticmethod
    def path(key):
        return Path(config.br_path) / "history" / f"{key}.json"

    @classmethod
    def load(cls, key):
        try:
            book = json.loads(cls.path(key).read_text("utf8"))
            if not isinstance(book, dict) or not all(isinstance(book.get(k), dict) for k in ("ai", "pvp", "last")):
                raise ValueError
            return book
        except FileNotFoundError:
            return {"ai": {}, "pvp": {}, "last": {}}
        except ValueError as exc:
            raise ValueError("战绩数据异常，已保留原文件，请联系管理员") from exc

    @classmethod
    def record(cls, key, d, winner, reason, frame=None):
        book = cls.load(key)
        if book["last"].get("match_id") == d["match_id"]:
            return book["last"]["summary"]
        ids = [d["player_id"], d["player_id2"]]
        names = [d["player_name"], d["player_name2"]]
        ai = d["is_robot_game"]
        table = book["ai" if ai else "pvp"]
        for uid, name in zip(ids[:1] if ai else ids, names):
            stat = table.setdefault(uid, {"wins": 0, "losses": 0})
            stat["name"] = name
            stat["wins" if uid == winner else "losses"] += 1
        shots = d["round_num"] - 1
        mode = "人机" if ai else "双人"
        summary = (f"{mode}局 · {reason} · {shots} 次开枪\n"
                   f"{names[0]} {max(0,d['lives'])}  vs  {max(0,d['enemy_lives'])} {names[1]}\n"
                   f"胜者：{names[ids.index(winner)]}")
        if book["last"]:
            book["previous"] = [book["last"], *book.get("previous", [])[:8]]
        book["last"] = dict(match_id=d["match_id"], ids=ids, names=names, ai=ai,
                            first=d["first"], hp=d["initial_hp"], summary=summary,
                            moves=d["moves"][-12:])
        atomic_json(cls.path(key), book)
        if frame is not None:
            frame.update(book["last"])
        return summary

    @classmethod
    def replay(cls, key, index=1):
        book = cls.load(key)
        games = [book["last"], *book.get("previous", [])]
        if not 1 <= index <= len(games):
            raise ValueError("没有这场记录，br复盘 1 为最近一局，最多保留 10 局")
        return games[index - 1]

    @classmethod
    def review(cls, key, last=None):
        if last is None:
            last = cls.load(key)["last"]
        if not last:
            return "暂无已结算的对局"
        return "\n".join([last["summary"], "最近行动（最多 12 条）", *last["moves"], "发送 br再战 可再来一局"])

    @classmethod
    def standings(cls, key, player):
        book = cls.load(key)
        sections = []
        for mode, label in (("pvp", "双人"), ("ai", "人机")):
            rows = sorted(book[mode].items(), key=lambda pair: (-pair[1]["wins"], pair[1]["losses"]))
            selected = [(rank, uid, row) for rank, (uid, row) in enumerate(rows, 1)
                        if rank <= 5 or uid == player]
            sections.append((label, selected))
        return sections

    @classmethod
    def scores(cls, key, player, sections=None):
        lines = ["本会话战绩 · 按胜场排序"]
        for label, rows in sections or cls.standings(key, player):
            lines.append(label if rows else label + " · 暂无记录")
            for rank, uid, row in rows:
                wins, lost = row["wins"], row["losses"]
                mark = "（你）" if uid == player else ""
                lines.append(f"{rank}. {row['name']}{mark}  {wins}胜 {lost}负  {wins/(wins+lost):.0%}")
        return "\n".join(lines)

    @classmethod
    def reset(cls, key):
        cls.path(key).unlink(missing_ok=True)
