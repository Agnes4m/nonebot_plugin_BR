"""每个会话只保留一个计时器。存档的修改时间用于重启后判断候场期限。"""
import asyncio
import time

from nonebot.log import logger
from nonebot.matcher import current_bot

from .config import config
from .game import Game
from .storage import LocalData

_timers = {}


async def remind(key, version, bot, event, delay):
    await asyncio.sleep(delay)
    async with LocalData.lock(key):
        data = await LocalData.read_data(key, quarantine=False)
        if Game.version(data) != version:
            return
        if not data["is_start"]:
            if not LocalData.expired(key, data):
                return
            await LocalData.delete_data(key)
            msg = "候场已超时，房间已释放，不计战绩。发送 br开始 可重新建房。"
        elif data["is_robot_game"] and not data["round_self"]:
            msg = "电脑回合待继续，发送 br继续 恢复对局。"
        else:
            name = data["player_name" if data["round_self"] else "player_name2"]
            msg = f"轮到 {name} 了。发送 br继续 查看局面，或发送 br认输。"
    await bot.send(event, msg)


def arm(key, data, event):
    if old := _timers.pop(key, None):
        old.cancel()
    if not data:
        return
    delay = config.br_idle_seconds if data["is_start"] else config.br_wait_seconds
    if not delay and not (data["is_start"] and config.br_expire_seconds):
        return
    try:
        bot = current_bot.get()
        if not data["is_start"]:
            delay = max(0, delay + LocalData.path(key).stat().st_mtime - time.time())
    except (LookupError, FileNotFoundError):
        return

    version = Game.version(data)

    async def run():
        try:
            if not data["is_start"]:
                await remind(key, version, bot, event, delay)
                return
            modified = LocalData.path(key).stat().st_mtime
            limit = config.br_expire_seconds
            if delay and (not limit or delay < limit) and modified + delay >= time.time():
                try:
                    await remind(key, version, bot, event, max(0, modified + delay - time.time()))
                except Exception as exc:
                    logger.warning(f"BR 提醒失败：{type(exc).__name__}")
            if limit:
                await asyncio.sleep(max(0, modified + limit - time.time()))
                async with LocalData.lock(key):
                    saved = await LocalData.read_data(key, quarantine=False)
                    if Game.version(saved) != version or not LocalData.expired(key, saved):
                        return
                    await LocalData.delete_data(key)
                await bot.send(event, "对局长时间无人操作，房间已释放，不计胜负。")
        except FileNotFoundError:
            pass
        except Exception as exc:
            logger.warning(f"BR 提醒未发送：{type(exc).__name__}")
        finally:
            if _timers.get(key) is asyncio.current_task():
                _timers.pop(key, None)

    _timers[key] = asyncio.create_task(run())
