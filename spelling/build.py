#!/usr/bin/env python3
"""Build an offline spelling game using only internal links in a reflowable AZW3."""

import argparse
import html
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

ROOT = Path(__file__).resolve().parent
TITLE = "英语单词拼写"
OUTPUT = ROOT / "dist" / "English_Spelling_Grade2.azw3"
FONT = ROOT / "assets" / "quiz-font.ttf"
SYSTEM_FONT = Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc")
BOOK_ID = "urn:uuid:6c3d7a21-4f80-4b9e-9d52-202600000003"

CSS = """
@font-face {
  font-family: "QuizFont";
  src: url("quiz-font.ttf");
  font-weight: normal;
  font-style: normal;
}
body {
  font-family: "QuizFont", sans-serif;
  color: #000000;
  background-color: #ffffff;
  margin: 0;
  padding: 0;
  text-align: center;
  line-height: 1.2;
}
p { margin: 0.25em 0; padding: 0; text-indent: 0; text-align: center; }
.header { font-size: 0.95em; font-weight: bold; margin: 0 0 0.1em 0; }
.title { font-size: 1.8em; font-weight: bold; margin: 0.3em 0; }
.picture { margin: 0; }
img { width: 320px; height: 160px; }
.meaning { font-size: 1.4em; font-weight: bold; margin: 0.05em 0 0.1em 0; }
.spelling {
  font-weight: bold;
  padding: 24px 0 22px 0;
  margin: 0;
  line-height: 1.15;
  text-align: center;
}
.answer {
  font-size: 1.6em;
  font-weight: bold;
  border-top: 2px solid #000000;
  border-bottom: 2px solid #000000;
  padding: 0.2em 0;
  margin: 0.2em 0;
  line-height: 1.3;
  text-align: center;
}
.feedback { font-size: 0.9em; margin: 0.1em 0 0.15em 0; }
.result { font-size: 1.6em; font-weight: bold; margin: 0.3em 0; }
table { width: 100%; border-collapse: separate; border-spacing: 6px; table-layout: fixed; margin: 0; }
td { padding: 0; text-align: center; vertical-align: middle; }
table.slots { width: 100%; border-collapse: collapse; border-spacing: 0; table-layout: fixed; margin: 0; }
td.slot { padding: 0; vertical-align: bottom; white-space: nowrap; }
td.gap, td.side { padding: 0; }
span.blank {
  display: block;
  border-bottom: 3px solid #000000;
  margin: 0 3px;
  padding: 0 0 2px 0;
  text-align: center;
  white-space: nowrap;
  line-height: 1.15;
}
a.letter, span.letter {
  display: block;
  border: 3px solid #000000;
  border-radius: 8px;
  padding: 0.26em 0;
  font-size: 2.6em;
  font-weight: bold;
  line-height: 1;
  color: #000000;
  text-align: center;
  text-decoration: none;
}
a.control, span.control {
  display: block;
  border: 2px solid #000000;
  border-radius: 6px;
  padding: 0.45em 0.05em;
  font-size: 1em;
  font-weight: bold;
  line-height: 1.2;
  color: #000000;
  text-align: center;
  text-decoration: none;
}
span.control { border-color: #aaaaaa; color: #777777; text-decoration: none; }
a.button {
  display: block;
  border: 2px solid #000000;
  border-radius: 8px;
  padding: 0.4em 0.2em;
  margin: 0.4em 0;
  font-size: 1.3em;
  font-weight: bold;
  color: #000000;
  text-align: center;
  text-decoration: underline;
}
"""


def esc(value):
    return html.escape(str(value), quote=True)


def image_name(word):
    return word.replace(" ", "_") + ".png"


def link(target, label, cls="button", back=False):
    direction = "B" if back else "F"
    return f'<a class="{cls}" href="@{direction}:{target}">{esc(label)}</a>'


def inactive(label, cls="control"):
    return f'<span class="{cls}">{esc(label)}</span>'


def grid(cells, columns):
    rows = []
    for i in range(0, len(cells), columns):
        row = cells[i:i + columns]
        tds = "".join(
            f'<td style="width:{100 / columns:.2f}%">{cell}</td>' for cell in row
        )
        tds += "".join(
            f'<td style="width:{100 / columns:.2f}%"></td>'
            for _ in range(columns - len(row))
        )
        rows.append(f"<tr>{tds}</tr>")
    return '<table class="grid">' + "".join(rows) + "</table>\n"


def letters_of(word):
    return [c for c in word if c != " "]


def choices_of(word):
    choices = list(dict.fromkeys(letters_of(word)))
    random.Random(word).shuffle(choices)
    if choices == list(dict.fromkeys(letters_of(word))) and len(choices) > 1:
        choices = choices[1:] + choices[:1]
    return choices


def columns_for(count):
    """Keep the letter choices to at most two rows of large buttons."""
    return 3 if count <= 3 else min(5, (count + 1) // 2)


def spelling(word, count, error=False):
    """One line of underline blanks. A single table row cannot wrap."""
    parts = word.split(" ")
    letters = letters_of(word)
    gap = 0.6
    units = len(letters) + gap * (len(parts) - 1)
    # Widths are percentages of the reading area, so the row stays on one line.
    pitch = min(10.5, 100 / units)
    side = (100 - pitch * units) / 2
    if side <= 0.5:
        pitch, side = 100 / units, 0
    # Font size in em, assuming a 26px base font on a ~580px reading width.
    pitch_px = pitch / 100 * 580
    widest = max({"m": 0.88, "w": 0.74}.get(c, 0.64) for c in letters)
    font = min(2.7, int(pitch_px / widest / 26 * 10) / 10)

    def pct(width):
        return f"{int(width * 100) / 100:.2f}%"

    def spacer(cls, width):
        return f'<td class="{cls}" style="width:{pct(width)}"></td>'

    cells = []
    if side > 0.5:
        cells.append(spacer("side", side))
    used = 0
    for i, part in enumerate(parts):
        if i:
            cells.append(spacer("gap", pitch * gap))
        for c in part:
            if used < count:
                content = esc(c)
            elif used == count and error:
                content = "×"
            else:
                content = "&#160;"
            cells.append(
                f'<td class="slot" style="width:{pct(pitch)}">'
                f'<span class="blank">{content}</span></td>'
            )
            used += 1
    if side > 0.5:
        cells.append(spacer("side", side))
    return (
        '<div class="spelling">'
        f'<table class="slots" style="font-size:{font:.1f}em"><tr>{"".join(cells)}</tr></table>'
        "</div>\n"
    )


def state(u, w, s, p, error=False):
    return f"u{u}-w{w + 1}-s{s}-p{p}" + ("-e" if error else "")


def make_logical_pages(data):
    pages = {}
    units = data["units"]

    def add(key, body):
        assert key not in pages, key
        pages[key] = body

    for half in range(2):
        key = "start" if half == 0 else "menu2"
        body = f'<p class="title">{TITLE}</p>\n'
        body += "<p>上海牛津英语 · 二年级上册</p>\n"
        for unit in units[half * 5:(half + 1) * 5]:
            u = unit["unit"]
            label = f'第{u}单元　{unit["title_zh"]}（{len(unit["words"])}题）'
            body += link(state(u, 0, 0, 0), label) + "\n"
        if half == 0:
            body += link("menu2", "下一页：第6至10单元") + "\n"
        else:
            body += link("start", "上一页：第1至5单元", back=True) + "\n"
        body += '<p class="feedback">请点屏幕上的按钮，不要左右翻页。</p>\n'
        add(key, body)

    for unit in units:
        u = unit["unit"]
        words = unit["words"]
        n = len(words)
        home = "start" if u <= 5 else "menu2"

        for w, item in enumerate(words):
            word = item["word"]
            letters = letters_of(word)
            choices = choices_of(word)
            columns = columns_for(len(choices))
            picture = (
                f'<p class="picture"><img src="images/{image_name(word)}" '
                f'alt="题目图片" width="320" height="160"/></p>\n'
                f'<p class="meaning">{esc(item["meaning"])}</p>\n'
            )

            for s in range(w + 1):
                header = (
                    f'<p class="header">第{u}单元　{w + 1}/{n}题　'
                    f'<b>得分：{s}</b></p>\n'
                )
                success = f"u{u}-w{w + 1}-s{s + 1}-ok"
                skipped = f"u{u}-w{w + 1}-s{s}-skip"

                for p in range(len(letters)):
                    for error in (False, True):
                        key = state(u, w, s, p, error)
                        cells = []
                        for c in choices:
                            label = c
                            if c == letters[p]:
                                target = (
                                    success if p + 1 == len(letters)
                                    else state(u, w, s, p + 1)
                                )
                                cells.append(link(target, label, "letter"))
                            elif error:
                                cells.append(
                                    f'<a class="letter" href="@R:{key}">{esc(label)}</a>'
                                )
                            else:
                                cells.append(
                                    link(state(u, w, s, p, True), label, "letter")
                                )

                        if error:
                            delete = link(state(u, w, s, p), "删除", "control", back=True)
                            feedback = "选错了，不加分。请重新选择字母。"
                        elif p > 0:
                            delete = link(
                                state(u, w, s, p - 1), "删除", "control", back=True
                            )
                            feedback = "按顺序点下面的字母。"
                        else:
                            delete = inactive("删除")
                            feedback = "按顺序点下面的字母。"

                        if p > 0 or error:
                            retry = link(
                                state(u, w, s, 0), "重拼", "control", back=True
                            )
                        else:
                            retry = inactive("重拼")
                        skip = link(skipped, "看答案", "control")
                        body = (
                            header + picture + spelling(word, p, error)
                            + f'<p class="feedback">{feedback}</p>\n'
                            + grid(cells, columns)
                            + grid([delete, retry, skip], 3)
                        )
                        add(key, body)

                for correct in (True, False):
                    new_score = s + int(correct)
                    key = success if correct else skipped
                    target = (
                        state(u, w + 1, new_score, 0)
                        if w + 1 < n else f"u{u}-end-s{new_score}"
                    )
                    message = "答对了！加 1 分" if correct else "记住这个拼写，本题不加分"
                    body = (
                        f'<p class="header">第{u}单元　{w + 1}/{n}题</p>\n'
                        + picture
                        + f'<p class="result">{message}</p>\n'
                        + f'<p class="answer">{esc(word)}</p>\n'
                        + f'<p class="meaning">得分：{new_score}</p>\n'
                        + link(target, "下一题" if w + 1 < n else "查看本单元得分")
                    )
                    add(key, body)

        for s in range(n + 1):
            message = "太棒了，全部拼对！" if s == n else "本单元完成！"
            body = (
                f'<p class="title">第{u}单元　{esc(unit["title_zh"])}</p>\n'
                f'<p class="result">得分：{s} / {n}</p>\n'
                f"<p>{message}</p>\n"
                + link(state(u, 0, 0, 0), "再玩本单元", back=True) + "\n"
            )
            if u < len(units):
                body += link(state(u + 1, 0, 0, 0), "进入下一单元") + "\n"
            body += link(home, "返回单元目录", back=True) + "\n"
            add(f"u{u}-end-s{s}", body)
    return pages


LINK = re.compile(r'href="@([FBR]):([^"]+)"')


def variant(key, v):
    return key if v == 0 else f"{key}-{'b' if v == 1 else 'c'}"


def make_pages(data):
    """
    Duplicate states so deletion and retry never create reciprocal links,
    which Kindle can mistake for footnote pop-ups.
    Forward links preserve the copy; backward links switch to the other copy.
    Error pages have a third copy so repeated wrong choices also avoid reciprocal links.
    """
    logical = make_logical_pages(data)
    pages = {}
    for v in (0, 1, 2):
        for key, body in logical.items():
            if v == 2 and not key.endswith("-e"):
                continue

            def replace(match):
                direction, target = match.groups()
                assert target in logical, target
                if direction == "R":
                    tv = (v + 1) % 3
                elif v == 2:
                    tv = 0
                else:
                    tv = v if direction == "F" else 1 - v
                dest = variant(target, tv)
                return f'href="{dest}.xhtml#{dest}"'

            pages[variant(key, v)] = LINK.sub(replace, body)
    return pages


def xhtml(key, body):
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh-CN" lang="zh-CN">\n'
        f'<head><meta charset="utf-8"/><title>{TITLE}</title>'
        '<link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
        f'<body><div id="{key}">\n{body}</div></body></html>\n'
    )


def prepare_font(text):
    chars = {c for c in text if not c.isspace()}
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
    pages = make_pages(data)
    visible = " ".join(
        html.unescape(re.sub(r"<[^>]+>", "", body)) for body in pages.values()
    )
    toc = [("start", "单元目录")]
    for unit in data["units"]:
        toc.append((
            state(unit["unit"], 0, 0, 0),
            f'第{unit["unit"]}单元 {unit["title_zh"]}',
        ))
    prepare_font(visible + TITLE + "".join(label for _, label in toc))

    manifest = [
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="css" href="style.css" media-type="text/css"/>',
        '<item id="font" href="quiz-font.ttf" media-type="application/x-font-ttf"/>',
    ]
    spine = []
    for key in pages:
        manifest.append(
            f'<item id="{key}" href="{key}.xhtml" media-type="application/xhtml+xml"/>'
        )
        spine.append(f'<itemref idref="{key}"/>')
    pictures = sorted({
        image_name(w["word"]) for unit in data["units"] for w in unit["words"]
    })
    for i, name in enumerate(pictures):
        manifest.append(
            f'<item id="img{i}" href="images/{name}" media-type="image/png"/>'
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
<guide><reference type="text" title="开始" href="start.xhtml"/></guide>
</package>"""
    nav = "".join(
        f'<navPoint id="nav{i}" playOrder="{i + 1}"><navLabel><text>{esc(label)}</text>'
        f'</navLabel><content src="{key}.xhtml#{key}"/></navPoint>'
        for i, (key, label) in enumerate(toc)
    )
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
        write("OEBPS/quiz-font.ttf", FONT.read_bytes())
        for name in pictures:
            write(f"OEBPS/images/{name}", (ROOT / "assets" / "images" / name).read_bytes())
        for key, body in pages.items():
            write(f"OEBPS/{key}.xhtml", xhtml(key, body))
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epub", type=Path, help="另外保存一份 EPUB，供电脑上检查")
    args = parser.parse_args()
    data = json.loads((ROOT / "vocabulary.json").read_text(encoding="utf-8"))
    converter = shutil.which("ebook-convert")
    if not converter:
        raise SystemExit("请先安装 Calibre，并确保 ebook-convert 在 PATH 中。")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        epub = Path(tmp) / "spelling.epub"
        pages = build_epub(epub, data)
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
    count = sum(len(u["words"]) for u in data["units"])
    print(f"已生成 {OUTPUT}（{count} 道题，{len(pages)} 个页面）")


if __name__ == "__main__":
    main()
