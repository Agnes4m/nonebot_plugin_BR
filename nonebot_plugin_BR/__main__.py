from nonebot import on_command
from nonebot.adapters import Bot, Event, Message
from nonebot.matcher import Matcher
from nonebot.params import CommandArg
from nonebot.permission import SUPERUSER
from nonebot.typing import T_State
from nonebot_plugin_session import EventSession, SessionIdType
from nonebot_plugin_uninfo import Session, UniSession
from nonebot_plugin_waiter import prompt

from .action import Action
from .history import History
from .delivery import publish
from .config import config
from .timers import arm
from .game import Game
from .robot import ai_action
from .storage import CorruptSave, LocalData
from .weapon import ITEMS

br_help = on_command("br help", aliases={"BR HELP", "Br Help", "br帮助"}, priority=2, block=True)
br_start = on_command("br开始", priority=2, block=True)
enter = on_command("br加入", aliases={"br进入", "br准备"}, priority=2, block=True)
again = on_command("br再战", priority=2, block=True)
resume = on_command("br继续", priority=2, block=True)
robot_game = on_command("br人机对战", aliases={"br人机", "brai"}, priority=2, block=True)


@br_help.handle()
async def help_game(matcher: Matcher):
    await matcher.finish(
        "br开始 / br加入 · 创建或加入双人局\nbr人机 · 单人对战\n"
        "br设置血量 3 · 双人局确定先手前设置 1～8 点血量\n"
        "开枪 · 双人局首次只确定先手，之后可选目标\n"
        "开枪 1 · 对方    开枪 2 · 自己\n"
        "使用 刀 / 手铐 / 香烟 / 放大镜 / 饮料\n"
        "br当前状态 · 查询    br继续 · 续局    br道具 · 效果说明\n"
        "br取消 · 取消候场    br认输 · 计负    结束游戏 · 中止不计分\n"
        "br战绩 · 本群榜单    br复盘 1~10 · 历史对局    br再战 / br拒绝 · 再战邀请"
    )


async def game_rule(event: Event, session: EventSession, state: T_State = None):
    key = session.get_id(SessionIdType.GROUP)
    # 指令规则不移动坏档。仅在实际操作房间时才执行恢复。
    if not LocalData.path(key).is_file():
        return False
    try:
        data = await LocalData.read_data(key, quarantine=False)
    except FileNotFoundError:
        return False
    except CorruptSave:
        return True
    if state is not None:
        state["br_version"] = Game.version(data)
    return event.get_user_id() in (data["player_id"], data["player_id2"])


game_shut = on_command("开枪", rule=game_rule)
swich_life = on_command("br设置血量", rule=game_rule)
use_itme = on_command("使用", aliases={"使用道具"}, rule=game_rule)
search_game = on_command("br当前状态", rule=game_rule)
game_end = on_command("结束游戏")


def deadline():
    return f"（{config.br_wait_seconds} 秒内有效）" if config.br_wait_seconds else ""


async def rematch(key, player, profile):
    last = History.load(key)["last"]
    if not last or player not in last["ids"]:
        raise ValueError("只有上一局的玩家可以发起再战")
    data = await LocalData.new_data(player, profile, last["ai"])
    data["lives"] = data["enemy_lives"] = data["initial_hp"] = last["hp"]
    if last["ai"]:
        data.update(player_id2="gemini_ai", player_name2="电脑对手")
        return data, await Game.begin(data, key, player)
    other = 1 - last["ids"].index(player)
    data["invited"] = last["ids"][other]
    data["first"] = last["ids"][1 - last["ids"].index(last["first"])]
    await LocalData.save_data(key, data)
    return data, f"已邀请 {last['names'][other]} 再战，双方交换先手。请对方发送 br再战 或 br拒绝。{deadline()}"


async def room(key, player, profile, mode):
    async with LocalData.lock(key):
        data = await LocalData.current(key)
        if data is None:
            if mode == "again":
                return await rematch(key, player, profile)
            if mode == "enter":
                raise ValueError("当前没有等待加入的房间，发送 br开始 建房")
            if mode == "resume":
                raise ValueError("没有可继续的对局")
            data = await LocalData.new_data(player, profile, mode == "robot")
            if mode == "robot":
                data.update(player_id2="gemini_ai", player_name2="电脑对手")
                return data, await Game.begin(data, key, player)
            await LocalData.save_data(key, data)
            return data, f"{data['player_name']} 已创建对局，请另一位玩家发送“br加入”{deadline()}，可用 br取消 取消候场"
        if mode == "robot":
            raise ValueError("已有对局，请发送“br继续”或先结束游戏")
        if data["invited"]:
            if mode == "again" and player == data["invited"]:
                data.update(player_id2=player, player_name2=profile.user.nick or profile.user.name or player, invited="")
                return data, await Game.begin(data, key, data["first"])
            if player == data["player_id"] or player == data["invited"]:
                raise ValueError("等待原对手发送 br再战 或 br拒绝，发起人可用 br取消")
            raise ValueError("当前为原对手保留的再战房间")
        if mode == "again":
            raise ValueError("当前已有对局，结束后才可再战")
        if player in (data["player_id"], data["player_id2"]):
            status = await Game.state(data, key, read=True)
            return data, status["msg"]
        if mode in ("resume", "create"):
            raise ValueError("已有房间。请用 br加入 参与对局")
        if data["player_id2"]:
            raise ValueError("本群对局已满")
        data["player_id2"] = player
        data["player_name2"] = profile.user.nick or profile.user.name or player
        data["revision"] += 1
        await LocalData.save_data(key, data)
        return data, f"双人局已就绪，可用“br设置血量 3”。首次发送“开枪”仅决定先手。{deadline()}"


async def ai_do(game_data, state_data, matcher, session_uid, session):
    while game_data["is_robot_game"] and game_data["is_start"] and not game_data["round_self"]:
        try:
            frame = {}
            updated, text, finished = await Game.play(
                session_uid, Game.actor(game_data), Game.version(game_data), ai_action(game_data), frame
            )
        except CorruptSave as exc:
            await matcher.send(str(exc))
            return
        except ValueError:
            return
        game_data.update(updated)
        if session is not None:
            arm(session_uid, None if finished else updated, session)
        if not finished and not updated["round_self"]:
            await matcher.send(updated["moves"][-1])
            continue
        await publish(matcher, text, "result" if finished else "board", frame if finished else updated)
        if finished:
            return


def bind_room(command, mode):
    @command.handle()
    async def handle(event: Event, matcher: Matcher, session: EventSession, profile: Session = UniSession()):
        key = session.get_id(SessionIdType.GROUP)
        try:
            data, text = await room(key, event.get_user_id(), profile, mode)
        except ValueError as exc:
            await matcher.finish(str(exc))
            return
        arm(key, data, event)
        await publish(matcher, text, "board" if data["is_start"] else None, data)
        await ai_do(data, None, matcher, key, event)


bind_room(br_start, "create")
bind_room(enter, "enter")
bind_room(again, "again")
bind_room(robot_game, "robot")
bind_room(resume, "resume")


async def target_reply(event: Event):
    return event.get_message().extract_plain_text().strip() in ("1", "2")


_pending = set()


async def choose_target(key, version, player):
    marker = (key, version, player)
    if marker in _pending:
        raise ValueError("正在等待选择目标，请回复 1 或 2")
    async def still_current(event: Event):
        if not await target_reply(event) or event.get_user_id() != player:
            return False
        try:
            current = await LocalData.read_data(key, quarantine=False)
        except (FileNotFoundError, CorruptSave):
            return False
        return Game.version(current) == version and Game.actor(current) == player

    _pending.add(marker)
    try:
        response = await prompt("请输入目标：1 对方，2 自己", timeout=120, rule=still_current)
    finally:
        _pending.discard(marker)
    if response is None:
        raise ValueError("选择超时，本次未开枪")
    return response.extract_plain_text().strip()


def bind_action(command, kind):
    @command.handle()
    async def handle(event: Event, matcher: Matcher, session: EventSession, state: T_State, args: Message = CommandArg()):
        key = session.get_id(SessionIdType.GROUP)
        player = event.get_user_id()
        arg = args.extract_plain_text().strip()
        try:
            async with LocalData.lock(key):
                data = await LocalData.current(key)
                if not data:
                    raise ValueError("房间已结束或超时，请重新建房")
                version = state.get("br_version", Game.version(data))
                Game.check(data, player, version)
            if kind == "开枪" and data["is_start"] and not arg:
                arg = await choose_target(key, version, player)
            if kind == "使用":
                arg = ITEMS.get(arg.removeprefix("道具").strip(), "")
                if not arg:
                    raise ValueError("无效道具，可选刀、手铐、香烟、放大镜、饮料")
            frame = {}
            updated, text, finished = await Game.play(key, player, version, Action(kind, arg), frame)
        except ValueError as exc:
            await matcher.finish(str(exc))
            return
        arm(key, None if finished else updated, event)
        if not finished and updated["is_robot_game"] and not updated["round_self"]:
            await matcher.send(updated["moves"][-1] + "，轮到电脑")
        else:
            await publish(matcher, text, "result" if finished else "board", frame if finished else updated)
        if not finished:
            await ai_do(updated, None, matcher, key, event)


bind_action(game_shut, "开枪")
bind_action(use_itme, "使用")


async def control(key, player, mode, arg="", admin=False, expected=None, frame=None):
    async with LocalData.lock(key):
        data = await LocalData.current(key)
        if not data:
            return None if mode == "end" else "当前没有可操作的房间，发送 br开始 或 br人机"
        if expected is not None and expected != Game.version(data):
            raise ValueError("对局已变化，请重新操作")
        if mode == "decline":
            if not data["invited"] or player != data["invited"]:
                raise ValueError("你没有待处理的再战邀请")
            await LocalData.delete_data(key)
            return "已拒绝再战，房间已释放"
        if player not in (data["player_id"], data["player_id2"]) and not (mode == "end" and admin):
            raise ValueError("你没有权限操作此对局")
        if mode == "cancel":
            if data["is_start"]:
                raise ValueError("已开局，可用 br认输 或 结束游戏")
            await LocalData.delete_data(key)
            return "已取消候场，不计战绩"
        if mode == "resign":
            if not data["is_start"]:
                raise ValueError("还未开始，请用 br取消")
            winner = data["player_id2"] if player == data["player_id"] else data["player_id"]
            data["moves"].append(data["player_name" if player == data["player_id"] else "player_name2"] + " 认输")
            result = History.record(key, data, winner, "认输", frame)
            await LocalData.delete_data(key)
            return result + "\nbr复盘 · br战绩 · br再战"
        if mode == "end":
            await LocalData.delete_data(key)
            return "恶魔轮盘游戏已结束"
        if mode == "hp":
            if data["invited"]:
                raise ValueError("再战沿用上局初始血量")
            if data["is_start"]:
                raise ValueError("游戏已开始，无法修改血量")
            if not arg.isdecimal() or len(arg) > 3:
                raise ValueError("请发送“br设置血量 3”，血量范围 1～8")
            data["revision"] += 1
            await LocalData.switch_life(data, key, int(arg))
            return f"双方血量已设置为 {int(arg)}"
        if frame is not None and data["is_start"]:
            frame.update(data)
        return (await Game.state(data, key, read=True))["msg"]


def bind_control(command, mode):
    @command.handle()
    async def handle(bot: Bot, event: Event, matcher: Matcher, session: EventSession, state: T_State, args: Message = CommandArg()):
        key = session.get_id(SessionIdType.GROUP)
        admin = mode == "end" and await SUPERUSER(bot, event)
        try:
            frame = {}
            text = await control(key, event.get_user_id(), mode, args.extract_plain_text().strip(), admin, state.get("br_version"), frame)
        except ValueError as exc:
            await matcher.finish(str(exc))
            return
        if text and mode in ("end", "cancel", "resign", "decline"):
            arm(key, None, event)
        if text and mode == "hp":
            async with LocalData.lock(key):
                arm(key, await LocalData.current(key), event)
        if frame:
            await publish(matcher, text, "result" if mode == "resign" else "board", frame)
        elif text:
            await matcher.finish(text)


bind_control(game_end, "end")
bind_control(swich_life, "hp")
bind_control(search_game, "status")

bind_control(on_command("br取消"), "cancel")
bind_control(on_command("br拒绝"), "decline")
bind_control(on_command("br认输", rule=game_rule), "resign")

scores = on_command("br战绩", aliases={"br排行"})
review = on_command("br复盘")
reset = on_command("br重置战绩", permission=SUPERUSER)
items_help = on_command("br道具", aliases={"br规则"})


@items_help.handle()
async def explain(matcher: Matcher):
    await matcher.finish(
        "双方轮流行动，血量先归零的一方落败。对自己遇空弹可继续行动。\n"
        "使用道具不交出回合，每人最多持有 8 件。\n"
        "刀 · 下一枪实弹伤害为 2，空弹也消耗效果\n"
        "手铐 · 跳过对手下一次行动\n香烟 · 恢复 1 点血量\n"
        "放大镜 · 公开当前一发\n饮料 · 退掉一发，剩余实弹数隐藏至重装"
    )


@scores.handle()
async def show_scores(event: Event, session: EventSession, matcher: Matcher):
    key = session.get_id(SessionIdType.GROUP)
    player = event.get_user_id()
    try:
        sections = History.standings(key, player)
        text = History.scores(key, player, sections)
    except ValueError as exc:
        await matcher.finish(str(exc))
        return
    await publish(matcher, text, "ranking", sections, player)


@review.handle()
async def show_review(session: EventSession, matcher: Matcher, args: Message = CommandArg()):
    key = session.get_id(SessionIdType.GROUP)
    try:
        raw = args.extract_plain_text().strip() or "1"
        if not raw.isdecimal() or len(raw) > 2:
            raise ValueError("用法：br复盘 [1~10]")
        last = History.replay(key, int(raw))
        text = History.review(key, last)
    except ValueError as exc:
        await matcher.finish(str(exc))
        return
    await publish(matcher, text, "result" if last else None, last, True)


@reset.handle()
async def clear_scores(session: EventSession, matcher: Matcher, args: Message = CommandArg()):
    if args.extract_plain_text().strip() != "确认":
        await matcher.finish("将清空本群双人、人机战绩和上局复盘。请发送 br重置战绩 确认")
        return
    key = session.get_id(SessionIdType.GROUP)
    async with LocalData.lock(key):
        if LocalData.path(key).exists():
            text = "请先结束当前房间，再重置战绩"
        else:
            History.reset(key)
            text = "已重置本群战绩和复盘"
    await matcher.finish(text)
