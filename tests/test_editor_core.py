import codecs
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from editor_core import (
    REWRITE_STYLES,
    Document,
    RewriteError,
    detect_newline,
    find_next,
    from_js_index,
    read_document,
    rewrite,
    to_js_index,
    write_document,
)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"", Document("")),
        ("日本語😀\nメモ\n".encode(), Document("日本語😀\nメモ\n")),
        (codecs.BOM_UTF8 + "メモ".encode(), Document("メモ", bom=True)),
        (b"a\r\nb\r\n", Document("a\nb\n", newline="\r\n")),
        (b"a\rb\r", Document("a\nb\n", newline="\r")),
        (codecs.BOM_UTF8 + b"a\r\nb", Document("a\nb", bom=True, newline="\r\n")),
    ],
)
def test_read_and_write_keep_file_format(tmp_path, data, expected):
    path = tmp_path / "memo.txt"
    path.write_bytes(data)

    document = read_document(path)
    assert document == expected

    write_document(path, document)
    assert path.read_bytes() == data


def test_read_rejects_non_utf8(tmp_path):
    path = tmp_path / "sjis.txt"
    path.write_bytes("日本語".encode("shift_jis"))
    with pytest.raises(UnicodeDecodeError):
        read_document(path)


def test_read_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_document(tmp_path / "missing.txt")


def test_failed_encoding_keeps_existing_file(tmp_path):
    path = tmp_path / "memo.txt"
    path.write_bytes(b"original")
    with pytest.raises(UnicodeEncodeError):
        write_document(path, Document("\ud800"))
    assert path.read_bytes() == b"original"


def test_mixed_newlines_use_most_common():
    assert detect_newline("a\r\nb\r\nc\n") == "\r\n"
    assert detect_newline("a\nb\nc\r\n") == "\n"


@pytest.mark.parametrize(
    ("text", "query", "start", "expected"),
    [
        ("abc abc", "abc", 0, (0, 3)),
        ("abc abc", "abc", 3, (4, 7)),
        ("abc abc", "abc", 7, (0, 3)),  # 先頭に戻る
        ("xx abc", "abc", 6, (3, 6)),  # 一致が1件だけ
        ("abc", "xyz", 0, None),
        ("abc", "", 0, None),
        ("", "abc", 0, None),
        ("Hello HELLO", "hello", 5, (6, 11)),
        ("hello", "HELLO", 0, (0, 5)),
        ("今日のメモ", "メモ", 0, (3, 5)),
        ("axb a.b", "a.b", 0, (4, 7)),  # 正規表現として扱わない
        ("a\nb", "a\nb", 0, (0, 3)),
        ("😀abc😀abc", "abc", 0, (2, 5)),  # 絵文字は2と数える
        ("😀abc😀abc", "abc", 5, (7, 10)),
        ("x😀", "😀", 0, (1, 3)),
        ("İİ abc", "ABC", 0, (3, 6)),  # 小文字化で長さが変わる文字
    ],
)
def test_find_next(text, query, start, expected):
    assert find_next(text, query, start) == expected


def test_js_index_round_trip():
    text = "a😀b"
    assert [to_js_index(text, i) for i in range(4)] == [0, 1, 3, 4]
    assert [from_js_index(text, i) for i in (0, 1, 3, 4)] == [0, 1, 2, 3]


class DummyModel:
    """実際のAPIを呼ばずに、決めた応答を返す。"""

    def __init__(self, text="新しい文", stop_reason="stop"):
        self.result = SimpleNamespace(text=text, stop_reason=stop_reason)
        self.calls = []

    def chat(self, messages, *, system):
        self.calls.append((messages, system))
        return self.result


@pytest.mark.parametrize(
    ("text", "start", "end", "sent", "expected"),
    [
        ("前の文。古い文。後の文。", 4, 8, "古い文。", (4, 8, "新しい文")),
        ("全文です", 2, 2, "全文です", (0, 4, "新しい文")),  # 選択なし
        ("😀古い😀", 2, 4, "古い", (2, 4, "新しい文")),
        ("a\n 古い \nb", 1, 6, "古い", (3, 5, "新しい文")),  # 前後の空白は残す
    ],
)
def test_rewrite_target(text, start, end, sent, expected):
    model = DummyModel()
    assert rewrite(model, text, start, end, "clear") == expected
    assert model.calls[0][0] == [{"role": "user", "content": sent}]


@pytest.mark.parametrize("style", REWRITE_STYLES)
def test_rewrite_sends_style(style):
    model = DummyModel()
    rewrite(model, "文章", 0, 2, style)
    assert REWRITE_STYLES[style] in model.calls[0][1]


def test_rewrite_normalizes_response():
    assert rewrite(DummyModel("\n一\r\n二\n"), "文章", 0, 2, "clear")[2] == "一\n二"


@pytest.mark.parametrize("text", ["", " \n "])
def test_rewrite_without_text_does_not_call_model(text):
    model = DummyModel()
    with pytest.raises(RewriteError):
        rewrite(model, text, 0, 0, "clear")
    assert model.calls == []


@pytest.mark.parametrize(
    "model", [DummyModel(""), DummyModel(None), DummyModel("途中", stop_reason="length")]
)
def test_rewrite_rejects_unusable_response(model):
    with pytest.raises(RewriteError):
        rewrite(model, "文章", 0, 2, "clear")


def test_html_options_match_styles():
    html = (Path(__file__).parent.parent / "web" / "index.html").read_text("utf-8")
    assert re.findall(r'<option value="(\w+)"', html) == list(REWRITE_STYLES)


def test_list_folder_sorts_directories_and_files(tmp_path):
    from editor_core import list_folder
    (tmp_path / "z.txt").write_text("z")
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "folder").mkdir()
    entries = list_folder(tmp_path)
    assert [(e["name"], e["is_dir"]) for e in entries] == [
        ("folder", True), ("a.txt", False), ("z.txt", False)
    ]
    assert entries[1]["path"] == str(tmp_path / "a.txt")


def test_list_folder_missing(tmp_path):
    from editor_core import list_folder
    with pytest.raises(FileNotFoundError):
        list_folder(tmp_path / "missing")
