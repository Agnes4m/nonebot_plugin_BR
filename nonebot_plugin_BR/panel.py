"""Pillow panels for the public BR game state. No network assets."""
import math
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import config
from .weapon import ITEMS

BG = "#0D131F"
PANEL = "#182333"
EDGE = "#2D3B50"
INK = "#F3F6FC"
MUTE = "#A7B8CE"
GOLD = "#FFCE69"
MINT = "#56E7C5"
PINK = "#FFA097"
BLUE = "#92AEFF"


@lru_cache(maxsize=48)
def font(size, bold, custom):
    paths = [custom, "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
             "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
             "/System/Library/Fonts/PingFang.ttc"]
    for path in paths:
        if path and Path(path).is_file():
            return ImageFont.truetype(path, size, index=2 if "NotoSansCJK-" in path else 0)
    raise OSError("BR_FONT 需要指向中文字体")


def clean(value):
    return str(value).replace("\n", " ").replace("\r", " ").strip()[:300]


def clip(value, f, width):
    text = clean(value)
    if f.getlength(text) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if f.getlength(text[:mid] + "…") <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + "…"


class Sheet:
    def __init__(self, height, heading, section, tag):
        self.im = Image.new("RGB", (960, height), BG)
        self.d = d = ImageDraw.Draw(self.im)
        self.height = height
        d.rectangle((0, 0, 960, 7), GOLD)
        for x in range(590, 1010, 23):
            d.line((x, 10, x-68, 132), "#162132", 3)
        for radius, color in ((39, GOLD), (31, EDGE)):
            d.ellipse((79-radius, 73-radius, 79+radius, 73+radius), outline=color, width=3)
        for i in range(6):
            a = i * math.pi / 3
            x, y = 79 + 22*math.sin(a), 73 - 22*math.cos(a)
            d.ellipse((x-7,y-7,x+7,y+7), fill=GOLD if i == 0 else MUTE)
        d.ellipse((74,68,84,78),fill=GOLD)
        self.t(141, 46, "BR   /   " + section, 19, GOLD, True)
        self.t(138, 89, heading, 39, INK, True)
        self.t(916, 77, tag, 26, INK, True, "rm", 420)

    def t(self, x, y, text, size=26, color=INK, bold=False, anchor="lm", width=905):
        f = font(size, bold, config.br_font)
        self.d.text((x,y), clip(text,f,width), font=f, fill=color, anchor=anchor)

    def box(self, x,y,w,h, fill=PANEL, outline=None, radius=18):
        self.d.rounded_rectangle((x,y,x+w,y+h), radius, fill, outline, width=2)

    def finish(self, footer):
        self.d.line((40,self.height-79,920,self.height-79), EDGE, 2)
        self.t(480,self.height-43,footer,24,MUTE,False,"mm",884)
        out = BytesIO()
        self.im.save(out, "PNG", compress_level=3)
        return out.getvalue()

    def icon(self, key, x, y, c):
        d = self.d
        def line(*pts):
            d.line([(x+a,y+b) for a,b in pts],fill=c,width=4,joint="curve")
        def ring(a,b,r):
            d.ellipse((x+a-r,y+b-r,x+a+r,y+b+r),outline=c,width=4)
        if key == "knife":
            d.polygon([(x-8,y+1),(x+17,y-17),(x+13,y-3),(x+1,y+10)],fill=c)
            line((-16,16),(-4,4))
            line((-11,-1),(1,11))
        elif key == "glass":
            ring(-4,-4,12)
            line((5,5),(17,17))
        elif key == "handcuffs":
            ring(-11,5,9)
            ring(11,-5,9)
            line((-7,-4),(-3,-12),(3,-12))
        elif key == "drink":
            d.rounded_rectangle((x-11,y-14,x+11,y+16),4,outline=c,width=3)
            line((-8,-17),(8,-17))
            line((3,-8),(-4,1),(3,1),(-3,10))
        else:
            d.rectangle((x-17,y+3,x+16,y+12),outline=c,width=3)
            line((6,3),(6,12))
            line((-14,-2),(-10,-7),(-14,-13))
            line((-4,-2),(0,-7),(-4,-13))

    def player(self, data, right):
        x = 490 if right else 36
        color = BLUE if right else MINT
        active = data["round_self"] != right
        name = data["player_name2" if right else "player_name"]
        life = data["enemy_lives" if right else "lives"]
        bag = data["eneny_items" if right else "items"]
        self.box(x,144,434,362,"#182738" if active else PANEL,color if active else EDGE)
        self.t(x+24,184,"P2" if right else "P1",26,color,True)
        self.t(x+79,184,name,30,INK,True,width=322)
        self.t(x+24,244,"生命",23,MUTE)
        self.t(x+410,244,str(life),40,color,True,"rm",130)
        slots = min(10,max(1,life,data["initial_hp"]))
        step = 392 / slots
        for i in range(slots):
            self.box(x+24+i*step,278,step-6,17,color if i<life else EDGE,radius=5)
        self.t(x+24,337,f"道具  {sum(bag.values())} / 8",22,MUTE)
        if active:
            self.box(x+268,317,142,42,color,radius=10)
            self.t(x+339,337,"当前行动",22,BG,True,"mm")
        for i,(label,key) in enumerate(ITEMS.items()):
            center = x+61+i*78
            n = bag[key]
            self.box(center-34,374,68,108,"#101B2A",color if n else EDGE,radius=12)
            self.icon(key,center,401,color if n else "#52637A")
            self.t(center,437,label,19,INK if n else MUTE,False,"mm")
            self.t(center,465,str(n),22,color if n else "#8191AB",True,"mm")


def board(data):
    mode = "人机" if data["is_robot_game"] else "双人"
    s = Sheet(1040,"恶魔轮盘","MATCH",f"{mode}对局    /    第 {data['round_num']:02} 回合")
    s.player(data,False)
    s.player(data,True)
    s.box(36,528,888,188)
    total = data["weapon_all"]
    live = None if data["hidden"] else sum(data["weapon_if"])
    known = data.get("revealed")
    s.t(62,571,"剩余弹药",26,INK,True)
    s.t(62,639,total,60,GOLD,True)
    s.t(126,649,"发",25,MUTE)
    for i,(title,n,color) in enumerate([("实弹",live,PINK),("空弹",None if live is None else total-live,BLUE)]):
        x = 288 + 149*i
        s.t(x,573,title,24,MUTE,False,"mm")
        s.t(x,638,n if n is not None else "?",44,color,True,"mm")
    s.d.line((531,559,531,681),EDGE,2)
    s.t(569,575,"当前一发",22,MUTE)
    s.t(893,575,"未查看" if known is None else ("实弹" if known else "空弹"),
        25,INK if known is None else GOLD,True,"rm")
    effects = []
    if data["one_choice"]["damage"] == 2:
        effects.append("伤害 ×2")
    if data["one_choice"]["skip"]:
        effects.append("手铐生效")
    s.t(569,637,"  ·  ".join(effects) or "无生效道具",25,GOLD if effects else MUTE,True,width=328)
    if live is not None:
        # Aggregate counts only. Never disclose the order of play.
        for i in range(total):
            x = 62 + i * min(42, 430 / max(1, total))
            s.box(x,682, min(32, 340 / max(1, total)), 9, PINK if i < live else BLUE, radius=4)
    if live is None:
        s.t(62,690,"退弹后隐藏弹数，重装后恢复",19,MUTE)
    s.t(41,761,"最近行动",26,INK,True)
    moves = data["moves"][-3:] or ["道具已分配，当前行动方可使用道具或直接开枪。"]
    for i,line in enumerate(reversed(moves)):
        y = 818+i*52
        s.d.ellipse((46,y-5,56,y+5),fill=GOLD if not i else EDGE)
        size = 25 if font(25,not i,config.br_font).getlength(line) <= 836 else 21
        s.t(77,y,line,size,INK if not i else MUTE,not i,width=836)
    return s.finish("开枪 1  对方     /     开枪 2  自己     /     使用 道具名     /     br规则")


def result(last, review=False):
    lines = last["moves"][-12 if review else -3:]
    s = Sheet(531+len(lines)*61, "对局复盘" if review else "对局结算",
              "REPLAY" if review else "RESULT", "人机对局" if last["ai"] else "双人对局")
    s.box(36,145,888,214,"#282638","#726044")
    d = s.d
    d.polygon([(75,218),(107,241),(135,202),(163,241),(195,218),(182,278),(88,278)],fill=GOLD)
    s.box(88,286,94,8,GOLD,radius=4)
    d.polygon([(135,244),(145,255),(135,266),(125,255)],fill="#664C35")
    info = last["summary"].splitlines()
    s.t(231,199,info[-1],38,GOLD,True,width=650)
    s.t(231,260,info[1],28,INK,width=650)
    s.t(231,315,info[0],23,MUTE,width=650)
    s.t(43,412,"行动记录" if review else "最后行动",26,INK,True)
    for i,line in enumerate(lines):
        y = 474+i*61
        if i == len(lines)-1:
            s.box(36,y-27,888,54,"#282638",radius=8)
        s.t(49,y,f"{i+1:02}",21,GOLD,True)
        size = 25 if font(25,False,config.br_font).getlength(line) <= 804 else 21
        s.t(104,y,line,size,INK if i==len(lines)-1 else MUTE,width=804)
    return s.finish("br再战    /    br战绩    /    br复盘")


def ranking(sections, player):
    height = 245+sum(128+max(1,len(rows))*69 for _,rows in sections)
    s = Sheet(height,"本群战绩","STANDINGS","胜场优先    /    TOP 5")
    y = 143
    for title,rows in sections:
        s.box(36,y,888,106+max(1,len(rows))*69)
        s.t(62,y+46,title+"榜",28,GOLD,True)
        for x,label in [(575,"胜"),(690,"负"),(834,"胜率")]:
            s.t(x,y+46,label,22,MUTE,False,"mm")
        s.d.line((60,y+84,900,y+84),EDGE,2)
        if not rows:
            s.t(480,y+125,"尚无已结算的对局",24,MUTE,False,"mm")
        for i,(rank,uid,row) in enumerate(rows):
            mid = y+125+i*69
            if uid == player:
                s.box(52,mid-30,856,61,"#193B40",radius=9)
            s.t(83,mid,f"{rank:02}",25,GOLD if rank<=3 else MUTE,True,"mm",62)
            s.t(136,mid,row["name"],26,INK,True,width=320)
            if uid == player:
                s.t(486,mid,"你",23,MINT,True,"mm")
            w,l = row["wins"],row["losses"]
            for x,v,c in [(575,w,MINT),(690,l,PINK),(834,f"{w/(w+l):.0%}",INK)]:
                s.t(x,mid,v,26,c,True,"mm",110)
        y += 128+max(1,len(rows))*69
    return s.finish("各榜显示前五名及本人    /    中止对局不计分")
