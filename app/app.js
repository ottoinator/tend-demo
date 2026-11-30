"use strict";

/* ---------- Rules: pure functions, no DOM, no storage ---------- */
(function () {
  const MAX_HABITS = 6, MAX_NAME = 40, KEEP_DAYS = 400, BACKFILL_DAYS = 6;
  const ICONS = ["water", "book", "walk", "stretch", "leaf", "moon", "sun", "heart"];

  const pad = (n, w) => String(n).padStart(w || 2, "0");
  // Day keys are local calendar dates. Noon keeps calendar steps clear of daylight-saving shifts.
  const keyOf = (d) => pad(d.getFullYear(), 4) + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  function dateOf(key) {
    const [y, m, d] = key.split("-").map(Number);
    const date = new Date(2000, 0, 1, 12);
    date.setFullYear(y, m - 1, d);
    return date;
  }
  const isKey = (k) => typeof k === "string" && /^\d{4}-\d{2}-\d{2}$/.test(k) && keyOf(dateOf(k)) === k;
  function addDays(key, n) {
    const d = dateOf(key);
    d.setDate(d.getDate() + n);
    return keyOf(d);
  }
  const weekStart = (key) => addDays(key, -((dateOf(key).getDay() + 6) % 7));

  const emptyState = () => ({ version: 1, habits: [], log: {} });
  const clone = (s) => JSON.parse(JSON.stringify(s));
  const isDone = (state, id, key) => Array.isArray(state.log[key]) && state.log[key].includes(id);

  const normaliseName = (raw) => String(raw).normalize("NFC").replace(/\s+/g, " ").trim();
  function checkName(state, raw, exceptId) {
    const name = normaliseName(raw);
    if (!name) return { ok: false, error: "Please give your habit a name." };
    if ([...name].length > MAX_NAME) return { ok: false, error: "Please keep the name to " + MAX_NAME + " characters or fewer." };
    const low = name.toLowerCase();
    if (state.habits.some((h) => h.id !== exceptId && normaliseName(h.name).toLowerCase() === low)) {
      return { ok: false, error: "You are already tending a habit with that name." };
    }
    return { ok: true, name };
  }

  function addHabit(state, rawName, icon, today) {
    if (state.habits.length >= MAX_HABITS) {
      return { ok: false, error: "Your garden is full: " + MAX_HABITS + " habits is the limit." };
    }
    const checked = checkName(state, rawName);
    if (!checked.ok) return checked;
    let n = 1;
    while (state.habits.some((h) => h.id === "h" + n) || Object.values(state.log).some((ids) => ids.includes("h" + n))) n++;
    const next = clone(state);
    const habit = { id: "h" + n, name: checked.name, icon: ICONS.includes(icon) ? icon : "leaf", created: today };
    next.habits.push(habit);
    return { ok: true, state: next, habit };
  }

  function updateHabit(state, id, rawName, icon) {
    const checked = checkName(state, rawName, id);
    if (!checked.ok) return checked;
    const next = clone(state);
    const habit = next.habits.find((h) => h.id === id);
    if (!habit) return { ok: false, error: "That habit no longer exists." };
    habit.name = checked.name;
    if (ICONS.includes(icon)) habit.icon = icon;
    return { ok: true, state: next, habit };
  }

  function removeHabit(state, id) {
    const next = clone(state);
    next.habits = next.habits.filter((h) => h.id !== id);
    for (const key of Object.keys(next.log)) {
      next.log[key] = next.log[key].filter((x) => x !== id);
      if (!next.log[key].length) delete next.log[key];
    }
    return next;
  }

  const canToggle = (key, today) => isKey(key) && key <= today && key >= addDays(today, -BACKFILL_DAYS);

  function toggle(state, id, key, today) {
    if (!canToggle(key, today)) return { ok: false, error: "Only today and the previous 6 days can be changed." };
    const next = clone(state);
    const habit = next.habits.find((h) => h.id === id);
    if (!habit) return { ok: false, error: "That habit no longer exists." };
    const done = !isDone(next, id, key);
    if (done) {
      next.log[key] = (next.log[key] || []).concat(id);
    } else {
      next.log[key] = next.log[key].filter((x) => x !== id);
      if (!next.log[key].length) delete next.log[key];
    }
    return { ok: true, state: next, done };
  }

  // A habit counts from its planting date, or from an earlier backfilled day while that entry exists.
  const startOf = (state, habit) => Object.keys(state.log)
    .reduce((start, key) => (key < start && isDone(state, habit.id, key) ? key : start), habit.created);

  // Walks the history forwards: the first miss of each ISO week is a rest day, a second one breaks the streak.
  function history(state, habit, today) {
    const cutoff = addDays(today, -KEEP_DAYS);
    const start = startOf(state, habit);
    let key = start > cutoff ? start : cutoff;
    let run = 0, best = 0, restedWeek = "";
    const rest = new Set();
    for (; key <= today; key = addDays(key, 1)) {
      if (isDone(state, habit.id, key)) {
        run++;
        if (run > best) best = run;
      } else if (key !== today) {
        const week = weekStart(key);
        if (week !== restedWeek) { restedWeek = week; rest.add(key); } else run = 0;
      }
    }
    return { current: run, best, rest };
  }
  const currentStreak = (state, habit, today) => history(state, habit, today).current;
  const bestStreak = (state, habit, today) => history(state, habit, today).best;

  function rate30(state, habit, today) {
    const start = startOf(state, habit);
    let days = 0, done = 0;
    for (let i = 0; i < 30; i++) {
      const key = addDays(today, -i);
      if (key < start) break;
      days++;
      if (isDone(state, habit.id, key)) done++;
    }
    return days ? Math.round((done / days) * 100) : 0;
  }

  const countDone = (state, key) => state.habits.filter((h) => isDone(state, h.id, key)).length;
  const stageOf = (percent) => Math.min(4, Math.floor(percent / 20)) + 1;
  function garden(state, today) {
    let done = 0, days = 0;
    for (let key = weekStart(today); key <= today; key = addDays(key, 1)) {
      days++;
      done += countDone(state, key);
    }
    const total = state.habits.length * days;
    const percent = total ? Math.round((done / total) * 100) : 0;
    return { done, total, percent, stage: stageOf(percent) };
  }

  function prune(state, today) {
    const cutoff = addDays(today, -KEEP_DAYS);
    const next = clone(state);
    for (const key of Object.keys(next.log)) if (key < cutoff) delete next.log[key];
    return next;
  }

  // Strict schema check for stored and imported data. Unknown fields are dropped.
  function validate(data) {
    const bad = (error) => ({ ok: false, error });
    const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
    if (!isObject(data)) return bad("This is not a Tend data file.");
    if (data.version !== 1) return bad("This file has an unknown version.");
    if (!Array.isArray(data.habits) || !isObject(data.log)) return bad("This file is missing habits or the log.");
    if (data.habits.length > MAX_HABITS) return bad("This file has more than " + MAX_HABITS + " habits.");
    const state = emptyState();
    for (const h of data.habits) {
      if (!isObject(h) || typeof h.id !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(h.id) ||
          typeof h.name !== "string" || !isKey(h.created) || state.habits.some((x) => x.id === h.id)) {
        return bad("This file contains a habit that cannot be read.");
      }
      const checked = checkName(state, h.name);
      if (!checked.ok) return bad("This file contains an empty, too long or duplicate habit name.");
      state.habits.push({ id: h.id, name: checked.name, icon: ICONS.includes(h.icon) ? h.icon : "leaf", created: h.created });
    }
    for (const [key, ids] of Object.entries(data.log)) {
      if (!isKey(key) || !Array.isArray(ids) || !ids.every((id) => typeof id === "string")) {
        return bad("This file contains a log entry that cannot be read.");
      }
      const known = [...new Set(ids)].filter((id) => state.habits.some((h) => h.id === id));
      if (!known.length) continue;
      state.log[key] = known;
    }
    return { ok: true, state };
  }

  function exampleState(today) {
    const state = emptyState();
    // [name, icon, days of history, offsets (days ago) that were missed]
    const rows = [
      ["Drink water", "water", 75, [9, 10, 24, 38, 39, 55]],
      ["Read 10 pages", "book", 60, [17, 31, 32, 47]],
      ["Walk 20 min", "walk", 50, [0, 4, 5, 12, 19, 20, 27, 34, 41]],
      ["Stretch", "stretch", 40, [2, 8, 9, 22, 29, 30]]
    ];
    rows.forEach(([name, icon, span, missed], index) => {
      const id = "h" + (index + 1);
      state.habits.push({ id, name, icon, created: addDays(today, -span) });
      for (let i = span; i >= 0; i--) {
        if (missed.includes(i)) continue;
        const key = addDays(today, -i);
        (state.log[key] = state.log[key] || []).push(id);
      }
    });
    return state;
  }

  window.TendLogic = {
    MAX_HABITS, MAX_NAME, KEEP_DAYS, BACKFILL_DAYS, ICONS,
    clock: () => new Date(),
    today() { return keyOf(this.clock()); },
    keyOf, dateOf, isKey, addDays, weekStart, startOf, emptyState, isDone, normaliseName, checkName,
    addHabit, updateHabit, removeHabit, canToggle, toggle, history, currentStreak, bestStreak,
    rate30, countDone, stageOf, garden, prune, validate, exampleState
  };
})();

/* ---------- Interface ---------- */
(function () {
  const L = window.TendLogic;
  const STORE = "tend.v1", IMPORT_LIMIT = 200 * 1024;
  const SVG = "http://www.w3.org/2000/svg";
  const PATHS = {
    water: "M12 3c3.5 4 6 7.2 6 10.5a6 6 0 0 1-12 0C6 10.200 8.500 7 12 3Z M9 14a3 3 0 0 0 3 3",
    book: "M3 6c3-1.500 6-1.500 9 .5 3-2 6-2 9-.5v13c-3-1.500-6-1.500-9 .5-3-2-6-2-9-.5Z M12 6.500v13",
    walk: "M13 5.500a1.500 1.500 0 1 0 0-3 1.500 1.500 0 0 0 0 3Z M12 8l-3 2v3.500 M12 8l2 4 3 1.500 M12 8l-1 7-3 6 M11 15l3 2.500 1 4",
    stretch: "M12 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z M5 14c3 0 4-4 7-4s4 4 7 4 M12 10v6 M5 20c4-3 10-3 14 0 M5 18c4 0 10 2 14 2",
    leaf: "M5 19C5 10 10 5 20 4c0 10-5 15-14 15Z M5 20c3-5 6-8 10-10",
    moon: "M20 14.500A8.500 8.500 0 1 1 9.500 4a7 7 0 0 0 10.500 10.500Z",
    sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M19 5l-2 2 M7 17l-2 2",
    heart: "M12 20S4 15 4 9.500A4.200 4.200 0 0 1 12 7a4.200 4.200 0 0 1 8 2.500C20 15 12 20 12 20Z",
    check: "M5 12.500l4.500 4.500L19 7.500",
    circle: "M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16Z",
    flame: "M12 3c1 4 6 6 6 11a6 6 0 0 1-12 0c0-2 1-3.500 2-4.500 0 2 1 3 2 3 0-4 0-7 2-9.500Z",
    clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M12 7v5l3 2",
    plus: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M12 8v8 M8 12h8",
    edit: "M4 20h4L19 9l-4-4L4 16Z M13.500 6.500l4 4",
    today: "M12 20c-5 0-9-3.500-9-9 3 0 5 1 6.500 3C8 10 9 6 12 4c3 2 4 6 2.500 10 1.500-2 3.500-3 6.500-3 0 5.500-4 9-9 9Z",
    progress: "M6 13h12l-1.500 8h-9Z M5 13h14 M12 13V8 M12 9C8 9 6.500 7 6.500 4 10 4 12 6 12 9Z M12 9c4 0 5.500-2 5.500-5C14 4 12 6 12 9Z",
    about: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M12 11v6 M12 7.500v.5"
  };
  const VIEWS = { today: "Today", progress: "Progress", about: "About" };
  const view = document.getElementById("view");
  const tabs = document.getElementById("tabs");
  const dialog = document.getElementById("dialog");
  const fileInput = document.getElementById("import-file");

  let state = L.emptyState();
  let saving = true;
  let unreadable = false; // something is stored that we cannot read; replacing it needs a yes
  let today = L.today();
  let selected = today;
  let lastWeek = false;
  let message = null;

  /* storage */
  function load() {
    try {
      const raw = window.localStorage.getItem(STORE);
      if (raw === null) {
        window.localStorage.setItem(STORE + ".probe", "1");
        window.localStorage.removeItem(STORE + ".probe");
        return;
      }
      unreadable = true;
      const result = L.validate(JSON.parse(raw));
      if (result.ok) { state = result.state; unreadable = false; }
      else saving = false; // keep the unreadable value untouched
    } catch (error) {
      saving = false;
    }
  }
  function save() {
    state = L.prune(state, today);
    if (saving) {
      try { window.localStorage.setItem(STORE, JSON.stringify(state)); }
      catch (error) { saving = false; }
    }
  }
  // Used by reset and import, which deliberately replace whatever is stored.
  function replaceState(next) {
    state = next;
    saving = true;
    unreadable = false;
    selected = today;
    lastWeek = false;
    save();
  }

  /* DOM helpers: user text only ever goes through textContent */
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attrs || {})) {
      if (value === false || value === null || value === undefined) continue;
      if (name === "class") node.className = value;
      else if (name === "onclick") node.addEventListener("click", value);
      else node.setAttribute(name, value === true ? "" : value);
    }
    for (const child of children) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }
  function icon(name) {
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", "icon icon-" + name);
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", PATHS[name]);
    svg.append(path);
    return svg;
  }
  const button = (cls, label, onclick, attrs) => el("button", Object.assign({ type: "button", class: cls, onclick }, attrs), label);
  const fmt = (key, options) => new Intl.DateTimeFormat("en-GB", options).format(L.dateOf(key));
  const longDate = (key) => fmt(key, { weekday: "long" }) + " " + fmt(key, { day: "numeric", month: "long" });
  const announce = (text) => { document.getElementById("live").textContent = text; };
  const currentView = () => (Object.keys(VIEWS).includes(location.hash.slice(1)) ? location.hash.slice(1) : "today");

  /* dialogs */
  let returnFocus = null;
  function openDialog(...children) {
    returnFocus = document.activeElement && document.activeElement.dataset.focus;
    dialog.replaceChildren(...children);
    dialog.showModal();
  }
  function closeDialog() {
    if (dialog.open) dialog.close();
  }
  dialog.addEventListener("close", () => {
    const target = returnFocus && view.querySelector('[data-focus="' + returnFocus + '"]');
    if (target) target.focus();
  });
  function confirmDialog(title, text, action, onConfirm) {
    openDialog(
      el("h2", { id: "dialog-title" }, title),
      el("p", {}, text),
      el("div", { class: "actions" },
        button("btn ghost", "Cancel", closeDialog, { autofocus: true }),
        button("btn danger", action, () => { closeDialog(); onConfirm(); }, { "data-action": "confirm" }))
    );
  }
  function habitDialog(habit) {
    if (!habit && state.habits.length >= L.MAX_HABITS) {
      openDialog(
        el("h2", { id: "dialog-title" }, "Your garden is full"),
        el("p", {}, L.addHabit(state, "x", "leaf", today).error),
        el("div", { class: "actions" }, button("btn primary", "OK", closeDialog))
      );
      return;
    }
    let chosen = habit ? habit.icon : "leaf";
    const input = el("input", { id: "habit-name", name: "name", type: "text", autocomplete: "off", maxlength: "80", autofocus: true, "aria-describedby": "habit-error" });
    input.value = habit ? habit.name : "";
    const error = el("p", { id: "habit-error", class: "error", role: "alert" });
    const choices = L.ICONS.map((name) => {
      const b = button("choice", icon(name), () => {
        chosen = name;
        for (const other of choices) other.setAttribute("aria-pressed", String(other === b));
      }, { "aria-label": "Icon " + name, "aria-pressed": String(name === chosen) });
      return b;
    });
    const form = el("form", { novalidate: true },
      el("h2", { id: "dialog-title" }, habit ? "Edit habit" : "Plant a new habit"),
      el("label", { for: "habit-name" }, "Name"),
      input, error,
      el("div", { class: "choices", role: "group", "aria-label": "Icon" }, ...choices),
      el("div", { class: "actions" },
        button("btn ghost", "Cancel", closeDialog),
        el("button", { type: "submit", class: "btn primary" }, habit ? "Save" : "Plant")),
      habit ? button("btn link-danger", "Delete habit", () => {
        confirmDialog("Delete this habit?", "“" + habit.name + "” and its history will be removed.", "Delete", () => {
          state = L.removeHabit(state, habit.id);
          save(); render(); announce("Habit deleted");
        });
      }) : null
    );
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const result = habit ? L.updateHabit(state, habit.id, input.value, chosen) : L.addHabit(state, input.value, chosen, today);
      if (!result.ok) {
        error.textContent = result.error;
        input.setAttribute("aria-invalid", "true");
        input.focus();
        return;
      }
      state = result.state;
      save(); closeDialog(); render();
      announce(habit ? "Habit saved" : "Habit planted");
    });
    openDialog(form);
  }

  /* data actions */
  function confirmReplace(title, apply) {
    if (!state.habits.length && !unreadable) return apply();
    const text = unreadable
      ? "The data saved on this device cannot be read. Continuing overwrites it for good."
      : "It replaces your current habits and history.";
    confirmDialog(title, text, "Replace", apply);
  }
  function loadExamples() {
    const apply = () => { replaceState(L.exampleState(today)); go("today"); announce("Example habits loaded"); };
    confirmReplace("Load example habits?", apply);
  }
  function exportData() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(state, null, 2)], { type: "application/json" }));
    const link = el("a", { href: url, download: "tend-" + today + ".json" });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    say("ok", "Your data file is ready.");
  }
  function say(kind, text, place) { message = { kind, text, place: place || "data" }; render(); }
  const messageFor = (place) => (message && message.place === place
    ? el("p", { class: "message " + message.kind, role: "status" }, message.text) : null);
  async function importData(file) {
    if (file.size > IMPORT_LIMIT) return say("error", "That file is larger than 200 KB, so it was not imported.");
    let result;
    try { result = L.validate(JSON.parse(await file.text())); }
    catch (error) { result = { ok: false, error: "That file is not valid JSON." }; }
    if (!result.ok) return say("error", result.error + " Nothing was changed.");
    const apply = () => { replaceState(result.state); say("ok", "Import complete."); };
    confirmReplace("Import this file?", apply);
  }
  fileInput.addEventListener("change", () => {
    const file = fileInput.files[0];
    fileInput.value = "";
    if (file) importData(file);
  });

  /* Today */
  function gardenCard() {
    const g = L.garden(state, today);
    const plant = (part) => el("img", { class: "plant " + part, src: "../assets/plant.svg", alt: "" });
    const fill = el("div", { class: "bar-fill" });
    fill.style.width = g.percent + "%";
    return el("section", { class: "card garden", "aria-labelledby": "garden-title" },
      el("div", { class: "garden-row" },
        el("div", { class: "pot", role: "img", "aria-label": "Your plant, growth stage " + g.stage + " of 5", "data-stage": g.stage }, plant("foliage"), plant("planter")),
        el("div", { class: "garden-text" },
          el("span", { class: "chip" }, icon("leaf"), "This week"),
          el("h2", { id: "garden-title" }, "Your garden is " + g.percent + "% grown this week"),
          el("p", {}, g.done + " of " + g.total + " daily intentions tended with patience."))),
      el("div", { class: "bar-label", "aria-hidden": "true" }, el("span", {}, "Rhythm"), el("strong", {}, g.percent + "%")),
      el("div", { class: "bar", "aria-hidden": "true" }, fill));
  }
  function weekStrip() {
    const monday = L.addDays(L.weekStart(today), lastWeek ? -7 : 0);
    const days = [];
    for (let i = 0; i < 7; i++) {
      const key = L.addDays(monday, i);
      const done = L.countDone(state, key);
      const level = !done ? "none" : done === state.habits.length ? "all" : "some";
      days.push(el("button", {
        type: "button",
        class: "day" + (key === today ? " is-today" : ""),
        disabled: !L.canToggle(key, today),
        "aria-pressed": String(key === selected),
        "aria-label": longDate(key) + (key > today ? ", upcoming" : ", " + done + " of " + state.habits.length + " tended"),
        "data-day": key, "data-focus": "day-" + key,
        onclick: () => { selected = key; render(); }
      },
        el("span", { class: "dow" }, fmt(key, { weekday: "short" })),
        el("span", { class: "num" }, L.dateOf(key).getDate()),
        el("span", { class: "dot " + level })));
    }
    const reachesBack = L.addDays(today, -L.BACKFILL_DAYS) < L.weekStart(today);
    return el("section", { class: "card week", "aria-label": "Choose a day" },
      el("div", { class: "week-grid" }, ...days),
      reachesBack ? button("btn ghost week-switch", lastWeek ? "Back to this week" : "Show last week", () => {
        lastWeek = !lastWeek;
        selected = lastWeek ? L.addDays(L.weekStart(today), -1) : today;
        render();
      }, { "data-focus": "week-switch" }) : null);
  }
  function habitCard(habit) {
    const done = L.isDone(state, habit.id, selected);
    const streak = L.currentStreak(state, habit, today);
    const squares = [];
    let count = 0;
    for (let i = 6; i >= 0; i--) {
      const hit = L.isDone(state, habit.id, L.addDays(today, -i));
      if (hit) count++;
      squares.push(el("span", { class: "sq" + (hit ? " on" : "") }));
    }
    return el("article", { class: "card habit" + (done ? " done" : ""), "data-habit": habit.id },
      el("div", { class: "habit-row" },
        el("span", { class: "badge-icon" }, icon(habit.icon)),
        el("div", { class: "habit-text" },
          el("h3", {}, habit.name),
          el("span", { class: "streak" + (L.isDone(state, habit.id, today) ? " hot" : "") },
            icon(L.isDone(state, habit.id, today) ? "flame" : "clock"), streak + " day streak")),
        button("check", icon(done ? "check" : "circle"), () => {
          if (rollover()) return; // the day changed under the finger: show the new day first
          const result = L.toggle(state, habit.id, selected, today);
          if (!result.ok) { announce(result.error); return; }
          state = result.state;
          save(); render();
          announce(habit.name + (result.done ? " marked done" : " marked not done"));
        }, { "aria-pressed": String(done), "aria-label": "Mark " + habit.name + " done for " + longDate(selected), "data-focus": "check-" + habit.id })),
      el("div", { class: "rhythm" },
        el("span", {}, "Weekly rhythm"),
        el("span", { class: "squares", role: "img", "aria-label": "Done on " + count + " of the last 7 days" }, ...squares)));
  }
  function plantButton() {
    return el("button", { type: "button", class: "btn plant-new", "data-focus": "plant", onclick: () => habitDialog(null) }, icon("plus"), "Plant a new habit");
  }
  function todayView() {
    const hour = L.clock().getHours();
    const greeting = hour >= 5 && hour < 12 ? "Good morning" : hour >= 12 && hour < 18 ? "Good afternoon" : "Good evening";
    const head = el("section", { class: "greet" },
      el("p", { class: "date" }, longDate(today).replace(" ", ", ")),
      el("h1", {}, greeting));
    if (!state.habits.length) {
      return [head, el("section", { class: "card empty" },
        el("img", { src: "../assets/plant.svg", alt: "", width: "224", height: "160" }),
        el("h2", {}, "Your garden is ready"),
        el("p", {}, "Start with one small habit, or look around with some examples."),
        button("btn primary", "Plant your first habit", () => habitDialog(null), { "data-focus": "plant" }),
        button("btn soft", "Load example habits", loadExamples))];
    }
    const done = L.countDone(state, selected);
    return [head, gardenCard(), weekStrip(),
      el("div", { class: "section-head" },
        el("h2", {}, selected === today ? "Today's Intentions" : longDate(selected)),
        el("span", { class: "chip", id: "tended" }, done + " of " + state.habits.length + " tended")),
      ...state.habits.map(habitCard),
      el("aside", { class: "note" },
        el("span", { class: "note-icon" }, icon("leaf")),
        el("div", {}, el("strong", {}, "Gentle pacing"),
          el("p", {}, "Missed a day? One rest day per week is natural and keeps your streak resilient."))),
      plantButton()];
  }

  /* Progress */
  function heatmap(habit, rest) {
    const first = L.addDays(L.weekStart(today), -77);
    const grid = el("div", { class: "heat", role: "group", "aria-label": "Last 12 weeks for " + habit.name });
    for (let row = 0; row < 7; row++) {
      grid.append(el("span", { class: "heat-day", "aria-hidden": "true" }, fmt(L.addDays(first, row), { weekday: "narrow" })));
      for (let week = 0; week < 12; week++) {
        const key = L.addDays(first, week * 7 + row);
        const kind = key > today ? "future" : L.isDone(state, habit.id, key) ? "done" : rest.has(key) ? "rest" : "open";
        const word = { future: "upcoming", done: "done", rest: "rest day", open: "not done" }[kind];
        grid.append(el("span", { class: "cell " + kind, role: "img", "aria-label": longDate(key) + ": " + word, title: longDate(key) + ": " + word, "data-day": key }));
      }
    }
    return grid;
  }
  function progressView() {
    const head = el("section", { class: "greet" }, el("p", { class: "date" }, "Last 12 weeks"), el("h1", {}, "Progress"));
    if (!state.habits.length) {
      return [head, el("section", { class: "card empty" },
        el("p", {}, "Nothing to show yet. Your progress appears after you plant a habit."), plantButton())];
    }
    const stat = (cls, label, value) => el("div", { class: "stat " + cls }, el("dt", {}, label), el("dd", {}, value));
    const cards = state.habits.map((habit) => {
      const h = L.history(state, habit, today);
      return el("article", { class: "card progress-card", "data-habit": habit.id },
        el("div", { class: "habit-row" },
          el("span", { class: "badge-icon" }, icon(habit.icon)),
          el("div", { class: "habit-text" }, el("h2", {}, habit.name)),
          button("round", icon("edit"), () => habitDialog(habit), { "aria-label": "Edit " + habit.name, "data-focus": "edit-" + habit.id })),
        el("dl", { class: "stats" },
          stat("current", "Current streak", h.current),
          stat("best", "Best streak", h.best),
          stat("rate", "30-day rate", L.rate30(state, habit, today) + "%")),
        heatmap(habit, h.rest));
    });
    const legend = el("p", { class: "legend" },
      el("span", { class: "cell done", "aria-hidden": "true" }), "Done",
      el("span", { class: "cell rest", "aria-hidden": "true" }), "Rest day",
      el("span", { class: "cell open", "aria-hidden": "true" }), "Not done");
    return [head, legend, ...cards];
  }

  /* About */
  // The one-pager lives outside the offline cache, so check that it is reachable before leaving the app.
  function builtLink() {
    const link = el("a", { class: "btn soft", href: "../", "data-focus": "built" }, "How this app was built");
    link.addEventListener("click", async (event) => {
      if (event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      try {
        if (navigator.onLine === false) throw new Error("offline");
        await fetch(link.href, { method: "HEAD", cache: "no-store" });
        location.assign(link.href);
      } catch (error) {
        say("error", "That page needs a connection. The app itself keeps working offline.", "link");
      }
    });
    return link;
  }
  function aboutView() {
    return [
      el("section", { class: "greet" }, el("p", { class: "date" }, "About Tend"), el("h1", {}, "Small habits, tended calmly")),
      el("section", { class: "card stack" },
        el("h2", {}, "Your data stays on this device"),
        el("p", {}, "There is no account and no tracking. Tend works offline. Export a file to keep a copy or to move to another device."),
        button("btn primary", "Export to JSON", exportData, { "data-focus": "export" }),
        button("btn soft", "Import from JSON", () => fileInput.click(), { "data-focus": "import" }),
        messageFor("data")),
      el("section", { class: "card stack" },
        el("h2", {}, "Start over or look around"),
        button("btn soft", "Load example habits", loadExamples, { "data-focus": "examples" }),
        button("btn link-danger", "Reset all data", () => confirmDialog("Reset all data?", "All habits and history on this device will be removed.", "Reset", () => {
          replaceState(L.emptyState());
          say("ok", "All data was reset.");
        }), { "data-focus": "reset" })),
      builtLink(),
      messageFor("link")
    ];
  }

  /* shell */
  function render() {
    const name = currentView();
    const focused = document.activeElement && document.activeElement.dataset.focus;
    document.getElementById("screen-name").textContent = VIEWS[name];
    document.getElementById("notice").hidden = saving;
    view.dataset.view = name;
    view.replaceChildren(...{ today: todayView, progress: progressView, about: aboutView }[name]());
    for (const tab of tabs.children) {
      if (tab.dataset.view === name) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    }
    const target = focused && view.querySelector('[data-focus="' + focused + '"]');
    if (target) target.focus({ preventScroll: true });
  }
  function go(name) {
    if (currentView() === name) render();
    else location.hash = name;
  }
  function rollover() {
    const now = L.today();
    if (now === today) return false;
    today = selected = now;
    lastWeek = false;
    render();
    return true;
  }

  for (const [name, label] of Object.entries(VIEWS)) {
    tabs.append(el("button", { type: "button", class: "tab", "data-view": name, onclick: () => go(name) }, icon(name), el("span", {}, label)));
  }
  window.addEventListener("hashchange", () => { message = null; render(); window.scrollTo(0, 0); });
  document.addEventListener("visibilitychange", rollover);
  window.addEventListener("focus", rollover);
  setInterval(rollover, 60000);
  // Another tab changed the data: take over what it saved.
  window.addEventListener("storage", (event) => {
    if (event.key !== STORE && event.key !== null) return;
    state = L.emptyState();
    saving = true;
    unreadable = false;
    load();
    render();
  });
  load();
  render();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").catch(() => { /* the app works without offline support */ });
  }
})();
