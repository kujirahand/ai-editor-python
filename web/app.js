"use strict";

const $ = (id) => document.getElementById(id);
const editor = $("editor");
const controls = [$("folder"), $("open"), $("save"), $("find"), $("style"), $("rewrite")];

let documents = new Map();
let current = { path: null, name: "無題", text: "", saved: "", bom: false, newline: "\n", start: 0, end: 0 };
let entries = [];
let folderTrail = [];
let busy = false;
let dirty = false;

function remember() {
  current.text = editor.value;
  current.start = editor.selectionStart;
  current.end = editor.selectionEnd;
  current.direction = editor.selectionDirection;
  current.scroll = editor.scrollTop;
}
function updateDirty(refreshFiles = false) {
  const wasDirty = dirty;
  current.text = editor.value;
  dirty = current.text !== current.saved;
  $("dirty").hidden = !dirty;
  if (refreshFiles || dirty !== wasDirty) {
    window.pywebview?.api.set_dirty(dirty || [...documents.values()].some(d => d.text !== d.saved));
    renderFiles();
  }
}

function renderFiles() {
  const root = $("files");
  const scroll = root.scrollTop;
  const folder = folderTrail.at(-1);
  $("folder-heading").hidden = !folder;
  $("folder-name").textContent = folder?.split(/[\\/]/).filter(Boolean).at(-1) || folder || "";
  $("folder-name").title = folder || "";
  $("parent").disabled = busy || folderTrail.length < 2;
  $("files-empty").hidden = !!folder && entries.length > 0;
  $("files-empty").textContent = folder
    ? "このフォルダは空です。"
    : "フォルダを開くと、ここにファイルが表示されます。";

  const shown = documents.has("") ? [{name: "無題", path: "", is_dir: false}, ...entries] : entries;
  const rows = shown.map((entry) => {
    const button = document.createElement("button");
    button.className = "file-row";
    button.disabled = busy;
    button.title = entry.name;

    const icon = document.createElement("span");
    icon.className = entry.is_dir ? "folder-icon" : "file-icon";
    icon.setAttribute("aria-hidden", "true");
    const label = document.createElement("span");
    label.className = "file-label";
    label.textContent = entry.name;
    button.append(icon, label);

    const doc = documents.get(entry.path);
    if (doc && doc.text !== doc.saved) {
      const mark = document.createElement("span");
      mark.className = "file-mark";
      mark.textContent = "●";
      mark.setAttribute("aria-hidden", "true");
      button.setAttribute("aria-label", entry.name + "（未保存）");
      button.append(mark);
    }
    if (entry.path === (current.path ?? "")) button.setAttribute("aria-current", "true");
    button.onclick = () => run(() => entry.is_dir
      ? loadFolder([...folderTrail, entry.path])
      : switchFile(entry.path));
    return button;
  });
  root.replaceChildren(...rows);
  root.scrollTop = scroll;
}

async function loadFolder(trail = []) {
  const path = trail.at(-1);
  const result = path ? await pywebview.api.list_folder(path) : await pywebview.api.choose_folder();
  if (result.status === "error") showMessage(result.message);
  if (result.status !== "ok") return;
  folderTrail = path ? trail : [result.path];
  entries = result.entries;
  $("files").scrollTop = 0;
  renderFiles();
}
async function switchFile(path) {
  if (path === current.path || (path === "" && current.path === null)) return;
  let next = documents.get(path);
  if (!next) {
    const result = await pywebview.api.read_file(path);
    if (result.status !== "ok") { showMessage(result.message); return; }
    next = {...result, saved: result.text, start: 0, end: 0};
    documents.set(path, next);
  }
  remember();
  if (current.path !== null) documents.set(current.path, current);
  else if (current.text !== current.saved) documents.set("", current);
  current = next;
  editor.value = current.text;
  editor.setSelectionRange(current.start, current.end, current.direction || "none");
  editor.scrollTop = current.scroll || 0;
  $("name").textContent = current.name;
  editor.focus(); updateDirty(true); updatePosition();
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
  const result = await pywebview.api.open_file();
  if (result.status === "error") showMessage(result.message);
  if (result.status === "ok") {
    // open_file also returns the selected path and file format.
    if (!documents.has(result.path)) documents.set(result.path, {...result, saved: result.text, start: 0, end: 0});
    await switchFile(result.path);
  }
}
async function saveFile() {
  const text = editor.value;
  const result = await pywebview.api.save_document(current.path, text, current.bom, current.newline);
  if (result.status === "error") showMessage(result.message);
  if (result.status !== "ok") return;
  documents.delete("");
  current.path = result.path; current.name = result.name; current.saved = text;
  documents.set(current.path, current);
  $("name").textContent = result.name;
  updateDirty(true); showMessage("保存しました");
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
function setBusy(value) {
  busy = value;
  controls.forEach((control) => { control.disabled = value; });
  $("parent").disabled = value || folderTrail.length < 2;
  $("files").querySelectorAll("button").forEach((button) => { button.disabled = value; });
}

async function run(action) {
  if (busy) return;
  showMessage("");
  setBusy(true);
  try {
    await action();
  } catch (error) {
    showMessage(`エラー: ${error.message}`);
  } finally {
    setBusy(false);
  }
}

$("folder").addEventListener("click", () => run(() => loadFolder()));
$("parent").addEventListener("click", () => run(() => loadFolder(folderTrail.slice(0, -1))));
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
