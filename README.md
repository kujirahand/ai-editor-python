# ai-editor-python

毎日のメモ書きに使う、最小限のテキストエディタです。左のファイル一覧から文書を切り替え、右側で編集できます。

![左にファイル一覧、右に本文と検索欄、下にAIリライト操作があるエディタ画面](docs/images/editor.png)

## 起動

```sh
uv run main.py
```

ファイルを開く、検索する、AIで書き直す手順は [使い方](docs/usage.md) を参照してください。

## テスト

```sh
uv run pytest
```
