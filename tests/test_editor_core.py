import codecs

import pytest

from editor_core import Document, detect_newline, find_next, read_document, write_document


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
