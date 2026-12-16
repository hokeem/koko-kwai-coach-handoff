#!/usr/bin/env python3
from pathlib import Path
from PIL import ImageDraw
from render_slides import (
    OUT, ORANGE, ORANGE_DARK, ORANGE_SOFT, PAPER, WHITE, INK, MUTED, LINE,
    GREEN, GREEN_SOFT, RED, RED_SOFT, GOLD, canvas, header, footer, card,
    metric, font, arrow
)
LATIN_FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"


def latin_font(size, bold=False):
    from PIL import ImageFont
    path = "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else LATIN_FONT
    return ImageFont.truetype(path, size=size)


def wrapped(d, text, xy, max_chars=25, size=21, color=MUTED, line_gap=10, bold=False):
    x, y = xy
    lines, current = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(current); current = ""; continue
        current += ch
        if len(current) >= max_chars:
            lines.append(current); current = ""
    if current:
        lines.append(current)
    f = font(size, "bold" if bold else "regular")
    for i, line in enumerate(lines):
        d.text((x, y + i * (size + line_gap)), line, font=f, fill=color)
    return y + len(lines) * (size + line_gap)


def tag(d, x, y, text, color=ORANGE):
    f = font(18, "bold")
    w = d.textbbox((0, 0), text, font=f)[2]
    d.rounded_rectangle((x, y, x + w + 30, y + 38), radius=16, fill=color)
    d.text((x + 15, y + 6), text, font=f, fill=WHITE)
    return x + w + 42


def keyword_column(d, box, title, subtitle, groups, accent=ORANGE):
    card(d, box, outline=accent, width=3)
    x1, y1, x2, y2 = box
    d.text((x1 + 34, y1 + 28), title, font=font(29, "bold"), fill=INK)
    d.text((x1 + 34, y1 + 72), subtitle, font=font(18), fill=accent)
    y = y1 + 105
    for label, words in groups:
        d.text((x1 + 34, y), label, font=font(18, "bold"), fill=accent)
        y += 28
        for word in words:
            d.text((x1 + 50, y), "•", font=font(15, "bold"), fill=accent)
            d.text((x1 + 76, y), word, font=latin_font(15), fill=INK)
            y += 25
        y += 5


def slide_current():
    im, d = canvas()
    header(d, "01 · CURRENT STATUS", "当前数据概况", "实验数据口径：四轮 Apify API 测试，全局按 TikTok videoId 去重", 1)
    metric(d, (110, 285, 500, 485), "63 条", "累计抓取", "全局唯一视频", ORANGE)
    metric(d, (535, 285, 925, 485), "63 条", "已审核", "均已自动初筛", GOLD)
    metric(d, (960, 285, 1350, 485), "52 条", "自动入选", "高置信相关", GREEN)
    metric(d, (1385, 285, 1775, 485), "82.5%", "当前通过率", "52 / 63", ORANGE_DARK)
    card(d, (110, 545, 1775, 905), fill=INK, outline=INK)
    d.text((160, 585), "当前运行标准", font=font(29, "bold"), fill=WHITE)
    bullets = [
        "目标：每次提供 50 条夫妻情侣类喜剧候选视频",
        "硬条件：TikTok · 近 30 天 · 播放量超过 100 万",
        "内容方向：夫妻情侣、剧情演绎、整蛊、调情/双关、家庭日常",
        "当前实测：严格条件下最终组合一次得到 44 条唯一视频，37 条自动通过",
    ]
    for i, text in enumerate(bullets):
        y = 660 + i * 58
        d.ellipse((162, y + 7, 178, y + 23), fill=ORANGE)
        d.text((202, y), text, font=font(22), fill="#F2EAE5")
    d.text((160, 858), "说明：尚未产生人工选片结果，因此这里展示的是自动初筛通过率。", font=font(18, "bold"), fill="#FFB48E")
    footer(d)
    im.save(OUT / "report-01-current-status.png", quality=95)


def slide_iteration():
    im, d = canvas()
    header(d, "02 · ITERATION", "迭代优化过程", "通过率按每轮唯一视频计算；同时观察召回量，避免只追求高通过率", 2)
    versions = [
        ("V1", "常规组合词", "24 条", "20 条", "83.3%", ORANGE),
        ("V2", "具体情节长句", "15 条", "14 条", "93.3%", GOLD),
        ("V3", "短词 / Hashtag", "22 条", "18 条", "81.8%", GREEN),
        ("FINAL", "优胜词组合", "44 条", "37 条", "84.1%", ORANGE_DARK),
    ]
    for i, (v, name, total, passed, rate, color) in enumerate(versions):
        x = 110 + i * 420
        card(d, (x, 290, x + 380, 690), outline=color, width=3)
        tag(d, x + 30, 322, v, color)
        d.text((x + 30, 385), name, font=font(26, "bold"), fill=INK)
        d.text((x + 30, 467), total, font=font(42, "bold"), fill=INK)
        d.text((x + 165, 479), "唯一视频", font=font(18), fill=MUTED)
        d.text((x + 30, 542), passed, font=font(36, "bold"), fill=INK)
        d.text((x + 165, 552), "自动通过", font=font(18), fill=MUTED)
        d.text((x + 30, 615), rate, font=font(34, "bold"), fill=color)
        d.text((x + 175, 624), "通过率", font=font(18), fill=MUTED)
    card(d, (110, 745, 1775, 925), fill=ORANGE_SOFT, outline="#F4B999")
    d.text((150, 780), "关键词优化结果", font=font(27, "bold"), fill=ORANGE_DARK)
    d.text((150, 830), "通过率从 83.3% 提升至 84.1%", font=font(31, "bold"), fill=INK)
    d.text((780, 835), "同时单次唯一候选从 24 条提升至 44 条（+83%）", font=font(23), fill=MUTED)
    d.text((150, 880), "V2 的 93.3% 最高，但只有 15 条，说明长句过于严格，不适合作为最终方案。", font=font(19), fill=RED)
    footer(d)
    im.save(OUT / "report-02-iteration-summary.png", quality=95)


def slide_v1_v2():
    im, d = canvas()
    header(d, "02 · KEYWORDS", "每一轮用了哪些关键词？（V1 / V2）", "V1 建立基线；V2 验证具体情节长句是否能提高精准度", 3)
    v1 = [
        ("整蛊", ["couple prank", "relationship prank", "husband wife prank", "boyfriend girlfriend prank", "pegadinha de casal", "trollagem de casal"]),
        ("调情 / 双关", ["couple flirting", "relationship flirting", "husband wife innuendo", "naughty couple comedy", "duplo sentido casal", "casal safado comedia"]),
        ("夫妻日常", ["couple comedy", "married life comedy", "husband wife comedy", "relationship comedy at home", "humor de casal", "rotina de casal"]),
    ]
    v2 = [
        ("整蛊场景", ["couple reaction prank", "girlfriend reaction prank", "wife reaction prank", "jealousy prank couple", "pretending to flirt prank", "caught cheating prank"]),
        ("调情场景", ["wife reaction kiss", "husband wife bedroom comedy", "jealous girlfriend comedy", "couple spicy comedy", "marriage humor double meaning", "safadeza de casal"]),
        ("日常场景", ["couple argument comedy", "wife husband relatable", "marriage humor skit", "funny couple at home", "casal engraçado", "marido e mulher humor"]),
    ]
    keyword_column(d, (110, 275, 925, 935), "V1 · 常规组合词", "24 条唯一视频 · 通过率 83.3%", v1, ORANGE)
    keyword_column(d, (960, 275, 1775, 935), "V2 · 具体情节长句", "15 条唯一视频 · 通过率 93.3%", v2, GOLD)
    footer(d)
    im.save(OUT / "report-03-v1-v2-keywords.png", quality=95)


def slide_v3_final():
    im, d = canvas()
    header(d, "02 · KEYWORDS", "每一轮用了哪些关键词？（V3 / 最终版）", "V3 验证短词与 Hashtag；最终版只保留有真实召回的词", 4)
    v3 = [
        ("核心短词", ["couplecomedy", "marriagehumor", "husbandwife", "funnycouple", "humor de casal", "casal engraçado"]),
        ("整蛊", ["coupleprank", "wife prank", "husband prank", "funny couple prank"]),
        ("调情 / 逗弄", ["couple teasing", "wife teasing husband", "husband teasing wife", "jealous wife funny", "naughty marriage humor"]),
    ]
    final = [
        ("主力词", ["couple comedy", "funny couple prank", "relationship prank", "wife husband relatable", "marriagehumor", "humor de casal"]),
        ("辅助词", ["husband prank", "wife reaction prank", "husband wife comedy", "marido e mulher humor"]),
        ("不足时补充", ["coupleprank", "funnycouple", "married life comedy", "funny couple at home"]),
    ]
    keyword_column(d, (110, 275, 925, 935), "V3 · 短词 / Hashtag", "22 条唯一视频 · 通过率 81.8%", v3, GREEN)
    keyword_column(d, (960, 275, 1775, 935), "最终关键词池", "复测 44 条唯一视频 · 通过率 84.1%", final, ORANGE_DARK)
    footer(d)
    im.save(OUT / "report-04-v3-final-keywords.png", quality=95)


def slide_future():
    im, d = canvas()
    header(d, "03 · NEXT", "未来计划", "从关键词实验进入持续运营验证", 5)
    plans = [
        ("持续优化关键词", "记录每条视频的命中词、人工选择和跳过原因，按周淘汰低通过率词。"),
        ("扩展内容类型", "在夫妻情侣类稳定后，复制同一实验方法至朋友类和家庭类喜剧。"),
        ("扩展内容平台", "逐步测试 Instagram 和 X（Twitter）的抓取成本、供给量与筛选效果。"),
    ]
    for i, (title, desc) in enumerate(plans):
        x = 110 + i * 560
        card(d, (x, 300, x + 515, 710), outline=ORANGE if i == 0 else LINE, width=3 if i == 0 else 2)
        d.rounded_rectangle((x + 34, 338, x + 96, 400), radius=19, fill=ORANGE if i == 0 else INK)
        d.text((x + 53, 353), f"{i+1}", font=font(23, "bold"), fill=WHITE)
        d.text((x + 34, 445), title, font=font(29, "bold"), fill=INK)
        wrapped(d, desc, (x + 34, 515), max_chars=18, size=21, color=MUTED, line_gap=12)
    card(d, (110, 770, 1775, 930), fill=INK, outline=INK)
    d.text((150, 806), "汇报时只讲三个结论", font=font(25, "bold"), fill=WHITE)
    d.text((480, 808), "① 已验证关键词策略可行   ② 最终组合兼顾数量和质量   ③ 下一阶段用人工选片数据继续提高通过率", font=font(21), fill="#E9DED8")
    d.text((150, 865), "注意：当前为自动初筛通过率；平台上线运营后，再替换为真实人工选片通过率。", font=font(19, "bold"), fill="#FFB48E")
    footer(d)
    im.save(OUT / "report-05-future-plan.png", quality=95)


if __name__ == "__main__":
    slide_current()
    slide_iteration()
    slide_v1_v2()
    slide_v3_final()
    slide_future()
    for p in sorted(OUT.glob("report-*.png")):
        print(p)
