#!/usr/bin/env python3
"""Verify the spelling game in the decoded AZW3 deliverable."""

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
DEFAULT = ROOT / "dist" / "English_Spelling_Grade2.azw3"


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



def by_class(page, cls):
    return [
        e for e in page["body"].iter()
        if cls in (e.get("class") or "").split()
    ]


def content(page):
    return "".join(page["body"].itertext())


def compact(value):
    return re.sub(r"\s+", "", value)


def verify(pages, data):
    from collections import deque

    units = {u["unit"]: u for u in data["units"]}
    queue = deque([("start", ("menu", 0))])
    visited = {}
    finals = {u: set() for u in units}
    reached_words = set()
    transitions = 0
    images = {}

    def push(target, state):
        nonlocal transitions
        transitions += 1
        if target in visited:
            assert visited[target] == state, (
                "同一页面出现不同的游戏状态", target, visited[target], state
            )
        else:
            visited[target] = state
            queue.append((target, state))

    visited["start"] = ("menu", 0)
    while queue:
        key, st = queue.popleft()
        page = pages[key]
        links = page["links"]
        labels = [label for label, _ in links]
        assert len(labels) == len(set(labels)), (key, labels)
        mapping = dict(links)
        body = compact(content(page))
        kind = st[0]

        if kind == "menu":
            half = st[1]
            expected_units = list(range(1, 6)) if half == 0 else list(range(6, 11))
            assert len(links) == 6, (key, links)
            for u in expected_units:
                unit = units[u]
                label = f'第{u}单元　{unit["title_zh"]}（{len(unit["words"])}题）'
                assert label in mapping, (key, label, labels)
                push(mapping[label], ("play", u, 0, 0, 0, False))
            other = 1 - half
            label = "下一页：第6至10单元" if half == 0 else "上一页：第1至5单元"
            push(mapping[label], ("menu", other))
            continue

        u = st[1]
        unit = units[u]
        words = unit["words"]
        n = len(words)

        if kind == "end":
            score = st[2]
            assert f"得分：{score}/{n}" in body, (key, body, st)
            assert f"第{u}单元" in body
            finals[u].add(score)
            expected = {"再玩本单元", "返回单元目录"}
            if u < len(units):
                expected.add("进入下一单元")
            assert set(labels) == expected, (key, labels)
            push(mapping["再玩本单元"], ("play", u, 0, 0, 0, False))
            push(mapping["返回单元目录"], ("menu", 0 if u <= 5 else 1))
            if u < len(units):
                push(mapping["进入下一单元"], ("play", u + 1, 0, 0, 0, False))
            continue

        w = st[2]
        item = words[w]
        word = item["word"]
        letters = [c for c in word if c != " "]
        reached_words.add((u, w))

        pics = [e for e in page["body"].iter() if local(e.tag) == "img"]
        assert len(pics) == 1, key
        image_path = (page["file"].parent / pics[0].get("src")).resolve()
        assert image_path.is_file()
        previous = images.setdefault((u, w), image_path)
        assert previous == image_path, (key, "图片不一致")
        meanings = by_class(page, "meaning")
        assert meanings and text(meanings[0]) == item["meaning"], (key, body)
        assert f"第{u}单元" in body and f"{w + 1}/{n}题" in body, (key, body)

        if kind == "play":
            _, _, _, score, pos, error = st
            assert f"得分：{score}" in compact(text(by_class(page, "header")[0])), (key, body, st)
            area = by_class(page, "spelling")[0]
            rows = [e for e in area.iter() if local(e.tag) == "tr"]
            assert len(rows) == 1, (key, "拼写区应只有一行")
            blanks = by_class(page, "blank")
            shown = [text(e) for e in blanks]
            expected_shown = []
            for j, c in enumerate(letters):
                if j < pos:
                    expected_shown.append(c)
                elif j == pos and error:
                    expected_shown.append("×")
                else:
                    expected_shown.append("")
            assert shown == expected_shown, (key, shown, expected_shown, st)
            gaps = sum(
                1 for e in rows[0]
                if (e.get("class") or "").startswith("gap")
            )
            assert gaps == word.count(" "), (key, gaps, word)

            # The required visual order: picture and Chinese, spelling, letter choices.
            root = next(e for e in page["body"] if e.get("id"))
            classes = [e.get("class") for e in root]
            assert classes.index("picture") < classes.index("meaning")
            assert classes.index("meaning") < classes.index("spelling")
            assert classes.index("spelling") < classes.index("grid")

            letter_links = [
                (label, target) for label, target in links
                if len(label) == 1
            ]
            if error:
                assert "选错了，不加分" in body, (key, body)
            shown_choices = [label for label, _ in letter_links]
            assert sorted(shown_choices) == sorted(set(letters)), (key, shown_choices, word)

            for label, target in letter_links:
                if label == letters[pos]:
                    if pos + 1 == len(letters):
                        push(target, ("result", u, w, score + 1, True))
                    else:
                        push(target, ("play", u, w, score, pos + 1, False))
                else:
                    push(target, ("play", u, w, score, pos, True))

            expected_controls = {"看答案"}
            if error or pos > 0:
                expected_controls.update({"删除", "重拼"})
                push(mapping["重拼"], ("play", u, w, score, 0, False))
                previous_pos = pos if error else pos - 1
                push(mapping["删除"], ("play", u, w, score, previous_pos, False))
            push(mapping["看答案"], ("result", u, w, score, False))
            controls = {label for label in labels if len(label) != 1}
            assert controls == expected_controls, (key, labels)
            continue

        assert kind == "result", st
        _, _, _, score, correct = st
        assert f"得分：{score}" in body, (key, body, st)
        assert text(by_class(page, "answer")[0]) == word, (key, body)
        if correct:
            assert "答对了！加1分" in body, (key, body)
        else:
            assert "本题不加分" in body and "答对了" not in body, (key, body)
        assert len(links) == 1, (key, links)
        if w + 1 < n:
            assert labels == ["下一题"]
            push(links[0][1], ("play", u, w + 1, score, 0, False))
        else:
            assert labels == ["查看本单元得分"]
            push(links[0][1], ("end", u, score))

    assert set(visited) == set(pages), (
        "存在无法到达的页面", set(pages) - set(visited)
    )
    assert len(reached_words) == sum(len(u["words"]) for u in units.values())
    for u, unit in units.items():
        assert finals[u] == set(range(len(unit["words"]) + 1)), (u, finals[u])
    assert len(set(images.values())) == len(images), "不同题目使用了相同图片"

    edges = {key: {target for _, target in page["links"]} for key, page in pages.items()}
    for key, targets in edges.items():
        for target in targets:
            assert key != target, f"页面链接到自身：{key}"
            assert key not in edges[target], f"双向链接可能触发脚注弹窗：{key}, {target}"

    print(
        f"验证通过：{len(units)} 个单元，{len(reached_words)} 道题，"
        f"{len(pages)} 个页面，{sum(len(p['links']) for p in pages.values())} 个链接。"
    )
    print("正确拼写加 1 分；错误字母不加分；删除、重拼、查看答案和重新开始均正确。")
    return visited


def browser_check(pages, data, visited, screenshots):
    from urllib.parse import unquote, urlparse
    from playwright.sync_api import sync_playwright

    file_to_key = {p["file"].resolve(): k for k, p in pages.items()}

    with sync_playwright() as pw:
        executable = shutil.which("google-chrome") or shutil.which("chromium")
        browser = pw.chromium.launch(
            executable_path=executable, args=["--no-sandbox"]
        ) if executable else pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 600, "height": 800},
            has_touch=True,
            is_mobile=False,
        )
        page = context.new_page()

        def current():
            return file_to_key[Path(unquote(urlparse(page.url).path)).resolve()]

        def open_page(key):
            page.goto(pages[key]["file"].as_uri())
            page.evaluate("document.fonts.ready")
            page.evaluate("document.documentElement.style.fontSize = '26px'")

        def tap(label):
            before = current()
            mapping = dict(pages[before]["links"])
            assert label in mapping, (before, label, mapping)
            index = [l for l, _ in pages[before]["links"]].index(label)
            expected = mapping[label]
            page.locator("a").nth(index).tap()
            page.wait_for_url(lambda _: current() == expected)
            page.wait_for_load_state()
            page.evaluate("document.documentElement.style.fontSize = '26px'")
            assert current() == expected

        # Check each word at the beginning, midway, after an error, and near the end.
        samples = set()
        seen = set()
        for key, st in visited.items():
            if st[0] == "play":
                _, u, w, score, pos, error = st
                length = len(data["units"][u - 1]["words"][w]["word"].replace(" ", ""))
                if pos not in (0, length // 2, length - 1):
                    continue
                marker = (st[0], u, w, pos, error)
            elif st[0] == "result":
                marker = (st[0], st[1], st[2], st[4])
            else:
                marker = st
            if marker not in seen:
                seen.add(marker)
                samples.add(key)

        max_height = 0
        min_width = 10000
        min_height = 10000
        for key in sorted(samples):
            open_page(key)
            metrics = page.evaluate("""() => {
              const links = [...document.querySelectorAll('a')].map(a => {
                const r = a.getBoundingClientRect();
                return {label:a.textContent, width:r.width, height:r.height,
                        left:r.left, right:r.right, top:r.top, bottom:r.bottom};
              });
              const images = [...document.images].every(i => i.complete && i.naturalWidth > 0);
              const children = [...document.querySelector('body > div').children];
              const blanks = [...document.querySelectorAll('.blank')];
              const rects = blanks.map(e => e.getBoundingClientRect());
              const overflow = rects.some(r => r.left < 0 || r.right > 600 || r.width < 20);
              const oneLine = rects.every(r => Math.abs(r.bottom - rects[0].bottom) < 1);
              const underlined = blanks.every(e =>
                parseFloat(getComputedStyle(e).borderBottomWidth) >= 2);
              const font = blanks.length ? parseFloat(getComputedStyle(blanks[0]).fontSize) : null;
              return {
                bottom: Math.max(...children.map(e => e.getBoundingClientRect().bottom)),
                width: document.documentElement.scrollWidth,
                links, images, overflow, oneLine, underlined, font
              };
            }""")
            assert metrics["images"], key
            assert metrics["width"] <= 600 and not metrics["overflow"], (key, metrics)
            assert metrics["oneLine"] and metrics["underlined"], (key, metrics)
            if metrics["font"] is not None:
                assert metrics["font"] > 1.35 * 26, (key, metrics["font"])
            assert metrics["bottom"] <= 800, (key, metrics)
            for link in metrics["links"]:
                assert link["width"] >= 100 and link["height"] >= 55, (key, link)
                if len(link["label"]) == 1:
                    assert link["height"] >= 110, (key, link)
                assert link["left"] >= 0 and link["right"] <= 600, (key, link)
                min_width = min(min_width, link["width"])
                min_height = min(min_height, link["height"])
            max_height = max(max_height, metrics["bottom"])

        # Play all units in order, mixing correct answers, corrections, and skipped words.
        open_page("start")
        tap(f'第1单元　{data["units"][0]["title_zh"]}（{len(data["units"][0]["words"])}题）')
        for unit in data["units"]:
            u = unit["unit"]
            score = 0
            for w, item in enumerate(unit["words"]):
                word = item["word"]
                letters = [c for c in word if c != " "]
                assert item["meaning"] in page.locator("body").inner_text()
                if w == 1:
                    tap("看答案")
                    assert "本题不加分" in page.locator("body").inner_text()
                    assert f"得分：{score}" in page.locator("body").inner_text()
                else:
                    wrong = next(c for c in dict.fromkeys(letters) if c != letters[0])
                    tap(wrong)
                    assert "选错了，不加分" in page.locator("body").inner_text()
                    assert f"得分：{score}" in page.locator("body").inner_text()
                    tap(wrong)
                    assert "选错了，不加分" in page.locator("body").inner_text()
                    assert f"得分：{score}" in page.locator("body").inner_text()
                    tap("删除")
                    tap(letters[0])
                    tap("删除")
                    tap(letters[0])
                    tap("重拼")
                    for c in letters:
                        tap(c)
                    score += 1
                    assert "答对了！加 1 分" in page.locator("body").inner_text()
                    assert f"得分：{score}" in page.locator("body").inner_text()
                tap("下一题" if w + 1 < len(unit["words"]) else "查看本单元得分")
            assert f'得分：{score} / {len(unit["words"])}' in page.locator("body").inner_text()
            if u < len(data["units"]):
                tap("进入下一单元")
            else:
                tap("返回单元目录")
            print(f"浏览器触摸测试通过：第{u}单元，得分 {score}/{len(unit['words'])}")

        # Start each unit directly from both menu pages, then replay the last unit.
        for unit in data["units"]:
            u = unit["unit"]
            open_page("start")
            if u > 5:
                tap("下一页：第6至10单元")
            tap(f'第{u}单元　{unit["title_zh"]}（{len(unit["words"])}题）')
            assert f"第{u}单元" in page.locator("body").inner_text()
            assert unit["words"][0]["meaning"] in page.locator("body").inner_text()

        open_page("u10-end-s0")
        tap("再玩本单元")
        assert "得分：0" in page.locator("body").inner_text()

        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            # Capture an actual sequence of taps.
            open_page("start")
            page.screenshot(path=str(screenshots / "01-units.png"))
            unit = data["units"][0]
            tap(f'第1单元　{unit["title_zh"]}（{len(unit["words"])}题）')
            page.screenshot(path=str(screenshots / "02-question.png"))
            tap("g")
            tap("e")
            page.screenshot(path=str(screenshots / "03-partial.png"))
            tap("p")
            page.screenshot(path=str(screenshots / "04-wrong.png"))
            tap("删除")
            tap("t")
            tap("u")
            tap("p")
            page.screenshot(path=str(screenshots / "05-correct.png"))
            for w, item in enumerate(unit["words"][1:], start=1):
                tap("下一题")
                for c in item["word"]:
                    if c != " ":
                        tap(c)
            tap("查看本单元得分")
            page.screenshot(path=str(screenshots / "06-score.png"))
            open_page("u4-w4-s0-p6")
            page.screenshot(path=str(screenshots / "07-long-phrase.png"))

        browser.close()
        print(
            f"浏览器布局检查通过：{len(samples)} 个代表页面，"
            f"最大内容高度 {max_height:.0f}/800 像素，"
            f"最小按钮 {min_width:.0f} × {min_height:.0f} 像素（分别取最小值）。"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    data = json.loads((ROOT / "vocabulary.json").read_text(encoding="utf-8"))
    tmp, pages = load(args.file)
    try:
        visited = verify(pages, data)
        if args.browser or args.screenshots:
            browser_check(pages, data, visited, args.screenshots)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
