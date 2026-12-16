#!/usr/bin/env python3
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math

OUT = Path(__file__).resolve().parent
W, H = 1920, 1080

ORANGE = "#FF5F18"
ORANGE_DARK = "#E94B08"
ORANGE_SOFT = "#FFF0E8"
PAPER = "#FFFAF7"
WHITE = "#FFFFFF"
INK = "#241D19"
MUTED = "#7F746D"
LINE = "#EADFD8"
GREEN = "#1E8E62"
GREEN_SOFT = "#E9F7F1"
RED = "#B84234"
RED_SOFT = "#FFF0EE"
GOLD = "#F5A623"
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def font(size, weight="regular"):
    index = 1 if weight == "bold" else 0
    return ImageFont.truetype(FONT, size=size, index=index)


def canvas():
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 16), fill=ORANGE)
    d.ellipse((1560, -270, 2080, 250), fill=ORANGE_SOFT)
    d.ellipse((-220, 840, 170, 1230), fill="#FFF5EF")
    return im, d


def header(d, kicker, title, subtitle=None, page=None):
    d.text((110, 72), kicker.upper(), font=font(22, "bold"), fill=ORANGE_DARK)
    d.text((110, 118), title, font=font(54, "bold"), fill=INK)
    if subtitle:
        d.text((112, 195), subtitle, font=font(24), fill=MUTED)
    if page:
        d.text((1750, 82), f"{page:02d}", font=font(22, "bold"), fill=MUTED)


def footer(d, text="数据来源：Apify TikTok API 实测 · 2026.09.09"):
    d.line((110, 1010, 1810, 1010), fill=LINE, width=2)
    d.text((110, 1028), text, font=font(17), fill=MUTED)
    d.text((1660, 1028), "KOKO CONTENT RADAR", font=font(17, "bold"), fill=ORANGE_DARK)


def card(d, box, fill=WHITE, outline=LINE, radius=28, width=2):
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def pill(d, xy, text, fill=ORANGE_SOFT, color=ORANGE_DARK, size=19):
    f = font(size, "bold")
    b = d.textbbox((0, 0), text, font=f)
    tw = b[2] - b[0]
    x, y = xy
    d.rounded_rectangle((x, y, x + tw + 34, y + 40), radius=20, fill=fill)
    d.text((x + 17, y + 7), text, font=f, fill=color)
    return tw + 34


def metric(d, box, value, label, note=None, accent=ORANGE):
    card(d, box)
    x1, y1, x2, y2 = box
    d.rectangle((x1, y1, x1 + 8, y2), fill=accent)
    d.text((x1 + 38, y1 + 32), value, font=font(48, "bold"), fill=INK)
    d.text((x1 + 38, y1 + 94), label, font=font(21, "bold"), fill=MUTED)
    if note:
        d.text((x1 + 38, y1 + 130), note, font=font(17), fill=MUTED)


def slide1():
    im, d = canvas()
    header(d, "KEYWORD EXPERIMENT", "TikTok 夫妻情侣喜剧关键词实验", "目标：找到兼顾数量与质量的整蛊、调情与家庭日常视频", 1)
    metric(d, (110, 290, 500, 475), "3 轮", "关键词探索", "51 个搜索词", ORANGE)
    metric(d, (535, 290, 925, 475), "67 条", "累计返回", "46 条全局唯一", GOLD)
    metric(d, (960, 290, 1350, 475), "44 条", "最终组合复测", "全部已去重", GREEN)
    metric(d, (1385, 290, 1775, 475), "84.1%", "自动相关率", "37 / 44 高置信", ORANGE_DARK)

    card(d, (110, 535, 1775, 925), fill=INK, outline=INK)
    d.text((160, 575), "实验的关键发现", font=font(28, "bold"), fill=WHITE)
    statements = [
        ("01", "长句越完整，召回越差", "把夫妻、演绎、调情全部写进一个搜索词，多数结果为 0。"),
        ("02", "短词 / Hashtag 负责找内容", "couple comedy、marriagehumor、coupleprank 的供给更稳定。"),
        ("03", "调情必须在抓取后识别", "TikTok 标题常写具体场景，很少直接写 flirting 或 innuendo。"),
    ]
    for i, (num, title, desc) in enumerate(statements):
        y = 650 + i * 84
        d.rounded_rectangle((160, y, 214, y + 54), radius=16, fill=ORANGE)
        d.text((172, y + 11), num, font=font(20, "bold"), fill=WHITE)
        d.text((242, y - 1), title, font=font(25, "bold"), fill=WHITE)
        d.text((242, y + 38), desc, font=font(19), fill="#D9CEC8")
    footer(d)
    im.save(OUT / "01-experiment-overview.png", quality=95)


def slide2():
    im, d = canvas()
    header(d, "A/B/C RESULT", "三版关键词策略对比", "同一过滤条件：近 30 天 · 播放量 ≥ 100 万", 2)
    versions = [
        ("V1", "常规组合词", 27, 24, 85.2, 1.50, ORANGE, "稳定基线"),
        ("V2", "具体情节长句", 15, 15, 93.3, 0.83, GOLD, "精准但缺量"),
        ("V3", "短词 / Hashtag", 25, 22, 80.0, 1.67, GREEN, "召回效率最高"),
    ]
    for i, (v, name, returned, unique, fit, perq, color, verdict) in enumerate(versions):
        x = 110 + i * 560
        card(d, (x, 290, x + 515, 880), outline=color, width=3)
        d.rounded_rectangle((x + 32, 322, x + 104, 374), radius=18, fill=color)
        d.text((x + 50, 331), v, font=font(24, "bold"), fill=WHITE)
        d.text((x + 126, 328), name, font=font(28, "bold"), fill=INK)
        d.text((x + 34, 402), verdict, font=font(20, "bold"), fill=color)
        d.text((x + 34, 470), str(returned), font=font(58, "bold"), fill=INK)
        d.text((x + 185, 492), "返回条数", font=font(21), fill=MUTED)
        d.text((x + 34, 570), str(unique), font=font(58, "bold"), fill=INK)
        d.text((x + 185, 592), "唯一视频", font=font(21), fill=MUTED)
        d.text((x + 34, 684), f"{fit:.1f}%", font=font(42, "bold"), fill=color)
        d.text((x + 250, 697), "自动相关率", font=font(20), fill=MUTED)
        d.text((x + 34, 764), f"{perq:.2f}", font=font(35, "bold"), fill=INK)
        d.text((x + 150, 775), "条 / 搜索词", font=font(19), fill=MUTED)
        bw = int(430 * min(perq / 1.8, 1))
        d.rounded_rectangle((x + 34, 832, x + 464, 847), radius=8, fill=LINE)
        d.rounded_rectangle((x + 34, 832, x + 34 + bw, 847), radius=8, fill=color)
    footer(d)
    im.save(OUT / "02-version-comparison.png", quality=95)


def slide3():
    im, d = canvas()
    header(d, "KEYWORD PERFORMANCE", "哪些关键词真正有效？", "数字为最终组合复测中取得的百万播放、近 30 天唯一视频数", 3)
    left = (110, 280, 1160, 920)
    card(d, left)
    d.text((150, 315), "高价值关键词", font=font(28, "bold"), fill=INK)
    winners = [
        ("couple comedy", 10, "日常 / 演绎"),
        ("humor de casal", 6, "葡语补充"),
        ("funny couple prank", 5, "整蛊"),
        ("relationship prank", 5, "整蛊 / 反转"),
        ("wife husband relatable", 4, "夫妻日常"),
        ("marriagehumor", 4, "婚姻喜剧"),
    ]
    maxv = max(v for _, v, _ in winners)
    for i, (kw, val, tag) in enumerate(winners):
        y = 385 + i * 82
        d.text((150, y), kw, font=font(23, "bold"), fill=INK)
        d.text((520, y + 2), tag, font=font(18), fill=MUTED)
        d.rounded_rectangle((700, y + 5, 1055, y + 31), radius=13, fill=ORANGE_SOFT)
        d.rounded_rectangle((700, y + 5, 700 + int(355 * val / maxv), y + 31), radius=13, fill=ORANGE)
        d.text((1080, y - 3), str(val), font=font(25, "bold"), fill=ORANGE_DARK)

    card(d, (1200, 280, 1775, 560), fill=RED_SOFT, outline="#F0C9C4")
    d.text((1240, 315), "直接淘汰", font=font(28, "bold"), fill=RED)
    losers = ["couple flirting", "duplo sentido casal", "husband wife innuendo", "naughty marriage humor"]
    for i, kw in enumerate(losers):
        y = 375 + i * 38
        d.text((1242, y), "×", font=font(20, "bold"), fill=RED)
        d.text((1278, y), kw, font=font(18), fill=INK)
    d.text((1240, 525), "近30天百万播放召回几乎为 0", font=font(17, "bold"), fill=RED)

    card(d, (1200, 595, 1775, 920), fill=GREEN_SOFT, outline="#B9E4D2")
    d.text((1240, 630), "最终关键词池", font=font(28, "bold"), fill=GREEN)
    d.text((1240, 688), "主词 10 个", font=font(22, "bold"), fill=INK)
    d.text((1240, 730), "覆盖整蛊 + 夫妻日常 + 英语/葡语", font=font(19), fill=MUTED)
    d.text((1240, 790), "补充词 4 个", font=font(22, "bold"), fill=INK)
    d.text((1240, 832), "用于数量不足时扩大召回", font=font(19), fill=MUTED)
    footer(d)
    im.save(OUT / "03-keyword-performance.png", quality=95)


def arrow(d, x1, y, x2, color=ORANGE):
    d.line((x1, y, x2 - 14, y), fill=color, width=6)
    d.polygon([(x2, y), (x2 - 18, y - 12), (x2 - 18, y + 12)], fill=color)


def slide4():
    im, d = canvas()
    header(d, "FINAL METHOD", "最终方案：宽搜，再自动分类", "关键词负责召回；模型负责判断整蛊、调情与家庭日常", 4)
    steps = [
        ("01", "14 个短关键词", "英语 + 葡语\n夫妻喜剧 + 整蛊"),
        ("02", "硬条件过滤", "近 30 天\n播放量 ≥ 100 万"),
        ("03", "全局去重", "使用 TikTok videoId\n排除历史已抓内容"),
        ("04", "自动内容分类", "整蛊 / 调情\n家庭日常 / 低相关"),
        ("05", "排序与补量", "高相关优先\n不足时回补 31–90 天"),
    ]
    box_w, gap = 294, 48
    start_x = 110
    for i, (num, title, desc) in enumerate(steps):
        x = start_x + i * (box_w + gap)
        card(d, (x, 335, x + box_w, 730), outline=ORANGE if i in (0, 3) else LINE, width=3 if i in (0, 3) else 2)
        d.rounded_rectangle((x + 28, 370, x + 86, 428), radius=18, fill=ORANGE if i in (0, 3) else INK)
        d.text((x + 40, 383), num, font=font(20, "bold"), fill=WHITE)
        d.text((x + 28, 470), title, font=font(26, "bold"), fill=INK)
        for j, line in enumerate(desc.split("\n")):
            d.text((x + 28, 535 + j * 42), line, font=font(19), fill=MUTED)
        if i < len(steps) - 1:
            arrow(d, x + box_w + 8, 535, x + box_w + gap - 8)

    card(d, (110, 790, 1775, 930), fill=INK, outline=INK)
    d.text((150, 825), "为什么调情不单独搜索？", font=font(24, "bold"), fill=WHITE)
    d.text((480, 826), "平台标题通常写“陌生人搭讪男友”“要不要再生一个”“你衣服呢”等具体场景，",
           font=font(20), fill="#E9DED8")
    d.text((480, 870), "不会直接写 flirting。应从夫妻喜剧结果中做二次语义识别。", font=font(20), fill="#E9DED8")
    footer(d)
    im.save(OUT / "04-final-method.png", quality=95)


def slide5():
    im, d = canvas()
    header(d, "EXECUTIVE SUMMARY", "最终结论", "可以直接用于向上汇报", 5)
    card(d, (110, 285, 1775, 500), fill=ORANGE, outline=ORANGE)
    d.text((160, 330), "44", font=font(86, "bold"), fill=WHITE)
    d.text((335, 350), "条", font=font(31, "bold"), fill=WHITE)
    d.text((420, 337), "最终组合一次抓取的唯一视频", font=font(34, "bold"), fill=WHITE)
    d.text((420, 395), "其中 37 条高置信相关，自动相关率 84.1%", font=font(23), fill="#FFE7DC")
    d.text((1440, 346), "$0.0704", font=font(42, "bold"), fill=WHITE)
    d.text((1450, 410), "56 秒", font=font(24), fill="#FFE7DC")

    conclusions = [
        ("关键词策略", "短词负责召回，分类模型负责判断内容，不再堆叠长提示词。"),
        ("数量事实", "严格限制近30天且百万播放，目前稳定供给约44条，不能承诺每天50条全新。"),
        ("产品策略", "近30天优先；不足50条时用31–90天未看过的视频补齐，并按 videoId 永久去重。"),
    ]
    for i, (title, desc) in enumerate(conclusions):
        x = 110 + i * 560
        card(d, (x, 560, x + 515, 915), outline=LINE)
        d.rounded_rectangle((x + 32, 594, x + 78, 640), radius=14, fill=INK)
        d.text((x + 46, 602), str(i + 1), font=font(21, "bold"), fill=WHITE)
        d.text((x + 98, 595), title, font=font(27, "bold"), fill=INK)
        lines = []
        line = ""
        for ch in desc:
            if len(line) >= 18:
                lines.append(line)
                line = ch
            else:
                line += ch
        if line:
            lines.append(line)
        for j, line in enumerate(lines):
            d.text((x + 34, 682 + j * 43), line, font=font(20), fill=MUTED)
    footer(d, "正式关键词实验总花费：$0.1776 · 最终验证：$0.0704 · 数据日期：2026.09.09")
    im.save(OUT / "05-executive-summary.png", quality=95)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    slide1()
    slide2()
    slide3()
    slide4()
    slide5()
    print("\n".join(str(p) for p in sorted(OUT.glob("*.png"))))
