"use strict";

const $ = id => document.getElementById(id);
const question = $("question");
const narrow = matchMedia("(max-width: 860px)");
let mode = "ask", busy = false, records = [], current = null, viewId = 0;
let statusInfo = {}, group = 0;
let profile = "default", linked = null;
try {
  profile = sessionStorage.getItem("tutor.profile") || localStorage.getItem("tutor.profile") || profile;
} catch { /* 禁用浏览器存储时，仍可在当前页面选择档案。 */ }
const starters = [
  ["什么是智能体？", "行动和观察有什么区别？", "用校园生活解释 PEAS 模型"],
  ["智能体如何选择工具？", "工作流和智能体有何区别？", "举一个反射式智能体的例子"],
  ["什么是智能体循环？", "目标和效用有什么区别？", "旅行助手是怎样做规划的？"],
];

// 用户问题、模型和 PDF 内容一律作为普通文字展示。
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "/static/icons.svg#" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}
function button(text, name, onClick) {
  const b = el("button", text, "minor");
  b.type = "button";
  if (name) b.prepend(icon(name));
  b.onclick = onClick;
  return b;
}

async function api(path, body) {
  const options = body ? {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)} : {};
  options.headers = {...options.headers, "X-Study-Profile":profile};
  let response;
  try {
    response = await fetch("/api/" + path, options);
  } catch {
    throw new Error("本机服务未连接。请重新打开“启动学习助手.cmd”，再刷新页面。");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const error = new Error(data?.error || "暂时无法完成操作，请稍后再试。");
    error.code = data?.code;
    throw error;
  }
  return data;
}

function sidebar(open) {
  document.body.classList.toggle("open", narrow.matches && open);
  document.body.classList.toggle("closed", !narrow.matches && !open);
  $("toggle").setAttribute("aria-expanded", String(open));
  $("shade").hidden = !narrow.matches || !open;
}
function closeMobile() { if (narrow.matches) sidebar(false); }
$("toggle").onclick = () => sidebar($("toggle").getAttribute("aria-expanded") !== "true");
$("shade").onclick = $("close-side").onclick = closeMobile;
narrow.onchange = () => sidebar(!narrow.matches);
sidebar(!narrow.matches);
$("help").onclick = () => $("guide").showModal();
$("close-help").onclick = () => $("guide").close();
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && !$("guide").open) closeMobile();
});

function updateMode(next) {
  if (next === "search") setLink(null);
  mode = next;
  const lookup = mode === "search";
  $("explain").setAttribute("aria-pressed", String(!lookup));
  $("lookup").setAttribute("aria-pressed", String(lookup));
  question.placeholder = lookup ? "输入关键词或问题，查找教材原文……" : "输入你想问的问题……";
  $("send").title = lookup ? "在本机查教材" : "发送问题";
  const message = statusInfo.pdf_error || (!lookup && statusInfo.model_error);
  $("notice").textContent = message || "";
  $("notice").hidden = !message;
}
function setLink(item) {
  linked = item;
  $("context").hidden = !item;
  $("context-text").textContent = !item ? "" : item.practice_attempt
    ? "练习讲解 · 第 " + item.practice_attempt + " 次作答" : "追问 · " + item.question;
}
$("detach").onclick = () => {setLink(null); question.focus();};
function follow(item) {
  updateMode("ask");
  setLink({id:item.id, question:item.question});
  question.focus();
}
async function refreshStatus() {
  try {
    statusInfo = await api("status");
    const pdfIssue = statusInfo.pdf_error;
    $("status").textContent = pdfIssue ? "教材需检查" : statusInfo.model_error ? "讲解需配置" : "教材已就绪";
    $("status").classList.toggle("warn", !!(pdfIssue || statusInfo.model_error));
    $("book-info").textContent = pdfIssue ? "原件暂不可用" : "课堂版 PDF · 19 页";
    updateMode(mode);
  } catch (error) {
    $("status").textContent = "服务未连接";
    $("status").classList.add("warn");
    feedback(error.message);
  }
}
function feedback(text) {
  $("feedback").hidden = !text;
  $("feedback").textContent = text;
}
$("book").onclick = event => {
  if (statusInfo.pdf_error) {
    event.preventDefault();
    closeMobile();
    feedback(statusInfo.pdf_error);
    refreshStatus();
  }
};
$("explain").onclick = () => {updateMode("ask"); question.focus();};
$("lookup").onclick = () => {updateMode("search"); question.focus();};
question.oninput = () => feedback("");
question.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    if (!busy) $("form").requestSubmit();
  }
};

function fill(value) {
  if (busy) return;
  question.value = value;
  feedback("");
  question.focus();
  question.setSelectionRange(value.length, value.length);
}
function showStarters() {
  $("cards").replaceChildren();
  starters[group].forEach((q,i) => {
    const card = el("button");
    const symbol = el("span", undefined, "symbol");
    symbol.append(icon(["idea","compare","school"][i]));
    card.append(symbol, el("span", q));
    card.onclick = () => fill(q);
    $("cards").append(card);
  });
}
$("shuffle").onclick = () => {group = (group + 1) % starters.length; showStarters();};

function timeLabel(value) {
  return new Date(value).toLocaleString("zh-CN", {month:"numeric", day:"numeric",
    hour:"2-digit", minute:"2-digit", second:"2-digit", hour12:false});
}
function recordGroup(item) {
  return JSON.stringify([item.kind,item.parent_id,item.practice_attempt,item.question]);
}
function renderHistory() {
  const filter = $("filter").value.trim().toLowerCase();
  const list = $("history");
  list.replaceChildren();
  const seen = new Set();
  for (const item of records) {
    const key = recordGroup(item);
    if (!item.question.toLowerCase().includes(filter) || seen.has(key)) continue;
    seen.add(key);
    const row = el("button");
    const parent = item.parent_id && records.find(r => r.id === item.parent_id);
    const label = item.kind === "search" ? "查教材" : item.parent_id ? "追问" : item.practice_attempt ? "练习" : "";
    row.append(icon(item.kind === "search" ? "search" : "message"));
    const title = el("span",item.question);
    if (label) title.prepend(el("small",label,"badge"));
    row.append(title);
    row.title = parent ? "追问「" + parent.question + "」 " + item.question : item.question;
    row.disabled = busy;
    if (current === key) row.setAttribute("aria-current", "true");
    row.onclick = () => openRecord(item);
    list.append(row);
  }
  if (!list.childElementCount) list.append(el("p", filter ? "没有匹配的问题" : "提问后，可在这里回看讲解。"));
}
async function refreshHistory() {
  const owner = profile;
  try {
    const items = await api("history");
    if (owner !== profile) return;
    records = items;
    renderHistory();
  } catch {
    if (owner === profile) $("history").replaceChildren(el("p", "暂时无法载入历史记录。"));
  }
}
$("find").onclick = () => {
  $("filter").hidden = !$("filter").hidden;
  $("filter").value = "";
  if (!$("filter").hidden) $("filter").focus();
  renderHistory();
};
$("filter").oninput = renderHistory;

function startView(q) {
  viewId++;
  closeMobile();
  feedback("");
  current = null;
  $("composer").hidden = false;
  $("practice").removeAttribute("aria-current");
  $("result").hidden = false;
  $("welcome").hidden = $("suggestions").hidden = true;
  $("scroll").classList.add("reading");
  $("result").replaceChildren(el("h1",q,"question"));
  $("scroll").scrollTop = 0;
  renderHistory();
  return viewId;
}
$("new").onclick = () => {
  if (busy) return;
  viewId++;
  closeMobile();
  current = null;
  setLink(null);
  $("composer").hidden = false;
  $("practice").removeAttribute("aria-current");
  $("scroll").classList.remove("reading");
  $("result").hidden = true;
  $("welcome").hidden = $("suggestions").hidden = false;
  $("scroll").scrollTop = 0;
  renderHistory();
  fill("");
  refreshStatus();
};

async function loadProfiles(selected) {
  const list = await api("profiles");
  profile = list.some(p=>p.id===selected) ? selected : "default";
  $("profile").replaceChildren(...list.map(p=>new Option(p.name, p.id)));
  $("profile").value = profile;
  try {
    sessionStorage.setItem("tutor.profile", profile);
    localStorage.setItem("tutor.profile", profile);
  } catch { /* 浏览器存储被禁用不影响本机文件。 */ }
}
async function changeProfile(key) {
  if (busy) return;
  setBusy(true);
  try {
    await loadProfiles(key);
    records = [];
    $("filter").value = "";
    $("filter").hidden = true;
    $("result").replaceChildren();
    updateMode("ask");
  } finally {setBusy(false);}
  $("new").click();
  await refreshHistory();
}
$("profile").onchange = async () => {
  try {await changeProfile($("profile").value);}
  catch (error) { $("profile").value = profile; feedback(error.message); }
};
$("add-profile").onclick = () => {
  $("profile-error").textContent = $("nickname").value = "";
  $("profile-dialog").showModal();
};
$("cancel-profile").onclick = () => $("profile-dialog").close();
$("profile-form").onsubmit = async event => {
  event.preventDefault();
  const submit = event.submitter;
  submit.disabled = true;
  try {
    const p = await api("profiles",{name:$("nickname").value});
    await changeProfile(p.id);
    $("profile-dialog").close();
  } catch (error) { $("profile-error").textContent = error.message; }
  finally {submit.disabled = false;}
};

function heading(label, name) {
  const h = el("h3",label);
  h.prepend(icon(name));
  return h;
}
function citation(number, texts, canOpen, rank=null) {
  const details = el("details");
  details.open = rank === 1;
  const label = rank ? "匹配片段 " + rank : "教材原文";
  details.append(el("summary","PDF 第 " + number + " 页 · " + label));
  for (const quote of texts) details.append(el("p",quote.trim()));
  if (canOpen && !statusInfo.pdf_error) {
    const link = el("a", "打开 PDF 第 " + number + " 页");
    link.href = "/chapter.pdf#page=" + number;
    link.target = "_blank";
    link.rel = "noopener";
    details.append(link);
  } else {
    details.append(el("small","原件暂不可用或版本不同，仅展示记录中的引文。","caption"));
  }
  return details;
}
function recordHeader(data) {
  setLink(null);
  startView(data.question);
  current = recordGroup(data);
  renderHistory();
  const result = $("result");
  const parent = records.find(r => r.id === data.parent_id);
  if (parent) result.prepend(button("上一问 · " + parent.question,"message",()=>openRecord(parent)));
  if (data.practice_attempt) result.prepend(button("回到情境练习","school",()=>openPractice()));
  const meta = el("div",undefined,"metadata");
  const versions = records.filter(item => recordGroup(item) === current);
  if (versions.length > 1) {
    const select = el("select");
    select.setAttribute("aria-label",data.kind === "search" ? "切换历史查询" : "切换同一问题的历史回答");
    for (const [i,v] of versions.entries()) {
      const option = el("option",(i ? "历史" : "最新") + (data.kind === "search" ? "查询" : "回答") + " · " + timeLabel(v.time));
      option.value = v.id;
      select.append(option);
    }
    select.value = data.id;
    select.onchange = () => openRecord(versions.find(v => v.id === select.value));
    meta.append(select);
  } else {
    meta.append(el("time",timeLabel(data.time)));
  }
  meta.append(button("编辑问题","edit",()=>{setLink(null);fill(data.question);}));
  if (data.same_version) meta.append(button("追问","message",()=>follow(data)));
  result.append(meta);
  const children = records.filter(r=>r.parent_id === data.id);
  if (children.length) {
    const links = el("details");
    links.append(el("summary","相关追问 · " + children.length));
    children.forEach(r=>links.append(button(r.question,"message",()=>openRecord(r))));
    result.append(links);
  }
  return meta;
}
function showAnswer(data) {
  const result = $("result");
  const meta = recordHeader(data);
  const copy = button("复制回答","copy", async () => {
    try {
      await navigator.clipboard.writeText(data.text);
      copy.textContent = "已复制";
      setTimeout(() => copy.replaceChildren(icon("copy"),"复制回答"),1800);
    } catch {feedback("浏览器无法自动复制，请选中回答后复制。");}
  });
  meta.append(copy);
  const answered = data.status === "answered";
  const title = answered ? "通俗解释" : data.status === "not_covered" ? "教材未覆盖" : "当前尚未找到充分依据";
  result.append(heading(title,"spark"),el("p",data.explanation));
  const example = data.example;
  if (example) {
    const panel = el("section",undefined,"example");
    panel.append(heading("自拟例子 · " + example.subject,"school"),el("p",example.scenario));
    for (const item of example.mappings) {
      const line = el("p");
      const behavior = /[。！？.!?]$/.test(item.behavior) ? item.behavior : item.behavior + "。";
      line.append(el("strong",item.concept + "　"),behavior,item.explanation);
      panel.append(line);
    }
    result.append(panel);
  }
  result.append(heading(answered ? "学习建议" : "下一步","idea"),el("p",data.next_step));
  if (data.references.length) {
    result.append(heading(answered ? "教材依据" : "相关段落（依据仍不足）","book"));
    for (const ref of data.references) result.append(citation(ref.page,ref.quotes,data.same_version));
  }
}
function showHits(data) {
  const actions = recordHeader(data);
  const result = $("result");
  actions.append(button("用这个问题提问","spark",()=>{setLink(null);updateMode("ask");fill(data.question);}));
  result.append(heading("教材检索","search"));
  if (!data.hits.length) {
    result.append(el("p","暂时没有找到匹配片段。可以换用教材里的关键词，或切到智能讲解补查全章。"));
    return;
  }
  result.append(el("p","以下片段按文字相似度排序。可打开原页核对上下文。","caption"));
  for (const [i,hit] of data.hits.entries()) result.append(citation(hit.page,[hit.text],data.same_version,i + 1));
}
async function openRecord(item) {
  if (busy) return;
  setLink(null);
  updateMode(item.kind);
  const id = startView(item.question);
  $("result").append(el("p","正在读取已保存的回答…","loading"));
  try {
    const answer = await api("history/" + item.id);
    if (id === viewId) answer.kind === "search" ? showHits(answer) : showAnswer(answer);
  } catch (error) {
    if (id === viewId) showError(item.question,error.message);
  }
}
function showError(q,message) {
  startView(q);
  $("result").append(el("p",message,"error"),button("重新编辑问题","edit",()=>fill(q)));
}
function setBusy(value) {
  busy = value;
  for (const id of ["send","new","explain","lookup","practice","profile","add-profile","detach"]) $(id).disabled = value;
  $("result").setAttribute("aria-busy",String(value));
  renderHistory();
}
$("form").onsubmit = async event => {
  event.preventDefault();
  if (busy) return;
  const q = question.value.trim();
  if (!q) {feedback("先输入一个想了解的问题。"); question.focus(); return;}
  setBusy(true);
  startView(q);
  question.value = "";
  const loading = el("p",mode === "ask" ? "正在查阅教材并整理讲解…" : "正在查找相关页…","loading");
  loading.setAttribute("role","status");
  $("result").append(loading);
  try {
    const body = {question:q};
    if (linked?.id) body.parent_id = linked.id;
    if (linked?.practice_attempt) body.practice_attempt = linked.practice_attempt;
    const data = await api(mode,body);
    records.unshift(data);
    data.kind === "ask" ? showAnswer(data) : showHits(data);
    $("result").focus({preventScroll:true});
  } catch (error) {
    showError(q,error.message);
    if (!question.value) question.value = q;
  } finally {
    setBusy(false);
    refreshStatus();
  }
};

showStarters();
setBusy(true);
loadProfiles(profile).then(()=>Promise.all([refreshStatus(),refreshHistory()]))
  .catch(error=>feedback(error.message)).finally(()=>setBusy(false));
window.addEventListener("focus",()=>{if (!busy) refreshHistory();});
