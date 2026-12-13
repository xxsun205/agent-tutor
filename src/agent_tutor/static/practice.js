"use strict";

// 一个档案一份原题。只在服务器确认保存后更新页面，其他窗口的旧版本不能覆盖新进度。
$("practice").onclick = openPractice;
async function openPractice() {
  if (busy) return;
  setLink(null);
  startView("情境练习");
  $("composer").hidden = true;
  $("practice").setAttribute("aria-current","true");
  setBusy(true);
  $("result").append(el("p","正在读取你的练习…","loading"));
  try {
    await refreshStatus();
    let {state} = await api("practice");
    if (!state) ({state} = await api("practice",{action:"start"}));
    showPractice(state);
  } catch (error) {
    $("result").replaceChildren(el("h1","情境练习","question"),el("p",error.message,"error"),
      button("重新打开","shuffle",openPractice),button("回到问答","message",()=>$("new").click()));
  } finally {setBusy(false);}
}

function showPractice(state, draft, changed=false) {
  const result = $("result");
  const attempts = state.attempts;
  const latest = attempts.at(-1);
  const chosen = draft || latest?.choices.slice() || Array(state.items.length).fill(null);
  const top = el("div",undefined,"practice-top");
  top.append(el("span","校园情境练习  /  自拟例子","caption"),
    button("回到问答","message",()=>$("new").click()));
  result.replaceChildren(top,el("h1",state.subject,"question"),el("p",state.question));
  const progress = el("div",undefined,"progress");
  progress.append(el("strong",state.status),el("span","作答 " + attempts.length + " 次"),
    el("span","提示 " + state.hints.length + " / 2"));
  result.append(progress);
  const issue = el("p",statusInfo.pdf_error || "","error");
  issue.setAttribute("role","alert");
  result.append(issue);
  const answers = el("form",undefined,"exercise");
  const allButtons = [];
  state.items.forEach((text,i)=>{
    const group = el("fieldset");
    group.append(el("legend",(i+1) + ". " + text));
    state.choices.forEach(choice=>{
      const label = el("label",choice);
      const option = el("input");
      option.type = "radio";
      option.name = "item" + i;
      option.value = choice;
      option.checked = chosen[i] === choice;
      option.onchange = () => {chosen[i]=choice; issue.textContent="";};
      label.prepend(option);
      group.append(label);
      allButtons.push(option);
    });
    answers.append(group);
  });
  const tools = el("div",undefined,"actions");
  const hint = button("给我提示","idea",()=>submit("hint"));
  const check = el("button",latest ? "再次提交" : "提交答案","primary");
  check.type = "submit";
  if (state.hints.length < 2 && state.status !== "已完成") tools.append(hint);
  tools.append(check);
  allButtons.push(hint,check);
  answers.append(tools);
  answers.onsubmit = event=>{event.preventDefault();submit("answer");};
  result.append(answers);
  const review = el("section",undefined,"review");
  review.tabIndex = -1;
  review.setAttribute("aria-live","polite");
  if (state.hints.length) {
    const hints = el("div",undefined,"clues");
    state.hints.forEach((h,i)=>hints.append(el("p","提示 " + (i+1) + "　" + h.text)));
    review.append(hints);
  }
  if (latest) {
    const panel = el("section",undefined,"example");
    panel.append(heading("第 " + attempts.length + " 次作答 · 逐项反馈","list"));
    latest.feedback.forEach((item,i)=>{
      const row = el("p");
      const verdict = item.correct ? "正确" : "需订正";
      const note = item.correct ? "这是“" + item.answer + "”。"
        : "你选了“" + latest.choices[i] + "”，应为“" + item.answer + "”。";
      row.append(el("strong",(i+1) + ". " + verdict + "　",item.correct ? "" : "wrong"),note + item.reason);
      panel.append(row);
    });
    review.append(panel,el("p",state.next_step),citation(state.page,state.quotes,state.same_version));
    const extra = button("请 AI 讲解这次作答","spark",()=>{
      if (busy) return;
      $("new").click();
      updateMode("ask");
      setLink({practice_attempt:attempts.length});
      fill("请帮我分析空教室查询助手的第 " + attempts.length + " 次作答，怎样区分行动和观察？");
    });
    review.append(extra,el("p","点击后先填入问题。发送才会将原题和这次作答交给 DeepSeek。","caption"));
    const past = el("details");
    past.append(el("summary","历次作答 · " + attempts.length));
    attempts.forEach((a,i)=>{
      past.append(el("p","第 " + (i+1) + " 次　" + timeLabel(a.time) + "　已看 " + a.hints_used + " 条提示\n" +
        a.feedback.map((f,k)=>(k+1) + ". " + a.choices[k] + (f.correct ? " ✓ " : " → " + f.answer + "　") + f.reason).join("\n")));
    });
    review.append(past);
  } else {
    review.append(el("p",state.next_step + " 提示和判题均在本机完成。","caption"));
  }
  result.append(review);
  if (changed) review.scrollIntoView({block:"nearest"});
  let pending;
  async function submit(action) {
    if (busy) return;
    if (action === "answer" && chosen.includes(null)) {
      issue.textContent = "请为两项都选择一个答案。";
      return;
    }
    const key = JSON.stringify([action,action==="answer" ? chosen : null]);
    if (pending?.key !== key) pending = {key,id:crypto.randomUUID()};
    setBusy(true);
    allButtons.forEach(b=>b.disabled=true);
    try {
      const body = {action, id:state.id, revision:state.revision, operation:pending.id};
      if (action === "answer") body.choices = chosen;
      const response = await api("practice",body);
      showPractice(response.state,action === "hint" ? chosen : null,true);
    } catch (error) {
      issue.textContent = error.message;
      if (error.code === "STALE_PRACTICE") issue.append(button("读取最新进度","shuffle",openPractice));
      issue.scrollIntoView({block:"nearest"});
    } finally {
      allButtons.forEach(b=>b.disabled=false);
      setBusy(false);
    }
  }
}
