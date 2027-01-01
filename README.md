<!-- markdownlint-disable MD026 MD031 MD033 MD036 MD041 MD046 MD051 MD050-->
<div align="center">
  <img src="https://raw.githubusercontent.com/Agnes4m/nonebot_plugin_l4d2_server/main/image/logo.png" width="180" height="180"  alt="AgnesDigitalLogo">
  <br>
  <p><img src="https://s2.loli.net/2022/06/16/xsVUGRrkbn1ljTD.png" width="240" alt="NoneBotPluginText"></p>
</div>

<div align="center">

__✨基于nonebot2框架的插件，实现交互游戏恶魔轮盘赌✨__

<a href="https://github.com/Agnes4m/nonebot_plugin_BR/stargazers">
        <img alt="GitHub stars" src="https://img.shields.io/github/stars/Agnes4m/nonebot_plugin_BR" alt="stars">
</a>
<a href="https://github.com/Agnes4m/nonebot_plugin_BR/issues">
        <img alt="GitHub issues" src="https://img.shields.io/github/issues/Agnes4m/nonebot_plugin_BR" alt="issues">
</a>
<a href="https://jq.qq.com/?_wv=1027&k=HdjoCcAe">
        <img src="https://img.shields.io/badge/QQ%E7%BE%A4-399365126-orange?style=flat-square" alt="QQ Chat Group">
</a>
<a href="https://pypi.python.org/pypi/nonebot_plugin_BR">
        <img src="https://img.shields.io/pypi/v/nonebot_plugin_BR.svg" alt="pypi">
</a>
    <img src="https://img.shields.io/badge/python-3.9+-blue.svg" alt="python">
    <img src="https://img.shields.io/badge/nonebot-2.1.0+-red.svg" alt="NoneBot">
</div>

## 说明

本项目用于以交互形式完成游戏玩法恶魔轮盘赌(Buckshot Roulette)的玩法，可以在群聊中使用，一个群同时只能存在一场对局

由于“赌”在国内部分平台是被封禁的，所以文案均改为“恶魔轮盘”

## 安装

以下提到的方法 任选**其一**即可

<details open>
<summary>[推荐] 使用 nb-cli 安装</summary>
在 nonebot2 项目的根目录下打开命令行并进入虚拟环境, 输入以下指令即可安装

```bash
nb plugin install nonebot_plugin_BR
```

</details>

<details>
<summary>使用包管理器安装</summary>
在 nonebot2 项目的插件目录下, 打开命令行, 根据你使用的包管理器, 输入相应的安装命令

<details>
<summary>pip</summary>

```bash
pip install nonebot_plugin_BR
```

</details>
<details>
<summary>pdm</summary>

```bash
pdm add nonebot_plugin_BR
```

</details>
<details>
<summary>poetry</summary>

```bash
poetry add nonebot_plugin_BR
```

</details>
<details>
<summary>conda</summary>

```bash
conda install nonebot_plugin_BR
```

</details>
</details>

## 0.1.1 · 一局怎么玩

| 阶段 | 指令 | 结果 |
| --- | --- | --- |
| 了解规则 | `br帮助`、`br道具` | 查看流程、道具效果和胜负条件 |
| 双人建房 | `br开始` → 另一人 `br加入` | 每个会话只允许一局，加入不会误建新房 |
| 候场 | `br设置血量 3`、`br取消` | 开始前可设置双方 1～8 点初始血量或取消 |
| 确定先手 | `开枪` | 双人局首次只分配道具、决定先手，不消耗弹药 |
| 人机模式 | `br人机` | 直接开始，玩家先手 |
| 行动 | `开枪 1`、`开枪 2` | 1 选对方，2 选自己。省略目标时有 120 秒回复，超时本次不结算 |
| 道具 | `使用 刀` 或 `使用道具 刀` | 使用后仍由自己行动 |
| 中途返回 | `br当前状态`、`br继续` | 查看状态或接续已有对局，轮到电脑时用后者恢复 |
| 离开 | `br认输`、`结束游戏` | 认输计负。玩家或超级用户中止对局不计分 |
| 赛后 | `br战绩`、`br复盘` | 查看本群双人和人机分榜，用 `br复盘 2` 回看倒数第二局，保留最近 10 局各 12 条行动 |
| 再战 | `br再战`、`br拒绝` | 双人局由一方邀请，原对手也发送 `br再战` 才开始，沿用初始血量并交换先手。人机局直接重开 |

### 回合规则

- 血量先归零的一方落败。自选空弹保留行动权，其他情况轮到对方。每轮弹药耗尽时重新装填并分配道具，每人最多持有 8 件。
- 刀让下一枪的实弹伤害变为 2，空弹也会消耗刀的效果。手铐跳过对手下一次行动，自选空弹不会提前消耗手铐。两种效果不可重复叠加。
- 香烟恢复 1 点血量。放大镜公开当前一发。饮料退掉一发后，实弹数保持未知直到重新装填。
- 等待选择目标时，仍可查询状态或使用道具。局面变化后旧选择自动失效。

### 计分和存档

双人局双方各记一次胜或负，人机局只统计真人。按胜场降序、负场升序展示前五名以及本人。正常结束或认输才更新战绩与复盘。超级用户可在房间空闲时发送 `br重置战绩 确认`，清除本会话的战绩及复盘。

数据默认写入 `data/br`，其中 `player` 保存当前局，`history` 保存战绩和上局复盘，`backup` 保存损坏的对局文件。旧档缺少先手信息时默认按玩家一处理，初始血量按双方当前较高值估算，最多 8 点。支持单 Bot 进程内多群并发，请勿让多个进程共享写入同一目录。

### 环境变量

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| `BR_PATH` | `data/br` | 数据目录 |
| `BR_WAIT_SECONDS` | 300 | 等待加入、等待先手和再战邀请的时限。加入或调整血量后重新计时 |
| `BR_EXPIRE_SECONDS` | 1800 | 对局无操作时释放房间，不计胜负，0 关闭。重启后首次访问检查过期时间 |
| `BR_IDLE_SECONDS` | 180 | 对局闲置提醒，每次操作后最多一次，不自动判负 |

两项计时设为 0 分别关闭。重启后不会补发离线期间的提醒，下一次操作检查候场过期时间，发送 `br继续` 可重新启动进行中对局的提醒。

## 图片面板

默认使用 Pillow 本地绘制。开局、行动、`br当前状态` 和 `br继续` 显示对战面板。人机连续行动时，中间步骤只发简短记录，交还行动权或终局时发图。面板中的最近行动由新到旧排列，复盘按时间顺序排列。

| 对战 | 结算 |
| --- | --- |
| ![对战面板](./res/board.png) | ![结算](./res/result.png) |
| **br战绩** | **br复盘** |
| ![战绩榜](./res/ranking.png) | ![复盘](./res/review.png) |

[查看退弹后的隐藏状态示例](./res/hidden.png)

以上均为模拟数据。绘制无需联网，无需读取 res 中的素材。

- `BR_IMAGES=false` 关闭图片，使用文字消息。
- `BR_FONT` 可指定本地中文字体文件的绝对路径。默认查找微软雅黑、Noto Sans CJK、文泉驿微米黑或苹方。Linux 可安装 fonts-noto-cjk。
- OneBot V11 直接发送图片。其他适配器尝试通过已加载的 nonebot_plugin_alconna 发送。找不到字体、发送失败或不支持图片时回退文字。

## 🙈 其他

- 本项目仅供学习使用，请勿用于商业用途，喜欢该项目可以Star或者提供PR
- [爱发电](https://ifdian.net/a/agnes_digital/plan)
- [加入群聊](https://jq.qq.com/?_wv=1027&k=HdjoCcAe)

## 离线测试

在安装插件依赖和 OneBot V11 适配器的环境中，从仓库根目录运行 `python test_local.py -v`。测试使用临时目录和模拟数据。
