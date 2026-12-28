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
DEFAULT = ROOT.parent / "dist" / "Word_Snake_Grade2.azw3"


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



def paragraphs(page):
    return [text(e) for e in page["body"].iter() if local(e.tag) == "p"]


def image_info(page):
    from PIL import Image

    images = [e for e in page["body"].iter() if local(e.tag) == "img"]
    assert len(images) == 1
    e = images[0]
    path = (page["file"].parent / e.get("src")).resolve()
    with Image.open(path) as im:
        im.verify()
    return path, e.get("alt")


def verify(base, pages, data):
    visited = set()
    eaten = {edition: set() for edition in data}
    finals = {}
    link_count = sum(len(p["links"]) for p in pages.values())

    # Use the generated routes to check the geometry of each snake movement.
    from build import COLS, ROWS, DIRS, plan_route, split_levels

    routes = {}
    levels_by_edition = {}
    for edition, info in data.items():
        levels = split_levels(info["words"])
        levels_by_edition[edition] = levels
        assert [len(level) for level in levels] == [5, 3, 3, 5, 5, 4, 4, 6, 5, 3]
        assert [level[0]["unit"] for level in levels] == [f"Unit {i}" for i in range(1, 11)]
        assert [w for level in levels for w in level] == info["words"]
        for li, level in enumerate(levels):
            seed = (100 if edition == "new" else 200) + li
            routes[(edition, li)] = plan_route(seed, len(level))

    def check_snake(snake):
        assert len(set(snake)) == len(snake), snake
        for x, y in snake:
            assert 0 <= x < COLS and 0 <= y < ROWS
        for a, b in zip(snake, snake[1:]):
            assert abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1

    # State: edition, level, word index, score, retry, length.
    stack = [("start", None)]
    seen_states = set()

    while stack:
        key, state = stack.pop()
        marker = (key, state)
        if marker in seen_states:
            continue
        seen_states.add(marker)
        visited.add(key)
        page = pages[key]
        content = "\n".join(paragraphs(page))
        links = page["links"]

        if key == "start" or "-menu" in key:
            assert links, key
            for label, target in links:
                match = re.fullmatch(r"(new)-l(\d+)-w1-s0", target)
                if match:
                    edition, li = match.group(1), int(match.group(2)) - 1
                    stack.append((target, (edition, li, 0, 0, False, 2)))
                else:
                    assert target == "start" or "-menu" in target, (key, target)
                    stack.append((target, None))
            continue

        assert state is not None, key
        edition, li, k, score, retried, length = state
        level = levels_by_edition[edition][li]
        route = routes[(edition, li)]
        _, alt = image_info(page)
        assert alt == f"小蛇长度 {length}", (key, alt, length)

        if k == len(level):
            assert f"得分：{score} / {len(level)}" in content, (key, content)
            assert f"长度：{length}" in content
            assert length == 2 + len(level)
            check_snake(route[-1]["correct"]["end"])
            finals.setdefault((edition, li), set()).add(score)
            for label, target in links:
                if label == "玩下一单元":
                    stack.append((target, (edition, li + 1, 0, 0, False, 2)))
                elif label == "再玩这一单元":
                    stack.append((target, (edition, li, 0, 0, False, 2)))
                elif label in ("选择其他单元", "返回首页"):
                    stack.append((target, None))
                else:
                    raise AssertionError((key, label))
            continue

        word = level[k]
        assert f"请吃：“{word['meaning']}”" in content, (key, content)
        assert f"得分：{score}" in content and f"长度：{length}" in content, (key, content)
        assert length == 2 + k
        step = route[k]
        snake = step["snake"]
        check_snake(snake)
        assert len(snake) == length

        assert len(links) == (1 if retried else 2), (key, links)
        vocabulary = {w["word"]: w["meaning"] for w in data[edition]["words"]}
        correct_count = 0
        for label, target in links:
            match = re.fullmatch(r"向([上下左右]) ([↑↓←→])　([AB])\. (.+)", label)
            assert match, (key, label)
            direction, _, _, choice = match.groups()
            assert choice in vocabulary, (key, choice)
            correct = choice == word["word"]
            move = step["correct"] if correct else step["wrong"]
            assert direction == move["dir"]

            if correct:
                correct_count += 1
                cur = list(snake)
                dx, dy = DIRS[direction]
                for i, cell in enumerate(move["path"]):
                    assert cell == (cur[0][0] + dx, cur[0][1] + dy)
                    if i == len(move["path"]) - 1:
                        assert cell not in cur
                        cur.insert(0, cell)
                    else:
                        assert cell not in cur[:-1]
                        cur = [cell] + cur[:-1]
                new_score = score + (0 if retried else 1)
                new_length = length + 1
                assert len(cur) == new_length
                if k + 1 < len(level):
                    assert tuple(cur) == tuple(route[k + 1]["snake"])
                else:
                    assert tuple(cur) == tuple(route[-1]["correct"]["end"])
                target_text = "\n".join(paragraphs(pages[target]))
                expected = (
                    f"吃到了：{choice}（{word['meaning']}）"
                    f"+{0 if retried else 1}分"
                )
                assert expected in target_text, (key, target, target_text)
                eaten[edition].add(choice)
                stack.append(
                    (target, (edition, li, k + 1, new_score, False, new_length))
                )
            else:
                assert not retried
                target_text = "\n".join(paragraphs(pages[target]))
                assert f"{choice} 是“{vocabulary[choice]}”，再试一次。" in target_text
                stack.append((target, (edition, li, k, score, True, length)))
        assert correct_count == 1, (key, links)

    assert visited == set(pages), (set(pages) - visited, visited - set(pages))
    for edition, info in data.items():
        assert eaten[edition] == {w["word"] for w in info["words"]}
        for li, level in enumerate(levels_by_edition[edition]):
            assert finals[(edition, li)] == set(range(len(level) + 1))

    for key, page in pages.items():
        for _, target in page["links"]:
            reverse = [t for _, t in pages[target]["links"]]
            assert key not in reverse, f"双向链接可能触发脚注弹窗：{key}, {target}"

    toc_files = list(base.rglob("*.ncx"))
    assert toc_files, "缺少目录"
    toc = toc_files[0].read_text(encoding="utf-8")
    for label in ("首页", "第 1–5 单元", "第 6–10 单元"):
        assert label in toc, (label, toc)

    print(
        f"验证通过：{len(pages)} 个页面，{link_count} 个链接；"
        f"共 {len(eaten['new'])} 个词条；"
        "移动、增长、得分、重试和重新开始均正确。"
    )


def browser_check(pages, data, screenshots):
    from urllib.parse import unquote, urlparse
    from playwright.sync_api import sync_playwright

    file_to_key = {p["file"].resolve(): k for k, p in pages.items()}
    with sync_playwright() as pw:
        executable = shutil.which("google-chrome") or shutil.which("chromium")
        browser = (
            pw.chromium.launch(executable_path=executable, args=["--no-sandbox"])
            if executable else pw.chromium.launch()
        )
        context = browser.new_context(
            viewport={"width": 600, "height": 720},
            has_touch=True,
            java_script_enabled=True,
        )
        page = context.new_page()

        def current():
            return file_to_key[Path(unquote(urlparse(page.url).path)).resolve()]

        def prepare():
            page.evaluate("document.fonts.ready")
            page.evaluate("document.documentElement.style.fontSize = '26px'")

        def open_page(key):
            page.goto(pages[key]["file"].as_uri())
            prepare()

        def tap(label_or_index):
            prepare()
            before = current()
            links = pages[before]["links"]
            if isinstance(label_or_index, int):
                index = label_or_index
            else:
                matches = [
                    i for i, (label, _) in enumerate(links)
                    if label == label_or_index or label.endswith(". " + label_or_index)
                ]
                assert len(matches) == 1, (before, label_or_index, links)
                index = matches[0]
            expected = links[index][1]
            page.locator("a").nth(index).tap()
            page.wait_for_url(lambda _: current() == expected)
            page.wait_for_load_state()
            prepare()
            assert current() == expected

        max_height = 0
        for key in pages:
            open_page(key)
            metrics = page.evaluate("""() => {
              const links = [...document.querySelectorAll('a')].map(a => {
                const r = a.getBoundingClientRect();
                return {width:r.width, height:r.height, bottom:r.bottom,
                        overflow:a.scrollWidth > a.clientWidth + 1};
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
            assert metrics["bottom"] <= 720, (key, metrics, text(pages[key]["body"]))
            for item in metrics["links"]:
                assert item["width"] >= 450 and item["height"] >= 55, (key, item)
                assert not item["overflow"], (key, item)
            max_height = max(max_height, metrics["bottom"])

        from build import split_levels, unit_label

        saved = []

        def capture(name):
            if screenshots:
                screenshots.mkdir(parents=True, exist_ok=True)
                path = screenshots / f"{name}.png"
                page.screenshot(path=str(path))
                saved.append(path)

        for edition, info in data.items():
            levels = split_levels(info["words"])
            for mode in ("correct", "mixed", "wrong"):
                open_page("start")
                if edition == "new" and mode == "correct":
                    capture("01-home")
                tap("第 1–5 单元")
                if edition == "new" and mode == "correct":
                    capture("02-levels")
                tap(unit_label(0, levels[0]))

                # Play every level sequentially in the mixed run; otherwise one level.
                play_levels = levels if mode == "mixed" else levels[:1]
                for li, level in enumerate(play_levels):
                    score = 0
                    for k, word in enumerate(level):
                        body = page.locator("body").inner_text()
                        assert f"长度：{k + 2}" in body, body
                        if edition == "new" and mode == "correct" and k == 0:
                            capture("03-game")
                        mistake = mode == "wrong" or (mode == "mixed" and k % 2 == 1)
                        if mistake:
                            links = pages[current()]["links"]
                            wrong = next(
                                i for i, (label, _) in enumerate(links)
                                if not label.endswith(". " + word["word"])
                            )
                            tap(wrong)
                            assert "再试一次" in page.locator("body").inner_text()
                            assert f"长度：{k + 2}" in page.locator("body").inner_text()
                            if edition == "new" and mode == "mixed" and li == 0 and k == 1:
                                capture("05-retry")
                        else:
                            score += 1
                        tap(word["word"])
                        body = page.locator("body").inner_text()
                        assert f"吃到了：{word['word']}（{word['meaning']}）" in body, body
                        assert f"长度：{k + 3}" in body, body
                        if edition == "new" and mode == "correct" and k == 0:
                            capture("04-growth")
                    body = page.locator("body").inner_text()
                    assert f"得分：{score} / {len(level)}" in body, body
                    if edition == "new" and mode == "mixed" and li == 0:
                        capture("06-score")
                    if li + 1 < len(play_levels):
                        tap("玩下一单元")
                tap("返回首页")
                assert current() == "start"
                print(f"浏览器触摸测试通过：{info['name']}，{mode}，{len(play_levels)} 单元")

            # Open the last level through the second menu page and restart it.
            open_page("start")
            tap("第 1–5 单元")
            tap("更多单元")
            last = len(levels) - 1
            tap(unit_label(last, levels[last]))
            for word in levels[last]:
                tap(word["word"])
            assert "全部单元完成！" in page.locator("body").inner_text()
            tap("再玩这一单元")
            assert "得分：0　长度：2" in page.locator("body").inner_text()

        browser.close()
        print(f"浏览器布局检查通过：全部页面，最大内容高度 {max_height:.0f}/720 像素。")
        for path in saved:
            print(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    data = json.loads((ROOT / "words.json").read_text(encoding="utf-8"))
    tmp, pages = load(args.file)
    try:
        verify(tmp / "mobi8" / "OEBPS", pages, data)
        if args.browser or args.screenshots:
            browser_check(pages, data, args.screenshots)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
