"""テキストエディタの起動と、画面（web/app.js）から呼ばれるAPI。"""

from dataclasses import replace
from pathlib import Path

import webview
from llm_ai_api import LLMError, llm

import editor_core

INDEX_HTML = Path(__file__).resolve().parent / "web" / "index.html"
REWRITE_MODEL = "openai:gpt-6-luna"  # APIキーは環境変数OPENAI_API_KEYから読まれる


def _error(message: str) -> dict:
    return {"status": "error", "message": message}


class Api:
    """公開メソッドがJavaScriptから呼ばれる。_で始まる属性は公開されない。"""

    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._path: Path | None = None
        self._document = editor_core.Document("")

    def choose_folder(self) -> dict:
        path = self._choose_path(webview.FileDialog.FOLDER)
        if path is None:
            return {"status": "cancel"}
        return self.list_folder(str(path))

    def list_folder(self, path: str) -> dict:
        try:
            return {"status": "ok", "path": path, "entries": editor_core.list_folder(path)}
        except OSError as e:
            return _error(f"フォルダを開けませんでした: {e}")

    def read_file(self, path: str) -> dict:
        try:
            document = editor_core.read_document(path)
        except (OSError, UnicodeDecodeError) as e:
            return _error(f"ファイルを開けませんでした: {e}")
        return {"status": "ok", "path": path, "name": Path(path).name, "text": document.text,
                "bom": document.bom, "newline": document.newline}

    def save_document(self, path: str | None, text: str, bom: bool, newline: str) -> dict:
        target = Path(path) if path else self._choose_path(webview.FileDialog.SAVE, save_filename="memo.txt")
        if target is None:
            return {"status": "cancel"}
        try:
            editor_core.write_document(target, editor_core.Document(text, bom, newline))
        except (OSError, UnicodeEncodeError) as e:
            return _error(f"保存できませんでした: {e}")
        return {"status": "ok", "path": str(target), "name": target.name}

    def open_file(self) -> dict:
        path = self._choose_path(webview.FileDialog.OPEN)
        if path is None:
            return {"status": "cancel"}
        try:
            document = editor_core.read_document(path)
        except UnicodeDecodeError:
            return _error("UTF-8のテキストではないため、開けませんでした。")
        except OSError as e:
            return _error(f"開けませんでした: {e.strerror}")
        self._path, self._document = path, document
        return {"status": "ok", "path": str(path), "name": path.name, "text": document.text, "bom": document.bom, "newline": document.newline}

    def save_file(self, text: str) -> dict:
        path = self._path or self._choose_path(
            webview.FileDialog.SAVE, save_filename="memo.txt"
        )
        if path is None:
            return {"status": "cancel"}
        document = replace(self._document, text=text)
        try:
            editor_core.write_document(path, document)
        except UnicodeEncodeError:
            return _error("UTF-8で保存できない文字が含まれています。")
        except OSError as e:
            return _error(f"保存できませんでした: {e.strerror}")
        self._path, self._document = path, document
        return {"status": "ok", "name": path.name}

    def find_next(self, text: str, query: str, start: int) -> tuple[int, int] | None:
        return editor_core.find_next(text, query, start)

    def rewrite(self, text: str, start: int, end: int, style: str) -> dict:
        try:
            start, end, new_text = editor_core.rewrite(
                llm(REWRITE_MODEL), text, start, end, style
            )
        except (LLMError, editor_core.RewriteError) as e:
            return _error(f"書き直せませんでした: {e}")
        return {"status": "ok", "start": start, "end": end, "text": new_text}

    def set_dirty(self, dirty: bool) -> None:
        """未保存の間だけ、ウィンドウを閉じるときに確認を出す。"""
        self._window.confirm_close = dirty

    def _choose_path(self, dialog_type, **options) -> Path | None:
        result = self._window.create_file_dialog(dialog_type, **options)
        if not result:
            return None
        # 保存ダイアログの戻り値は、環境によって文字列かタプルになる
        return Path(result if isinstance(result, str) else result[0])


def create_window() -> webview.Window:
    api = Api()
    api._window = webview.create_window(
        "テキストエディタ",
        str(INDEX_HTML),
        js_api=api,
        localization={
            "global.quitConfirmation": "未保存の変更があります。保存せずに閉じますか？",
            "global.quit": "閉じる",
            "global.cancel": "キャンセル",
        },
    )
    return api._window


if __name__ == "__main__":
    create_window()
    webview.start()
