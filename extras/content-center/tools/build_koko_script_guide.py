from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "pdf" / "koko_内容中台_视频拆解操作指南.pdf"
OUT.parent.mkdir(parents=True, exist_ok=True)
pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

W, H = A4
ORANGE = HexColor("#F46B13")
DARK = HexColor("#202124")
MUTED = HexColor("#60666D")
LINE = HexColor("#F4D9C8")
SOFT = HexColor("#FFF6EF")


def txt(c, x, y, value, size=11, color=DARK):
    c.setFillColor(color)
    c.setFont("STSong-Light", size)
    c.drawString(x, y, value)


def wrapped(c, x, y, value, width, size=11, leading=18, color=DARK):
    line = ""
    for char in value:
        trial = line + char
        if pdfmetrics.stringWidth(trial, "STSong-Light", size) > width and line:
            txt(c, x, y, line, size, color)
            y -= leading
            line = char
        else:
            line = trial
    if line:
        txt(c, x, y, line, size, color)
    return y - leading


def card(c, top, number, title, subtitle, lines):
    x, width, height = 44, W - 88, 166
    bottom = top - height
    c.setFillColor(HexColor("#FFFFFF"))
    c.setStrokeColor(LINE)
    c.roundRect(x, bottom, width, height, 10, fill=1, stroke=1)
    c.setFillColor(ORANGE)
    c.roundRect(x + 18, top - 47, 33, 32, 7, fill=1, stroke=0)
    txt(c, x + 28, top - 38, str(number), 15, HexColor("#FFFFFF"))
    txt(c, x + 64, top - 34, title, 17, DARK)
    txt(c, x + 64, top - 55, subtitle, 10, MUTED)
    y = top - 83
    for line in lines:
        c.setFillColor(ORANGE)
        c.circle(x + 28, y + 4, 2, fill=1, stroke=0)
        y = wrapped(c, x + 40, y, line, width - 62, 11, 20)
    return bottom


c = canvas.Canvas(str(OUT), pagesize=A4)
c.setTitle("Koko 内容中台 - 视频拆解操作指南")
c.setAuthor("Koko")
c.setFillColor(HexColor("#FFFFFF"))
c.rect(0, 0, W, H, fill=1, stroke=0)
c.setFillColor(SOFT)
c.rect(0, H - 152, W, 152, fill=1, stroke=0)
txt(c, 44, H - 55, "KOKO / 内容中台", 12, ORANGE)
txt(c, 44, H - 91, "如何拆解一条视频脚本", 25, DARK)
txt(c, 44, H - 119, "两步提交任务，然后在页面查看进度与结果。", 11, MUTED)

top = H - 181
bottom = card(c, top, 1, "进入视频拆解，粘贴链接", "先准备 Kwai 视频的公开链接", [
    "打开 Koko 内容中台，点击左侧「视频拆解」。",
    "在「视频链接」输入框粘贴链接；多条视频每行一条，最多 50 条。",
    "请使用具体视频的链接，不要粘贴作者主页链接。",
])

top = bottom - 20
bottom = card(c, top, 2, "补充方向，开始拆解", "提示词可以不填；有明确改编要求时再填写", [
    "如需指定剧情方向，在「增加一些提示词」写清楚人物、冲突或结尾要求。",
    "点击「开始拆解脚本 ▶」提交任务。",
    "提交后留意页面里的实时进度，不必重复点击提交。",
])

y = bottom - 33
txt(c, 44, y, "提交后看哪里？", 15, DARK)
y -= 23
wrapped(c, 44, y, "「视频拆解任务中心」显示实时进度；下方「任务状态总览」分别显示待处理、拆解中、已完成和失败任务。完成后在任务结果中查看脚本表、分镜提示及可入库版本。", W - 88, 10.5, 18, MUTED)

c.setStrokeColor(LINE)
c.line(44, 61, W - 44, 61)
txt(c, 44, 43, "入口：Koko 内容中台 /studio → 视频拆解", 9, MUTED)
txt(c, W - 73, 43, "01 / 01", 9, MUTED)
c.showPage()
c.save()
print(OUT)
