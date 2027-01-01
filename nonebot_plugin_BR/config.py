from pathlib import Path

from nonebot import get_plugin_config
from pydantic import BaseModel, Field


class ConfigModel(BaseModel):
    """基本配置"""

    br_images: bool = True
    br_font: str = ""
    br_wait_seconds: int = Field(300, ge=0)
    br_idle_seconds: int = Field(180, ge=0)
    br_expire_seconds: int = Field(1800, ge=0)
    br_path: str = str(Path("data/br"))
    """数据位置"""


config = get_plugin_config(ConfigModel)
