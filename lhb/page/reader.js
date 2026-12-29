"use strict";
// The page for a reader. Every text goes into the page with textContent, so no text can become a part of the page.
(() => {
  const data = JSON.parse(document.getElementById("data").textContent);
  const { ui, items } = data;
  const main = document.getElementById("main");
  const VERDICTS = ["natural", "understandable", "wrong"];
  const KEY = ["lhb-reader", data.language, data.unit, data.from || ""].join(":");
  const say = (name, values = {}) => ui[name].replace(/\{(\w+)\}/g, (all, k) => (k in values ? values[k] : all));

  // What the reader has done. A private window can refuse the storage, and the page then works without it.
  let state = { at: -1, reader: "", date: "", remark: "", answers: {} };
  let stored = true;
  try {
    state = { ...state, ...JSON.parse(localStorage.getItem(KEY) || "{}") };
  } catch { /* start from zero */ }
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  for (const x of items) if (state.answers[x.key] && !same(state.answers[x.key].texts, x.texts)) delete state.answers[x.key];
  const known = new Set(items.map((x) => x.key));
  for (const k of Object.keys(state.answers)) if (!known.has(k)) delete state.answers[k];
  if (!(state.at >= -1 && state.at <= items.length)) state.at = -1;
  const save = () => {
    try { localStorage.setItem(KEY, JSON.stringify(state)); stored = true; } catch { stored = false; }
  };
  const done = () => items.filter((x) => state.answers[x.key]?.verdict).length;

  const el = (tag, props = {}, ...children) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "on") for (const [name, f] of Object.entries(v)) node.addEventListener(name, f);
      else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
    }
    node.append(...children.filter((c) => c !== null && c !== undefined));
    return node;
  };
  const button = (text, click, props = {}) => el("button", { type: "button", on: { click }, ...props }, el("span", {}, text));
  const inLang = (lang) => ({ lang, dir: data.dir[lang] || "auto" });
  const field = (label, value, change, area, props = {}) => {
    const input = el(area ? "textarea" : "input", { ...(area ? { rows: 2 } : { type: "text" }), ...props });
    input.value = value;
    input.addEventListener("input", () => { change(input.value); save(); });
    return el("label", {}, label, input);
  };
  const show = (...nodes) => {
    main.replaceChildren(...nodes.filter((x) => x));
    scrollTo(0, 0);
    main.querySelector("[tabindex]")?.focus();
  };
  const go = (at) => { state.at = Math.max(-1, Math.min(items.length, at)); save(); draw(); };
  const title = () => el("h1", { tabindex: -1 }, say(data.from ? "title_texts" : "title", { language: data.name, unit: data.unit }));

  function start() {
    const first = items.findIndex((x) => !state.answers[x.key]?.verdict);
    show(title(),
      el("p", {}, say(data.from ? "intro_texts" : "intro", { n: items.length })),
      el("ul", {}, ...["help_buttons", "help_correction", "help_pause", "help_private"].map((k) => el("li", {}, say(k)))),
      done() ? el("p", {}, say("progress", { done: done(), all: items.length })) : null,
      button(say(done() ? "continue" : "start"), () => go(first < 0 ? items.length : first), { class: "main" }));
  }

  const quote = (x, lang) => el("p", { class: "context" }, x.who ? `${x.who}: ` : "", el("span", inLang(lang), x.text));

  function line() {
    const x = items[state.at];
    const answer = state.answers[x.key] || {};
    const mine = data.reads;
    const other = data.language;
    const card = el("div", { class: "card" });
    card.append(el("h2", { tabindex: -1 }, say(`kind_${x.kind}`)));
    if (x.place) card.append(quote(x.place, x.place.lang));
    if (x.note) card.append(el("p", { class: "context" }, x.note));
    if (x.task) card.append(el("p", inLang(x.task.lang), x.task.text));
    if (x.before) card.append(quote(x.before, other));
    if (x.target) card.append(quote({ who: x.who, text: x.target }, other));
    else if (x.who) card.append(el("p", { class: "context" }, `${x.who}:`));
    if (x.texts.length === 1) card.append(el("p", { class: "text", ...inLang(mine) }, x.texts[0]));
    else card.append(el("ul", { class: "list", ...inLang(mine) }, ...x.texts.map((t) => el("li", {}, t))));
    if (x.reading) card.append(el("p", { class: "context reading" }, x.reading));
    if (x.total) card.append(el("p", { class: "context" }, say("some_of", { shown: x.texts.length, all: x.total })));
    for (const f of x.facts || []) {
      card.append(el("p", { class: "context" }, `${f.name ? say(`fact_${f.name}`) : f.place}: `, el("span", inLang(other), f.text)));
    }
    if (x.example) card.append(el("p", { class: "context" }, `${say("example")}: `, el("span", inLang(other), x.example)));

    const change = (part) => {
      state.answers[x.key] = { ...state.answers[x.key], texts: x.texts, ...part };
      save();
    };
    // The course says that some answers are mistakes. For them the reader agrees with "wrong".
    const agree = x.kind === "answers-mistake" ? "wrong" : "natural";
    const more = el("div", {},
      field(say(x.texts.length > 1 ? "correction_list" : "correction"), answer.correction || "", (v) => change({ correction: v }), true,
        { ...inLang(mine), maxlength: 5000 }),
      field(say("remark"), answer.remark || "", (v) => change({ remark: v }), true, { maxlength: 5000 }));
    more.hidden = !(answer.correction || answer.remark || (answer.verdict && answer.verdict !== agree));
    const open = button(say("add_remark"), () => { more.hidden = false; open.hidden = true; more.querySelector("textarea").focus(); });
    open.hidden = !more.hidden;
    const verdicts = VERDICTS.map((v, i) => button(`${i + 1}. ${say(v)}`, () => {
      change({ verdict: v });
      if (v === agree && more.hidden) return go(state.at + 1);
      for (const b of verdicts) b.setAttribute("aria-pressed", String(b === verdicts[i]));
      more.hidden = false;
      open.hidden = true;
      if (v !== agree) more.querySelector("textarea").focus();
    }, { class: `verdict ${v}`, "aria-pressed": String(answer.verdict === v) }));

    const ask = { "answers-mistake": "ask_mistake", word: "ask_word" }[x.kind] || (data.from ? "ask_texts" : "ask");
    show(
      el("p", { class: "context" }, say("line", { n: state.at + 1, all: items.length })),
      el("progress", { max: items.length, value: done(), "aria-label": say("progress", { done: done(), all: items.length }) }),
      card, el("p", {}, say(ask)),
      ...verdicts, open, more,
      el("div", { class: "row" }, button(say("back"), () => go(state.at - 1)), button(say("next"), () => go(state.at + 1))));
  }

  // The date of the reader, or today when the field is empty.
  function day() {
    if (/^\d{4}-\d\d-\d\d$/.test(state.date)) return state.date;
    const d = new Date();
    return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
  }

  function answers() {
    const clean = (s) => (s || "").trim();
    return {
      format: "language3-reader-1", language: data.language, unit: data.unit, from: data.from,
      reader: clean(state.reader), date: day(), remark: clean(state.remark),
      answers: items.filter((x) => state.answers[x.key]?.verdict).map((x) => {
        const a = state.answers[x.key];
        const out = { key: x.key, texts: x.texts, verdict: a.verdict };
        for (const k of ["correction", "remark"]) if (clean(a[k])) out[k] = clean(a[k]);
        return out;
      }),
    };
  }

  function end() {
    state.date = day();
    const open = items.length - done();
    const status = el("p", { role: "status" });
    const text = () => `${JSON.stringify(answers(), null, 1)}\n`;
    const name = () => `${[data.language, data.unit, ...(data.from ? ["from", data.from] : []), day()].join("-")}.json`;
    const box = el("textarea", { rows: 6, readonly: true, "aria-label": say("copy_box"), dir: "ltr" });
    box.hidden = true;
    const download = () => {
      const url = URL.createObjectURL(new Blob([text()], { type: "application/json" }));
      const link = el("a", { href: url, download: name() });
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      status.textContent = say("saved", { file: name() });
    };
    const copy = async () => {
      box.value = text();
      try {
        await navigator.clipboard.writeText(box.value);
        status.textContent = say("copied");
      } catch {
        box.hidden = false;
        box.focus();
        box.select();
        status.textContent = say("copy_by_hand");
      }
    };
    const date = field(say("date"), state.date, (v) => { state.date = v; }, false, { type: "date", required: true });
    show(el("h1", { tabindex: -1 }, say("end_title")),
      el("p", {}, say("progress", { done: done(), all: items.length })),
      open ? button(say("open_lines", { n: open }), () => go(items.findIndex((x) => !state.answers[x.key]?.verdict))) : null,
      field(say("name"), state.reader, (v) => { state.reader = v; }, false, { autocomplete: "name", maxlength: 200 }),
      date,
      field(say("general"), state.remark, (v) => { state.remark = v; }, true, { maxlength: 5000 }),
      button(say("save"), download, { class: "main" }), button(say("copy"), copy), status, box,
      el("p", {}, say("send")), stored ? null : el("p", {}, say("no_storage")),
      button(say("back"), () => go(items.length - 1)));
  }

  const draw = () => (state.at < 0 ? start() : state.at < items.length ? line() : end());

  document.title = say(data.from ? "title_texts" : "title", { language: data.name, unit: data.unit });
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || /^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
    if (state.at < 0 || state.at >= items.length) return;
    const found = main.querySelectorAll(".verdict")["123".indexOf(e.key)];
    if (e.key.length === 1 && found) {
      e.preventDefault(); // The click can move the focus to a text box, and the box must not get the key.
      found.click();
    } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      go(state.at + ((e.key === "ArrowRight") === (document.documentElement.dir !== "rtl") ? 1 : -1));
    }
  });
  draw();
})();
