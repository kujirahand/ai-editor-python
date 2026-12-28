"use strict";

const $ = (id) => document.getElementById(id);
const editor = $("editor");
const controls = [$("open"), $("save"), $("find"), $("style"), $("rewrite")];

let savedText = ""; // 最後に開いた、または保存した本文
let dirty = false;

function updateDirty() {
  const next = editor.value !== savedText;
  if (next === dirty) return;
  dirty = next;
  $("dirty").hidden = !dirty;
  window.pywebview?.api.set_dirty(dirty);
}

function updatePosition() {
  const offset = editor.selectionDirection === "backward"
    ? editor.selectionStart : editor.selectionEnd;
  const lines = editor.value.slice(0, offset).split("\n");
  // 絵文字なども1列と数えるため、文字単位に分けて数える
  const column = [...lines.at(-1)].length + 1;
  $("position").textContent = `${lines.length}行 ${column}列`;
}

// WebKitは選択位置まで自動でスクロールしないため、同じ折り返しになる
// 見えない要素に本文を写して、位置を測る
function scrollToOffset(offset) {
  const style = getComputedStyle(editor);
  const mirror = document.createElement("div");
  mirror.style.cssText = "position:absolute; top:0; left:0; visibility:hidden;"
    + "box-sizing:border-box; white-space:pre-wrap; overflow-wrap:break-word;";
  mirror.style.font = style.font;
  mirror.style.padding = style.padding;
  mirror.style.width = `${editor.clientWidth}px`;
  const marker = document.createElement("span");
  marker.textContent = editor.value.slice(offset) || " ";
  mirror.append(editor.value.slice(0, offset), marker);
  // 高さのある要素で画面全体がスクロールしないよう、固定サイズの枠に入れる
  const frame = document.createElement("div");
  frame.style.cssText = "position:fixed; top:0; left:0; width:0; height:0; overflow:hidden;";
  frame.append(mirror);
  document.body.append(frame);
  const top = marker.getClientRects()[0].top - mirror.getBoundingClientRect().top;
  frame.remove();

  const margin = parseFloat(style.lineHeight) * 2;
  const visible = top >= editor.scrollTop
    && top + margin <= editor.scrollTop + editor.clientHeight;
  if (!visible) editor.scrollTop = top - editor.clientHeight / 2;
}

function showMessage(text) {
  $("message").textContent = text;
}

async function openFile() {
  if (dirty && !confirm("未保存の変更があります。破棄して別のファイルを開きますか？")) return;
  const result = await pywebview.api.open_file();
  if (result.status === "error") showMessage(result.message);
  if (result.status !== "ok") return;
  editor.value = result.text;
  savedText = editor.value;
  editor.setSelectionRange(0, 0);
  editor.scrollTop = 0;
  editor.focus();
  $("name").textContent = result.name;
  updateDirty();
  updatePosition();
}

async function saveFile() {
  const text = editor.value;
  const result = await pywebview.api.save_file(text);
  if (result.status === "error") showMessage(result.message);
  if (result.status !== "ok") return;
  savedText = text;
  $("name").textContent = result.name;
  updateDirty();
  showMessage("保存しました");
}

async function findNext() {
  const query = $("query").value;
  if (!query) return;
  const range = await pywebview.api.find_next(editor.value, query, editor.selectionEnd);
  if (!range) {
    showMessage("見つかりませんでした");
    return;
  }
  editor.focus();
  editor.setSelectionRange(range[0], range[1]);
  scrollToOffset(range[0]);
  updatePosition();
}

function replaceRange(start, end, text) {
  const value = editor.value;
  const expected = value.slice(0, start) + text + value.slice(end);
  editor.focus();
  editor.setSelectionRange(start, end);
  // valueへの代入では取り消し（Cmd+Z）ができなくなるため、入力として挿入する
  document.execCommand("insertText", false, text);
  if (editor.value !== expected) editor.value = expected;
  editor.setSelectionRange(start, start + text.length);
  scrollToOffset(start);
  updateDirty();
  updatePosition();
}

async function rewrite() {
  showMessage("AIが書き直しています…");
  editor.readOnly = true; // 処理中に本文が変わると、置き換える位置がずれる
  let result;
  try {
    result = await pywebview.api.rewrite(
      editor.value, editor.selectionStart, editor.selectionEnd, $("style").value);
  } finally {
    editor.readOnly = false;
  }
  if (result.status === "error") {
    showMessage(result.message);
    return;
  }
  replaceRange(result.start, result.end, result.text);
  showMessage("書き直しました");
}

// 処理中はボタンを無効にして、二重に実行されないようにする
async function run(action) {
  showMessage("");
  controls.forEach((control) => { control.disabled = true; });
  try {
    await action();
  } catch (error) {
    showMessage(`エラー: ${error.message}`);
  } finally {
    controls.forEach((control) => { control.disabled = false; });
  }
}

$("open").addEventListener("click", () => run(openFile));
$("save").addEventListener("click", () => run(saveFile));
$("find").addEventListener("click", () => run(findNext));
$("rewrite").addEventListener("click", () => run(rewrite));
editor.addEventListener("input", () => { updateDirty(); updatePosition(); });
document.addEventListener("selectionchange", updatePosition);
editor.addEventListener("select", updatePosition);
editor.addEventListener("keyup", updatePosition);
editor.addEventListener("click", updatePosition);

window.addEventListener("pywebviewready", () => {
  if (dirty) window.pywebview.api.set_dirty(true);
  controls.forEach((control) => { control.disabled = false; });
});
