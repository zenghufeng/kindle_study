#!/usr/bin/env python3
"""Build an offline, hyperlink-based English quiz for stock Kindle 8."""

import argparse
import html
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
TITLE = "英语单词闯关"
OUTPUT = ROOT / "dist" / "English_Quiz_Grade2.azw3"
FONT = ROOT / "assets" / "quiz-font.ttf"
SYSTEM_FONT = Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc")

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
p { margin: 0.35em 0; padding: 0; text-indent: 0; text-align: center; }
.small { font-size: 0.95em; }
.title { font-size: 1.9em; font-weight: bold; margin: 0.5em 0; }
.word { font-size: 2.3em; font-weight: bold; margin: 0.15em 0; }
.result { font-size: 1.8em; font-weight: bold; margin: 0.6em 0 0.4em 0; }
.picture { margin: 0.1em 0; }
img { width: 300px; height: 180px; }
a.button {
  display: block;
  border: 2px solid #000000;
  border-radius: 8px;
  padding: 0.4em 0.2em;
  margin: 0.4em 0;
  font-size: 1.6em;
  font-weight: bold;
  color: #000000;
  background-color: #ffffff;
  text-align: center;
  text-decoration: underline;
}
"""


def esc(value):
    return html.escape(str(value), quote=True)


def button(target, label):
    return f'<a class="button" href="{target}.xhtml#{target}">{esc(label)}</a>\n'


def correct_index(q):
    answer = q["meaning"] if q["type"] == "meaning" else q["word"]
    return q["choices"].index(answer)


def choice_explanation(q, index):
    choice = q["choices"][index]
    if q["type"] == "picture":
        return f'{choice} 是“{q["choice_meanings"][index]}”。'
    return f'你选的是“{choice}”。'


def prompt(q, i, total):
    out = f'<p class="small">第 {i + 1} 关 / 共 {total} 关</p>\n'
    if q["type"] == "meaning":
        out += '<p>这个单词是什么意思？</p>\n'
        out += f'<p class="word">{esc(q["word"])}</p>\n'
    else:
        out += '<p>看图，选出正确的英文单词。</p>\n'
        out += f'<p class="picture"><img src="images/{q["word"]}.png" alt="题目图片" width="300" height="180"/></p>\n'
    return out


def make_pages(questions):
    """Precompute every reachable question/score state; ebooks cannot run scripts."""
    pages = {}
    n = len(questions)

    def add(key, body):
        assert key not in pages, key
        pages[key] = body

    def next_page(i, score):
        return f"q{i + 2}-s{score}" if i + 1 < n else f"end-s{score}"

    def next_button(i, score):
        label = "进入下一关" if i + 1 < n else "查看我的得分"
        return button(next_page(i, score), label)

    add(
        "start",
        f'<p class="title">{TITLE}</p>\n'
        f"<p>二年级英语 · 共 {n} 关</p>\n"
        "<p>点一下你选的答案，</p>\n"
        "<p>看看自己答对了没有。</p>\n"
        "<p>第一次就答对，得 1 分。</p>\n"
        "<p>答错了，还可以再试一次。</p>\n"
        "<p class=\"small\">请点带下划线的文字，不要左右翻页。</p>\n"
        + button("q1-s0", "开始闯关"),
    )

    for i, q in enumerate(questions):
        answer = correct_index(q)
        pair = f'<p class="word">{esc(q["word"])}</p>\n<p>意思是“{esc(q["meaning"])}”。</p>\n'
        for s in range(i + 1):
            suffix = f"{i + 1}-s{s}"
            body = prompt(q, i, n)
            for j, choice in enumerate(q["choices"]):
                target = (
                    f"ok{i + 1}-s{s + 1}"
                    if j == answer
                    else f"retry{suffix}-c{j}"
                )
                body += button(target, f'{"ABC"[j]}.　{choice}')
            add(f"q{suffix}", body)

            add(
                f"ok{i + 1}-s{s + 1}",
                '<p class="result">答对了！得 1 分</p>\n'
                + pair
                + f"<p>目前得分：{s + 1} 分</p>\n"
                + next_button(i, s + 1),
            )

            for j in range(len(q["choices"])):
                if j == answer:
                    continue
                retry = '<p class="result">不对哦，再试一次</p>\n'
                retry += f"<p>{esc(choice_explanation(q, j))}</p>\n"
                if q["type"] == "meaning":
                    retry += f'<p>请再选一次：<b>{esc(q["word"])}</b></p>\n'
                else:
                    retry += f'<p>请再选一次：“{esc(q["meaning"])}”的英文</p>\n'
                for k, choice in enumerate(q["choices"]):
                    if k == j:
                        continue
                    target = (
                        f"fixed{suffix}" if k == answer else f"learn{suffix}"
                    )
                    retry += button(target, f'{"ABC"[k]}.　{choice}')
                add(f"retry{suffix}-c{j}", retry)

            add(
                f"fixed{suffix}",
                '<p class="result">这次答对了！</p>\n'
                + pair
                + f"<p>目前得分：{s} 分</p>\n"
                + next_button(i, s),
            )
            add(
                f"learn{suffix}",
                '<p class="result">记住这个单词吧</p>\n'
                + pair
                + f"<p>目前得分：{s} 分</p>\n"
                + next_button(i, s),
            )

    for s in range(n + 1):
        message = "太棒了，全部答对！" if s == n else "你完成了全部挑战！"
        add(
            f"end-s{s}",
            f'<p class="title">闯关完成</p>\n'
            f'<p class="result">得分：{s} / {n}</p>\n'
            f"<p>{message}</p>\n"
            "<p>得分只计算第一次就答对的题。</p>\n"
            + button("start", "返回首页，再玩一次"),
        )
    return pages


def draw_picture(word):
    scale = 3
    im = Image.new("L", (440 * scale, 264 * scale), 255)
    d = ImageDraw.Draw(im)

    def pts(seq):
        return [(x * scale, y * scale) for x, y in seq]

    def box(b):
        return tuple(v * scale for v in b)

    def line(seq, w=6):
        d.line(pts(seq), fill=0, width=w * scale, joint="curve")

    def ellipse(b, fill=255, w=6):
        d.ellipse(box(b), fill=fill, outline=0, width=w * scale)

    def poly(seq, fill=255, w=6):
        d.polygon(pts(seq), fill=fill)
        line(list(seq) + [seq[0]], w)

    if word == "apple":
        curves = [
            ((220, 88), (175, 55), (130, 85), (135, 140)),
            ((135, 140), (137, 190), (170, 240), (200, 228)),
            ((200, 228), (212, 222), (228, 222), (240, 228)),
            ((240, 228), (275, 240), (305, 185), (305, 140)),
            ((305, 140), (308, 85), (265, 55), (220, 88)),
        ]
        outline = []
        for p0, p1, p2, p3 in curves:
            for step in range(20):
                t = step / 20
                u = 1 - t
                outline.append(tuple(
                    u**3 * p0[k] + 3 * u**2 * t * p1[k]
                    + 3 * u * t**2 * p2[k] + t**3 * p3[k]
                    for k in range(2)
                ))
        poly(outline)
        line([(220, 88), (224, 35)])
        poly([(228, 62), (255, 30), (296, 32), (273, 62)])
        line([(165, 135), (160, 165)], 5)
    elif word == "sun":
        ellipse((153, 65, 287, 199))
        for k in range(12):
            a = k * math.pi / 6
            line([
                (220 + 88 * math.cos(a), 132 + 88 * math.sin(a)),
                (220 + 116 * math.cos(a), 132 + 116 * math.sin(a)),
            ])
        ellipse((194, 112, 204, 122), fill=0)
        ellipse((236, 112, 246, 122), fill=0)
        d.arc(box((193, 120, 247, 166)), 20, 160, fill=0, width=5 * scale)
    elif word == "fish":
        poly([(285, 132), (365, 65), (365, 199)])
        ellipse((85, 65, 305, 199))
        ellipse((125, 108, 143, 126), fill=0)
        d.arc(box((130, 85, 190, 180)), -65, 65, fill=0, width=5 * scale)
        poly([(205, 130), (250, 105), (245, 160)], w=5)
    elif word == "book":
        poly([(220, 65), (160, 43), (85, 48), (85, 211), (160, 207), (220, 230)])
        poly([(220, 65), (280, 43), (355, 48), (355, 211), (280, 207), (220, 230)])
        for y in (88, 122, 156):
            line([(112, y), (190, y + 12)], 4)
            line([(250, y + 12), (328, y)], 4)
    elif word == "rabbit":
        ellipse((166, 12, 211, 125))
        ellipse((229, 12, 274, 125))
        ellipse((137, 91, 303, 245))
        ellipse((177, 143, 193, 163), fill=0)
        ellipse((247, 143, 263, 163), fill=0)
        poly([(207, 181), (233, 181), (220, 195)], fill=0, w=3)
        line([(220, 195), (220, 211), (202, 218)], 4)
        line([(220, 211), (238, 218)], 4)
    else:
        raise ValueError(f"No picture for {word}")

    im = im.resize((440, 264), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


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
    chars = set(text) - set("\r\n\t")
    if FONT.exists():
        existing = TTFont(FONT).getBestCmap()
        if all(ord(c) in existing for c in chars):
            return
    if not SYSTEM_FONT.exists():
        raise SystemExit(
            "需要中文字体：请安装 fonts-wqy-microhei，或提供 assets/quiz-font.ttf。"
        )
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


def build_epub(path, questions):
    import re

    pages = make_pages(questions)
    documents = {key: xhtml(key, body) for key, body in pages.items()}
    visible = " ".join(
        html.unescape(re.sub(r"<[^>]+>", "", body)) for body in pages.values()
    )
    prepare_font(visible + TITLE + "开始")
    pictures = sorted({q["word"] for q in questions if q["type"] == "picture"})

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
    for word in pictures:
        manifest.append(
            f'<item id="img-{word}" href="images/{word}.png" media-type="image/png"/>'
        )

    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="bookid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>{TITLE}</dc:title>
<dc:language>zh-CN</dc:language>
<dc:creator>家庭学习</dc:creator>
<dc:identifier id="bookid">urn:uuid:6c3d7a21-4f80-4b9e-9d52-202600000002</dc:identifier>
</metadata>
<manifest>{''.join(manifest)}</manifest>
<spine toc="ncx">{''.join(spine)}</spine>
<guide><reference type="text" title="开始" href="start.xhtml"/></guide>
</package>"""
    ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
<head><meta name="dtb:uid" content="urn:uuid:6c3d7a21-4f80-4b9e-9d52-202600000002"/></head>
<docTitle><text>{TITLE}</text></docTitle>
<navMap><navPoint id="nav-start" playOrder="1">
<navLabel><text>开始闯关</text></navLabel><content src="start.xhtml#start"/>
</navPoint></navMap></ncx>"""

    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)

        def write(name, data):
            z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)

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
        for word in pictures:
            write(f"OEBPS/images/{word}.png", draw_picture(word))
        for key, doc in documents.items():
            write(f"OEBPS/{key}.xhtml", doc)
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epub", type=Path, help="另外保存一份 EPUB，供电脑上检查")
    args = parser.parse_args()
    questions = json.loads((ROOT / "questions.json").read_text(encoding="utf-8"))
    converter = shutil.which("ebook-convert")
    if not converter:
        raise SystemExit("请先安装 Calibre，并确保 ebook-convert 在 PATH 中。")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        epub = Path(tmp) / "quiz.epub"
        pages = build_epub(epub, questions)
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
                "--level1-toc", "//h:div[@id='start']",
                "--toc-threshold", "0",
                "--start-reading-at", "//h:div[@id='start']",
                "--margin-top", "0", "--margin-bottom", "0",
                "--margin-left", "5", "--margin-right", "5",
            ],
            check=True,
            env=env,
        )
        shutil.copyfile(converted, OUTPUT)
    print(f"已生成 {OUTPUT}（{len(questions)} 道题，{len(pages)} 个页面）")


if __name__ == "__main__":
    main()
