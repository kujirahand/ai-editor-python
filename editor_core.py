"""GUIに依存しない、ファイルの読み書きと検索の処理。"""

import codecs
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Document:
    """改行をLFに統一した本文と、保存時に復元するファイル形式。"""

    text: str
    bom: bool = False
    newline: str = "\n"


def detect_newline(text: str) -> str:
    """最も多く使われている改行コードを返す。改行がなければLFとする。"""
    crlf = text.count("\r\n")
    counts = {
        "\n": text.count("\n") - crlf,
        "\r\n": crlf,
        "\r": text.count("\r") - crlf,
    }
    return max(counts, key=counts.get)


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_document(path: str | Path) -> Document:
    """UTF-8のファイルを読む。UTF-8でなければUnicodeDecodeErrorになる。"""
    data = Path(path).read_bytes()
    bom = data.startswith(codecs.BOM_UTF8)
    raw = data.decode("utf-8-sig")
    return Document(normalize_newlines(raw), bom, detect_newline(raw))


def write_document(path: str | Path, document: Document) -> None:
    """BOMと改行コードを復元してUTF-8で保存する。"""
    text = normalize_newlines(document.text).replace("\n", document.newline)
    # 変換に失敗しても元のファイルを壊さないよう、開く前にバイト列にする
    data = text.encode("utf-8-sig" if document.bom else "utf-8")
    Path(path).write_bytes(data)


def _utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _index_from_utf16(text: str, offset: int) -> int:
    data = text.encode("utf-16-le", "surrogatepass")[: max(offset, 0) * 2]
    return len(data.decode("utf-16-le", "ignore"))


def find_next(text: str, query: str, start: int) -> tuple[int, int] | None:
    """start以降で次の一致範囲を返す。末尾まで無ければ先頭から探す。

    大文字と小文字は区別しない。位置はtextareaのselectionStartなどと同じ、
    UTF-16単位で受け渡しする（絵文字などは2と数える）。
    """
    if not query:
        return None
    # lower()は文字数が変わることがあるため、元の文字列の位置が得られるreを使う
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    match = pattern.search(text, _index_from_utf16(text, start)) or pattern.search(text)
    if match is None:
        return None
    begin = _utf16_length(text[: match.start()])
    return begin, begin + _utf16_length(match.group())
