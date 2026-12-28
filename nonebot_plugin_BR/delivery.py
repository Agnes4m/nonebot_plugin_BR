"""Capture state before dispatching work to the rendering thread."""
import asyncio

from nonebot.log import logger
from nonebot.matcher import current_bot

from .config import config


async def publish(matcher, text, view, *args):
    if not config.br_images or not view:
        return await matcher.send(text)
    try:
        bot = current_bot.get()
    except LookupError:
        return await matcher.send(text)
    try:
        from . import panel
        renderer = {"board": panel.board, "result": panel.result, "ranking": panel.ranking}[view]
        image = await asyncio.to_thread(renderer, *args)
        if bot.adapter.get_name() == "OneBot V11":
            from nonebot.adapters.onebot.v11 import MessageSegment
            return await matcher.send(MessageSegment.image(image))
        from nonebot import get_plugin
        if get_plugin("nonebot_plugin_alconna"):
            from nonebot_plugin_alconna import UniMessage
            return await UniMessage.image(raw=image).send()
    except Exception as exc:
        logger.warning(f"BR 图片不可用，回退文字：{type(exc).__name__}")
    return await matcher.send(text)
