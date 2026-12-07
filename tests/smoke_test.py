"""开发期冒烟测试：不启动窗口，检查模块导入与基础逻辑。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import config, content, db, engine, audio  # noqa: E402


def test_engine_en():
    s = engine.EnglishSession("hello world", strict=True)
    for ch in "hello":
        s.handle_key(ch)
    assert s.pos == 5, s.pos
    assert s.done_chars == 5
    # 错误按键不前进
    r = s.handle_key("x")
    assert r.kind == "bad" and s.pos == 5
    # 退格
    s.handle_key("\b")
    assert s.pos == 4
    assert s.errors == 1
    for ch in "o world":
        s.handle_key(ch)
    assert s.finished, "should finish"
    assert s.accuracy < 100
    print("  en strict ok:", round(s.cpm, 1), "cpm", round(s.accuracy, 1), "%")


def test_engine_en_nonstrict():
    s = engine.EnglishSession("abc", strict=False)
    s.handle_key("a")
    s.handle_key("x")   # 错误前进
    assert s.pos == 2 and s.bad_count == 1
    s.handle_key("\b")
    s.handle_key("b")
    s.handle_key("c")
    assert s.finished, "non-strict finish after fixing"
    print("  en non-strict ok")


def test_engine_cn():
    s = engine.ChineseSession(["你好世界。", "第二行。"])
    r = s.update_input("你好")
    assert s.matched == 2 and not r.line_completed
    r = s.update_input("你好世界。")
    assert r.line_completed and s.line_index == 1 and s.buf == ""
    assert s.completed_chars == 5
    s.update_input("第二")
    assert s.done_chars == 5 + 2
    s.update_input("第二行。")
    assert s.finished
    print("  cn ok: done", s.done_chars, "/", s.total_chars, "acc", round(s.accuracy, 1))


def test_engine_cn_error():
    s = engine.ChineseSession(["abcdef"])
    s.update_input("ab")
    s.update_input("abX")   # 错一个字
    assert s.matched == 2
    assert s.errors == 1
    s.update_input("abc")   # 退格重打
    assert s.matched == 3
    print("  cn error ok")


def test_db():
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        h = db.History(Path(tmp) / "t.db")
        h.add(mode="en", lesson_title="t", chars=100, correct=100, wrong=0,
              keystrokes=100, seconds=60, cpm=100, wpm=20, accuracy=100, grade="S")
        h.add(mode="en", lesson_title="t", chars=50, correct=50, wrong=2,
              keystrokes=52, seconds=60, cpm=50, wpm=10, accuracy=96, grade="B")
        s = h.summary()
        assert s["count"] == 2 and abs(s["avg_cpm"] - 75) < 0.01, s
        assert abs(s["best_cpm"] - 100) < 0.01
        assert len(h.recent(5)) == 2
        assert len(h.timeline(5)) == 2
        assert len(h.daily(7)) == 7
        assert 0 <= h.rank(100, "en") <= 100
        h.close()
        print("  db ok", s)


def test_content():
    print("  corpus:", content.corpus_stats())
    for cat in ("en", "cn", "num"):
        lessons = content.lessons_of(cat)
        assert lessons, cat
        for lesson in lessons:
            for length in ("short", "medium", "long"):
                plan = content.build_practice(lesson, length, seed=1)
                if plan["engine"] == "cn":
                    assert plan["lines"], lesson["id"]
                    text = "".join(plan["lines"])
                else:
                    assert plan["text"].strip(), lesson["id"]
                    text = plan["text"]
                assert len(text) > 20, (lesson["id"], length, len(text))
    custom = content.build_custom("这是一段自定义中文文本。\n第二行内容。")
    assert custom and custom["engine"] == "cn" and custom["lines"], custom
    assert "".join(custom["lines"]).strip() == "这是一段自定义中文文本。第二行内容。", custom
    custom2 = content.build_custom("Hello there. How are you?")
    assert custom2 and custom2["engine"] == "en", custom2
    print("  content ok:", len(content.ALL_LESSONS), "lessons")


def test_audio_assets():
    click = audio.make_click_wav()
    assert click[:4] == b"RIFF" and len(click) > 1000
    print("  audio wav ok:", len(click), "bytes")


def test_textio():
    import pathlib
    import tempfile
    from app import textio
    folder = pathlib.Path(tempfile.mkdtemp(prefix="flw_txt_"))
    gbk = folder / "样例.txt"
    gbk.write_text("第一段内容。\n\n第二段内容。", encoding="gb18030")
    text, enc = textio.read_text_file(str(gbk))
    assert "第一段内容" in text and "第二段内容" in text, (text, enc)
    assert enc in ("gb18030", "gbk"), enc
    assert textio.title_for(gbk) == "样例"
    empty = folder / "空.txt"
    empty.write_text("   ", encoding="utf-8")
    try:
        textio.read_text_file(str(empty))
    except textio.TextFileError:
        pass
    else:
        raise AssertionError("empty file should raise TextFileError")
    print("  textio ok:", enc)


def test_resume_store():
    import tempfile
    from pathlib import Path
    from app.session import ResumeStore
    path = Path(tempfile.mkdtemp(prefix="flw_resume_")) / "resume.json"
    store = ResumeStore(path)
    plan = {"engine": "cn", "mode": "cn", "title": "测试", "lesson_id": "custom",
            "lines": ["第一行内容。", "第二行内容。"], "gaps": [], "indents": [], "total": 14}
    state = {"kind": "cn", "line_index": 0, "buf": "第一", "completed_chars": 0,
             "elapsed": 3.5, "stats": {"keystrokes": 2, "errors": 0}}
    assert store.save(plan, state)
    loaded = store.load()
    assert loaded and loaded["plan"]["lines"] == plan["lines"]
    assert loaded["state"]["buf"] == "第一"
    assert loaded["progress"]["done"] == 2, loaded["progress"]
    assert store.exists()
    store.clear()
    assert not store.exists()
    print("  resume store ok")


def test_engine_state():
    s = engine.EnglishSession("ab\ncd", strict=True)
    for ch in "ab":
        s.handle_key(ch)
    state = s.export_state()
    s2 = engine.EnglishSession("ab\ncd", strict=True)
    s2.import_state(state)
    for ch in "cd":
        s2.handle_key(ch)
    assert s2.finished, (s2.pos, s2.done_chars)
    cn = engine.ChineseSession(["第一行内容。", "第二行内容。"])
    cn.update_input("第一")
    cstate = cn.export_state()
    cn2 = engine.ChineseSession(["第一行内容。", "第二行内容。"])
    cn2.import_state(cstate)
    assert cn2.line_index == 0 and cn2.matched == 2, (cn2.line_index, cn2.matched)
    print("  engine state ok")


def test_layout():
    from app import layout
    res = layout.layout_article_limited("第一段第一句话。第一段第二句话。\n\n第二段内容。",
                                        max_len=12, limit_chars=200, indent=False)
    assert res["lines"], res
    for line in res["lines"]:
        assert line and line[0] not in layout._START_FORBIDDEN, line
    print("  layout ok:", len(res["lines"]), "lines")


def test_text_library():
    import tempfile
    from pathlib import Path as _Path
    from app.library import TextLibrary
    folder = _Path(tempfile.mkdtemp(prefix="flw_lib_"))
    lib = TextLibrary(folder)
    raw = "第一段内容。" * 40
    entry = lib.add("测试文本.txt", raw, "utf-8", "x.txt")
    assert entry and entry["chars"] == len(raw), entry
    items = lib.list()
    assert len(items) == 1 and items[0]["id"] == entry["id"]
    assert lib.load_text(entry["id"]) == raw
    lib.set_progress(entry["id"], 120)
    assert lib.get(entry["id"])["offset"] == 120
    assert lib.progress(entry["id"])["offset"] == 120
    lib.remove(entry["id"])
    assert not lib.list()
    print("  text library ok")


def test_build_page():
    raw = ("这是第一段，用来测试分页和排版。" * 60) + "\n\n" + ("第二段也有一点内容。" * 40)
    first = content.build_page(raw, "分页测试", "t1", 0)
    assert first and first["page_start"] == 0, first
    assert 0 < first["page_end"] < len(raw), (first["page_end"], len(raw))
    assert first["source_total"] == len(raw)
    assert first["lines"] and all(x for x in first["lines"])
    second = content.build_page(raw, "分页测试", "t1", first["page_end"])
    assert second["page_start"] == first["page_end"] and second["page_start"] > 0
    assert content.build_page("", "空", "t2", 0) is None
    print("  build page ok:", first["page_end"], "/", len(raw))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            print(name)
            fn()
    print("ALL SMOKE TESTS PASSED")
