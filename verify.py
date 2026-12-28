#!/usr/bin/env python3
"""Verify every link in the actual AZW3 deliverable, after decoding it."""

import argparse
import io
import json
from pathlib import Path
import re
import shutil
import struct
import zlib
import xml.etree.ElementTree as ET

import mobi
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent
DEFAULT = ROOT / "dist" / "English_Quiz_Grade2.azw3"


def local(tag):
    return tag.rsplit("}", 1)[-1]


def text(element):
    return "".join(element.itertext()).strip()


def decode_fonts(data):
    assert data[60:68] == b"BOOKMOBI", "不是 Kindle PalmDB 文件"
    count = struct.unpack_from(">H", data, 76)[0]
    offsets = [struct.unpack_from(">I", data, 78 + 8 * i)[0] for i in range(count)]
    offsets.append(len(data))
    records = [data[offsets[i]:offsets[i + 1]] for i in range(count)]
    header = records[0]
    assert header[16:20] == b"MOBI"
    assert struct.unpack_from(">I", header, 36)[0] == 8, "不是 KF8/AZW3"
    assert struct.unpack_from(">H", header, 12)[0] == 0, "文件不应加密"
    fonts = []
    for rec in records:
        if rec[:4] != b"FONT":
            continue
        _, flags, start, key_len, key_start = struct.unpack_from(">LLLLL", rec, 4)
        buf = bytearray(rec[start:])
        if flags & 2:
            key = rec[key_start:key_start + key_len]
            for i in range(min(1040, len(buf))):
                buf[i] ^= key[i % len(key)]
        if flags & 1:
            buf = zlib.decompress(buf)
        fonts.append(bytes(buf))
    assert fonts, "缺少内嵌中文字体"
    return fonts


def load(path):
    fonts = decode_fonts(path.read_bytes())
    tmp, _ = mobi.extract(str(path))
    base = Path(tmp) / "mobi8" / "OEBPS"
    font_files = list((base / "Fonts").glob("*"))
    assert len(font_files) == len(fonts)
    # Use decoded fonts only in the temporary desktop preview.
    for font_file, font in zip(sorted(font_files), fonts):
        font_file.write_bytes(font)

    pages = {}
    files = {}
    for file in sorted((base / "Text").glob("*.xhtml")):
        tree = ET.parse(file).getroot()
        body = next(e for e in tree.iter() if local(e.tag) == "body")
        ids = [e for e in body if e.get("id")]
        assert len(ids) == 1, file
        key = ids[0].get("id")
        assert key not in pages
        pages[key] = {"file": file, "tree": tree, "body": body, "links": []}
        files[file.resolve()] = key

    cmap = TTFont(io.BytesIO(fonts[0])).getBestCmap()
    for key, page in pages.items():
        for char in text(page["body"]):
            if not char.isspace():
                assert ord(char) in cmap, (key, char)
        for e in page["tree"].iter():
            tag = local(e.tag)
            assert tag != "script", "电子书不应包含脚本"
            if tag == "img":
                assert (page["file"].parent / e.get("src")).is_file()
            if tag == "a" and e.get("href"):
                href = e.get("href")
                assert ":" not in href, href
                filename, _, fragment = href.partition("#")
                target_file = (
                    (page["file"].parent / filename).resolve()
                    if filename else page["file"].resolve()
                )
                assert target_file in files, (key, href)
                target = files[target_file]
                if fragment:
                    assert fragment == target, (key, href)
                page["links"].append((text(e), target))
    return Path(tmp), pages


def verify(pages, questions):
    n = len(questions)
    visited = set()
    traversed = 0
    finals = set()

    def follow(key, index):
        nonlocal traversed
        target = pages[key]["links"][index][1]
        traversed += 1
        return target

    # Explore each reachable state together with the score accumulated so far.
    def walk(key, state):
        marker = (key, state)
        if marker in visited:
            return
        visited.add(marker)
        page = pages[key]
        content = text(page["body"])
        links = page["links"]
        kind, i, score, first_wrong = state

        if kind == "start":
            assert len(links) == 1
            walk(follow(key, 0), ("question", 0, 0, None))
            return

        if kind == "end":
            assert f"得分：{score} / {n}" in content, (key, content, score)
            finals.add(score)
            assert links == [("返回首页，再玩一次", "start")]
            follow(key, 0)
            return

        q = questions[i]
        answer = q["meaning"] if q["type"] == "meaning" else q["word"]

        if kind in ("question", "retry"):
            if kind == "question":
                assert f"第 {i + 1} 关 / 共 {n} 关" in content
                assert len(links) == 3
                if q["type"] == "picture":
                    assert any(local(e.tag) == "img" for e in page["body"].iter())
                else:
                    assert q["word"] in content
            else:
                assert "不对哦，再试一次" in content
                assert len(links) == 2

            for j, (label, _) in enumerate(links):
                match = re.fullmatch(r"([ABC])\.　(.+)", label)
                assert match, label
                choice_index = "ABC".index(match.group(1))
                assert match.group(2) == q["choices"][choice_index]
                assert choice_index != first_wrong
                correct = match.group(2) == answer
                target = follow(key, j)
                if kind == "question" and not correct:
                    walk(target, ("retry", i, score, choice_index))
                else:
                    new_score = score + int(kind == "question" and correct)
                    feedback = "correct" if correct else "learn"
                    walk(target, (feedback, i, new_score, first_wrong))
            return

        assert q["word"] in content and f'意思是“{q["meaning"]}”。' in content, (key, content)
        assert f"目前得分：{score} 分" in content, (key, content, score)
        if kind == "correct":
            expected = "这次答对了！" if first_wrong is not None else "答对了！得 1 分"
            assert expected in content
        else:
            assert "记住这个单词吧" in content
        assert len(links) == 1
        target = follow(key, 0)
        if i + 1 == n:
            walk(target, ("end", n, score, None))
        else:
            walk(target, ("question", i + 1, score, None))

    walk("start", ("start", 0, 0, None))
    reached = {key for key, _ in visited}
    assert reached == set(pages), set(pages) ^ reached
    assert finals == set(range(n + 1))
    for key, page in pages.items():
        for _, target in page["links"]:
            reverse = [t for _, t in pages[target]["links"]]
            assert key not in reverse, f"双向链接可能触发脚注弹窗：{key}, {target}"
    print(
        f"验证通过：{n} 道题，{len(pages)} 个页面，"
        f"{sum(len(p['links']) for p in pages.values())} 个链接；"
        f"所有选项、重试、0–{n} 分和重新开始均正确。"
    )


def browser_check(pages, questions, screenshots):
    from playwright.sync_api import sync_playwright

    file_to_key = {p["file"].resolve(): k for k, p in pages.items()}

    with sync_playwright() as pw:
        executable = shutil.which("google-chrome") or shutil.which("chromium")
        browser = pw.chromium.launch(
            executable_path=executable, args=["--no-sandbox"]
        ) if executable else pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 600, "height": 720},
            has_touch=True,
            is_mobile=False,
        )
        page = context.new_page()

        def current():
            from urllib.parse import unquote, urlparse
            return file_to_key[Path(unquote(urlparse(page.url).path)).resolve()]

        def tap(index):
            before = current()
            expected = pages[before]["links"][index][1]
            page.locator("a").nth(index).tap()
            page.wait_for_url(lambda _: current() == expected)
            page.wait_for_load_state()
            assert current() == expected

        # Render every decoded page at a conservative Kindle reading area.
        max_height = 0
        for key, info in pages.items():
            page.goto(info["file"].as_uri())
            page.evaluate("document.fonts.ready")
            page.evaluate("document.documentElement.style.fontSize = '26px'")
            metrics = page.evaluate("""() => {
              const links = [...document.querySelectorAll('a')].map(a => {
                const r = a.getBoundingClientRect();
                return {width:r.width, height:r.height, bottom:r.bottom};
              });
              const images = [...document.images].every(i => i.complete && i.naturalWidth > 0);
              const children = [...document.querySelector('body > div').children];
              return {
                bottom: Math.max(...children.map(e => e.getBoundingClientRect().bottom)),
                width: document.documentElement.scrollWidth,
                links, images
              };
            }""")
            assert metrics["images"], key
            assert metrics["width"] <= 600, (key, metrics)
            assert metrics["bottom"] <= 720, (key, metrics)
            for link in metrics["links"]:
                assert link["width"] >= 450 and link["height"] >= 55, (key, link)
            max_height = max(max_height, metrics["bottom"])

        # Play complete rounds by tapping: all correct, mixed, and all wrong.
        for mode in ("correct", "mixed", "wrong"):
            page.goto(pages["start"]["file"].as_uri())
            tap(0)
            score = 0
            for i, q in enumerate(questions):
                answer = q["meaning"] if q["type"] == "meaning" else q["word"]
                labels = [label for label, _ in pages[current()]["links"]]
                good = next(j for j, label in enumerate(labels) if label.endswith(f".　{answer}"))
                choose_good = mode == "correct" or (mode == "mixed" and i % 2 == 0)
                if choose_good:
                    tap(good)
                    score += 1
                    assert "答对了！得 1 分" in page.locator("body").inner_text()
                else:
                    tap(next(j for j in range(3) if j != good))
                    assert "不对哦，再试一次" in page.locator("body").inner_text()
                    retry_labels = [label for label, _ in pages[current()]["links"]]
                    retry_good = next(
                        j for j, label in enumerate(retry_labels)
                        if label.endswith(f".　{answer}")
                    )
                    if mode == "mixed":
                        tap(retry_good)
                        assert "这次答对了！" in page.locator("body").inner_text()
                    else:
                        tap(1 - retry_good)
                        assert "记住这个单词吧" in page.locator("body").inner_text()
                tap(0)
            assert f"得分：{score} / {len(questions)}" in page.locator("body").inner_text()
            tap(0)
            assert current() == "start"
            print(f"浏览器触摸测试通过：{mode}，得分 {score}/{len(questions)}")

        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            samples = {
                "start": "start",
                "word-question": "q1-s0",
                "correct": "ok1-s1",
                "retry": "retry1-s0-c0",
                "picture-question": "q2-s1",
                "score": "end-s8",
            }
            for name, key in samples.items():
                page.goto(pages[key]["file"].as_uri())
                page.evaluate("document.fonts.ready")
                page.evaluate("document.documentElement.style.fontSize = '26px'")
                page.screenshot(path=str(screenshots / f"{name}.png"))
        browser.close()
        print(f"浏览器布局检查通过：全部页面，最大内容高度 {max_height:.0f}/720 像素。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    questions = json.loads((ROOT / "questions.json").read_text(encoding="utf-8"))
    tmp, pages = load(args.file)
    try:
        verify(pages, questions)
        if args.browser or args.screenshots:
            browser_check(pages, questions, args.screenshots)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
