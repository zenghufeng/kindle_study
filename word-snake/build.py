#!/usr/bin/env python3
"""Build an offline, turn-based word snake game as a Kindle AZW3 ebook."""

import argparse
import hashlib
import html
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
import zipfile

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
TITLE = "单词贪吃蛇"
OUTPUT = ROOT.parent / "dist" / "Word_Snake_Grade2.azw3"
FONT = ROOT / "assets" / "snake-font.ttf"
SYSTEM_FONT = Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc")
BOOK_ID = "urn:uuid:6c3d7a21-4f80-4b9e-9d52-2026000000a3"

COLS, ROWS = 6, 3
DIRS = {
    "上": (0, -1),
    "下": (0, 1),
    "左": (-1, 0),
    "右": (1, 0),
}
ARROWS = {"上": "↑", "下": "↓", "左": "←", "右": "→"}

CSS = """
@font-face {
  font-family: "SnakeFont";
  src: url("snake-font.ttf");
  font-weight: normal;
  font-style: normal;
}
body {
  font-family: "SnakeFont", sans-serif;
  color: #000000;
  background-color: #ffffff;
  margin: 0;
  padding: 0;
  text-align: center;
  line-height: 1.2;
}
p { margin: 0.3em 0; padding: 0; text-indent: 0; text-align: center; }
.title { font-size: 1.9em; font-weight: bold; margin: 0.5em 0; }
.prompt { font-size: 1.45em; font-weight: bold; margin: 0.25em 0; }
.status { font-size: 1em; }
.feedback { font-size: 1.05em; }
.picture { margin: 0.25em 0; }
img.board { width: 560px; height: 294px; }
img.final { width: 420px; height: 221px; }
.end-title { font-size: 1.6em; font-weight: bold; margin: 0.15em 0; }
a.button {
  display: block;
  border: 2px solid #000000;
  border-radius: 8px;
  padding: 0.35em 0.15em;
  margin: 0.35em 0;
  font-size: 1.35em;
  font-weight: bold;
  color: #000000;
  background-color: #ffffff;
  text-align: center;
  text-decoration: underline;
}
"""


def esc(value):
    return html.escape(str(value), quote=True)


def link(target, label):
    return f'<a class="button" href="{target}.xhtml#{target}">{esc(label)}</a>\n'


def para(content, cls=""):
    attr = f' class="{cls}"' if cls else ""
    return f"<p{attr}>{esc(content)}</p>\n"


def travel(snake, path):
    """Move one cell at a time; the final cell contains the food."""
    cur = tuple(snake)
    for i, cell in enumerate(path):
        x, y = cell
        if not (0 <= x < COLS and 0 <= y < ROWS):
            return None
        grow = i == len(path) - 1
        occupied = cur if grow else cur[:-1]
        if cell in occupied:
            return None
        cur = (cell,) + cur if grow else (cell,) + cur[:-1]
    return cur


def directions(snake):
    result = []
    for name, (dx, dy) in DIRS.items():
        for distance in (2, 1):
            path = tuple(
                (snake[0][0] + dx * i, snake[0][1] + dy * i)
                for i in range(1, distance + 1)
            )
            end = travel(snake, path)
            if end is not None:
                result.append({"dir": name, "path": path, "end": end})
                break
    return result


def plan_route(seed, count):
    rng = random.Random(seed)
    starts = [
        ((1, 1), (0, 1)),
        ((4, 1), (5, 1)),
        ((1, 0), (0, 0)),
        ((4, 2), (5, 2)),
        ((2, 2), (2, 1)),
        ((3, 0), (3, 1)),
    ]
    start = starts[seed % len(starts)]
    rounds = []

    def search(snake, k):
        if k == count:
            return True
        choices = directions(snake)
        if len(choices) < 2:
            return False
        rng.shuffle(choices)
        choices.sort(key=lambda c: -len(c["path"]))
        for choice in choices:
            others = [c for c in choices if c["dir"] != choice["dir"]]
            wrong = rng.choice(others)
            rounds.append({"snake": snake, "correct": choice, "wrong": wrong})
            if search(choice["end"], k + 1):
                return True
            rounds.pop()
        return False

    if not search(start, 0):
        raise RuntimeError(f"无法生成第 {seed} 关的路线")
    return rounds


def split_levels(words):
    """Each level corresponds to one textbook unit."""
    levels = []
    for word in words:
        if not levels or levels[-1][0]["unit"] != word["unit"]:
            levels.append([])
        levels[-1].append(word)
    return levels


def unit_label(index, level):
    return f"第 {index + 1} 单元：{level[0]['unit_title']}"


class Book:
    def __init__(self):
        self.pages = {}
        self.images = {}
        font_path = SYSTEM_FONT if SYSTEM_FONT.exists() else FONT
        self.label_font = ImageFont.truetype(str(font_path), 76)

    def add(self, key, body):
        assert key not in self.pages, key
        self.pages[key] = body

    def board(self, snake, foods=()):
        scale = 2
        width, height = 560, 294
        pad = 8
        cw = (width - 2 * pad) / COLS
        ch = (height - 2 * pad) / ROWS
        im = Image.new("L", (width * scale, height * scale), 255)
        d = ImageDraw.Draw(im)

        def box(values):
            return tuple(round(v * scale) for v in values)

        def center(cell):
            x, y = cell
            return pad + (x + 0.5) * cw, pad + (y + 0.5) * ch

        for y in range(ROWS):
            for x in range(COLS):
                x0, y0 = pad + x * cw, pad + y * ch
                d.rectangle(
                    box((x0, y0, x0 + cw, y0 + ch)),
                    fill=255, outline=190, width=2 * scale,
                )
        d.rectangle(
            box((pad, pad, width - pad, height - pad)),
            outline=0, width=3 * scale,
        )

        points = [center(c) for c in snake]
        if len(points) > 1:
            d.line(
                [(round(x * scale), round(y * scale)) for x, y in points],
                fill=0, width=40 * scale, joint="curve",
            )
        for i in range(len(points) - 1, 0, -1):
            x, y = points[i]
            r = 17 if i == len(points) - 1 else 21
            d.ellipse(box((x - r, y - r, x + r, y + r)), fill=0)
            d.ellipse(box((x - 7, y - 7, x + 7, y + 7)), fill=255)

        hx, hy = points[0]
        nx, ny = points[1]
        dx, dy = hx - nx, hy - ny
        length = (dx * dx + dy * dy) ** 0.5
        dx, dy = dx / length, dy / length
        px, py = -dy, dx
        d.ellipse(box((hx - 32, hy - 32, hx + 32, hy + 32)), fill=0)
        for side in (-1, 1):
            ex = hx + dx * 9 + px * side * 13
            ey = hy + dy * 9 + py * side * 13
            d.ellipse(box((ex - 9, ey - 9, ex + 9, ey + 9)), fill=255)
            ex += dx * 3
            ey += dy * 3
            d.ellipse(box((ex - 4, ey - 4, ex + 4, ey + 4)), fill=0)

        for label, cell in foods:
            x, y = center(cell)
            d.rounded_rectangle(
                box((x - 31, y - 34, x + 31, y + 34)),
                radius=12 * scale, fill=255, outline=0, width=4 * scale,
            )
            d.text(
                (round(x * scale), round(y * scale)),
                label, font=self.label_font, fill=0, anchor="mm",
            )

        im = im.resize((width, height), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        data = buf.getvalue()
        name = hashlib.sha1(data).hexdigest()[:16]
        self.images[name] = data
        alt = f"小蛇长度 {len(snake)}"
        return (
            f'<p class="picture"><img class="board" src="images/{name}.png" '
            f'alt="{alt}" width="{width}" height="{height}"/></p>\n'
        )


def direction_label(direction, marker, word):
    return f"向{direction} {ARROWS[direction]}　{marker}. {word}"


def make_book(data):
    book = Book()
    home = para(TITLE, "title")
    home += para("上海英语 · 二年级上册")
    home += para("看中文，点方向键吃单词。")
    home += para("吃对了，小蛇就变长。")
    home += para("第一次吃对，得 1 分。")
    home += link("new-menu", "第 1–5 单元")
    home += link("new-menu2", "第 6–10 单元")
    book.add("start", home)

    for edition, info in data.items():
        words = info["words"]
        levels = split_levels(words)
        groups = [list(range(0, min(5, len(levels)))), list(range(5, len(levels)))]
        groups = [g for g in groups if g]

        for g, group in enumerate(groups):
            key = f"{edition}-menu" if g == 0 else f"{edition}-menu{g + 1}"
            body = para(TITLE, "title")
            body += para("选择一个单元开始玩")
            for li in group:
                body += link(
                    f"{edition}-l{li + 1}-w1-s0",
                    unit_label(li, levels[li]),
                )
            if g + 1 < len(groups):
                body += link(f"{edition}-menu{g + 2}", "更多单元")
            book.add(key, body)

        for li, level in enumerate(levels):
            prefix = f"{edition}-l{li + 1}"
            seed = (100 if edition == "new" else 200) + li
            route = plan_route(seed, len(level))
            rng = random.Random(seed + 1000)

            def play_key(k, score):
                return f"{prefix}-w{k + 1}-s{score}"

            def end_key(score):
                return f"{prefix}-end-s{score}"

            for k, word in enumerate(level):
                step = route[k]
                same_unit = [
                    w for w in words
                    if w["unit"] == word["unit"] and w["word"] != word["word"]
                ]
                pool = same_unit or [w for w in words if w["word"] != word["word"]]
                distractor = rng.choice(pool)
                correct_marker = rng.choice(["A", "B"])
                wrong_marker = "B" if correct_marker == "A" else "A"
                foods = [
                    (correct_marker, step["correct"]["path"][-1]),
                    (wrong_marker, step["wrong"]["path"][-1]),
                ]
                board = book.board(step["snake"], foods)

                for score in range(k + 1):
                    status = para(
                        f"第 {li + 1} 单元　得分：{score}　长度：{len(step['snake'])}",
                        "status",
                    )
                    prompt = para(f"请吃：“{word['meaning']}”", "prompt")
                    correct_label = direction_label(
                        step["correct"]["dir"], correct_marker, word["word"]
                    )
                    wrong_label = direction_label(
                        step["wrong"]["dir"], wrong_marker, distractor["word"]
                    )

                    def destination(new_score, first_try):
                        # Encode the previous answer so the next page can show feedback.
                        suffix = "a" if first_try else "b"
                        if k + 1 == len(level):
                            return f"{end_key(new_score)}-{suffix}"
                        return f"{play_key(k + 1, new_score)}-{suffix}"

                    # The first word of each level has a single entry page.
                    # Later words have two variants: previous answer first try or retry.
                    variants = [("", None)] if k == 0 else [("-a", True), ("-b", False)]
                    for suffix, previous_first in variants:
                        if k > 0:
                            if previous_first and score == 0:
                                continue
                            if not previous_first and score == k:
                                continue
                        if k == 0:
                            feedback = para("点方向键，让小蛇去吃单词。", "feedback")
                        else:
                            prev = level[k - 1]
                            points = 1 if previous_first else 0
                            feedback = para(
                                f"吃到了：{prev['word']}（{prev['meaning']}）+{points}分",
                                "feedback",
                            )
                        retry = f"{prefix}-w{k + 1}-s{score}-r"
                        options = [
                            (correct_marker, link(destination(score + 1, True), correct_label)),
                            (wrong_marker, link(retry, wrong_label)),
                        ]
                        options.sort(key=lambda item: item[0])
                        key = play_key(k, score) + suffix
                        book.add(
                            key,
                            status + feedback + prompt + board
                            + "".join(item[1] for item in options),
                        )

                    retry = f"{prefix}-w{k + 1}-s{score}-r"
                    book.add(
                        retry,
                        status
                        + para(
                            f"{distractor['word']} 是“{distractor['meaning']}”，再试一次。",
                            "feedback",
                        )
                        + prompt + board
                        + link(destination(score, False), correct_label),
                    )

            final_snake = route[-1]["correct"]["end"]
            last = level[-1]
            for score in range(len(level) + 1):
                for suffix, first_try in (("-a", True), ("-b", False)):
                    if first_try and score == 0:
                        continue
                    if not first_try and score == len(level):
                        continue
                    title = (
                        f"第 {li + 1} 单元完成！"
                        if li + 1 < len(levels)
                        else "全部单元完成！"
                    )
                    body = para(title, "end-title")
                    body += para(
                        f"吃到了：{last['word']}（{last['meaning']}）"
                        f"+{1 if first_try else 0}分",
                        "feedback",
                    )
                    body += (
                        book.board(final_snake)
                        .replace('class="board"', 'class="final"')
                        .replace('width="560" height="294"', 'width="420" height="221"')
                    )
                    body += para(
                        f"得分：{score} / {len(level)}　长度：{len(final_snake)}",
                        "prompt",
                    )
                    if li + 1 < len(levels):
                        body += link(f"{edition}-l{li + 2}-w1-s0", "玩下一单元")
                    else:
                        body += link(play_key(0, 0), "再玩这一单元")
                    menu = f"{edition}-menu" if li < 5 else f"{edition}-menu2"
                    body += link(menu, "选择其他单元")
                    body += link("start", "返回首页")
                    book.add(end_key(score) + suffix, body)
    return book


def xhtml(key, body):
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<!DOCTYPE html>\n"
        '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh-CN" lang="zh-CN">\n'
        f"<head><meta charset=\"utf-8\"/><title>{TITLE}</title>"
        '<link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
        f'<body><div id="{key}">\n{body}</div></body></html>\n'
    )


def prepare_font(text):
    chars = set(text) - set("\r\n\t")
    if FONT.exists():
        existing = TTFont(FONT).getBestCmap()
        if all(ord(c) in existing for c in chars):
            return
    if not SYSTEM_FONT.exists():
        raise SystemExit("需要中文字体：请安装 fonts-wqy-microhei。")
    font = TTFont(SYSTEM_FONT, fontNumber=0)
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_legacy = True
    options.name_languages = ["*"]
    sub = subset.Subsetter(options=options)
    sub.populate(text="".join(sorted(chars)))
    sub.subset(font)
    missing = [c for c in chars if ord(c) not in font.getBestCmap()]
    if missing:
        raise SystemExit(f"字体缺少字符：{''.join(missing)}")
    FONT.parent.mkdir(parents=True, exist_ok=True)
    font.save(FONT)


def build_epub(path, data):
    book = make_book(data)
    visible = " ".join(
        html.unescape(re.sub(r"<[^>]+>", "", body)) for body in book.pages.values()
    )
    prepare_font(visible + TITLE)

    manifest = [
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="css" href="style.css" media-type="text/css"/>',
        '<item id="font" href="snake-font.ttf" media-type="application/x-font-ttf"/>',
    ]
    spine = []
    for key in book.pages:
        manifest.append(
            f'<item id="{key}" href="{key}.xhtml" media-type="application/xhtml+xml"/>'
        )
        spine.append(f'<itemref idref="{key}"/>')
    for name in book.images:
        manifest.append(
            f'<item id="img-{name}" href="images/{name}.png" media-type="image/png"/>'
        )

    toc = [("start", "首页"), ("new-menu", "第 1–5 单元"), ("new-menu2", "第 6–10 单元")]
    nav = "".join(
        f'<navPoint id="nav-{key}" playOrder="{i}">'
        f"<navLabel><text>{esc(label)}</text></navLabel>"
        f'<content src="{key}.xhtml#{key}"/></navPoint>'
        for i, (key, label) in enumerate(toc, 1)
    )
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="bookid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>{TITLE}</dc:title>
<dc:language>zh-CN</dc:language>
<dc:creator>家庭学习</dc:creator>
<dc:identifier id="bookid">{BOOK_ID}</dc:identifier>
</metadata>
<manifest>{''.join(manifest)}</manifest>
<spine toc="ncx">{''.join(spine)}</spine>
<guide><reference type="text" title="首页" href="start.xhtml"/></guide>
</package>"""
    ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
<head><meta name="dtb:uid" content="{BOOK_ID}"/></head>
<docTitle><text>{TITLE}</text></docTitle>
<navMap>{nav}</navMap></ncx>"""

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)

        def write(name, content):
            z.writestr(name, content, compress_type=zipfile.ZIP_DEFLATED)

        write(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        write("OEBPS/content.opf", opf)
        write("OEBPS/toc.ncx", ncx)
        write("OEBPS/style.css", CSS)
        write("OEBPS/snake-font.ttf", FONT.read_bytes())
        for name, content in book.images.items():
            write(f"OEBPS/images/{name}.png", content)
        for key, body in book.pages.items():
            write(f"OEBPS/{key}.xhtml", xhtml(key, body))
    return book


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epub", type=Path, help="另外保存一份 EPUB，供电脑上检查")
    args = parser.parse_args()
    data = json.loads((ROOT / "words.json").read_text(encoding="utf-8"))
    converter = shutil.which("ebook-convert")
    if not converter:
        raise SystemExit("请先安装 Calibre，并确保 ebook-convert 在 PATH 中。")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        epub = Path(tmp) / "snake.epub"
        book = build_epub(epub, data)
        if args.epub:
            shutil.copyfile(epub, args.epub)
        converted = Path(tmp) / OUTPUT.name
        env = dict(os.environ)
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        subprocess.run(
            [
                converter, str(epub), str(converted),
                "--output-profile", "kindle",
                "--disable-font-rescaling",
                "--no-inline-toc",
                "--chapter", "/",
                "--page-breaks-before", "/",
                "--toc-threshold", "0",
                "--start-reading-at", "//h:div[@id='start']",
                "--margin-top", "0", "--margin-bottom", "0",
                "--margin-left", "5", "--margin-right", "5",
            ],
            check=True,
            env=env,
        )
        shutil.copyfile(converted, OUTPUT)
    print(f"已生成 {OUTPUT}（{len(book.pages)} 个页面，{len(book.images)} 张图片）")


if __name__ == "__main__":
    main()
