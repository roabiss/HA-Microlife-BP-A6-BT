/* Microlife BP A6 BT dashboard card: readings table, blood pressure and pulse charts. */

const TEXT = {
  en: {
    title: "Blood pressure",
    all: "Everyone",
    unassigned: "Unassigned",
    days: (n) => `${n} days`,
    year: "1 year",
    everything: "All",
    date: "Date & time",
    sys: "Systolic",
    sysShort: "Sys.",
    diaShort: "Dia.",
    dia: "Diastolic",
    pulse: "Pulse",
    person: "Person",
    evaluation: "Evaluation",
    last: "Last measurement",
    whose: "Whose is it?",
    evShort: {
      normal: "Normal",
      elevated: "Elevated",
      stage1: "Stage 1",
      stage2: "Stage 2",
      crisis: "Crisis",
      hypo: "Low",
    },
    bp: "Blood pressure",
    none: "No measurements in this period.",
    loading: "Loading…",
    noMonitor: "The Microlife monitor was not found. Is the integration set up?",
    average: "Average",
    count: (n) => (n === 1 ? "1 measurement" : `${n} measurements`),
    selected: (n) => (n === 1 ? "1 selected" : `${n} selected`),
    moveTo: "Move to",
    move: "Move",
    cancel: "Cancel",
    hint: "Tap a row to move it to another person.",
    failed: "The change could not be saved.",
    more: (n) => `Only the newest ${n} are listed; the charts show all.`,
    ev: {
      normal: "Normal",
      elevated: "Elevated",
      stage1: "Hypertension stage 1",
      stage2: "Hypertension stage 2",
      crisis: "Hypertensive crisis",
      hypo: "Hypotension",
    },
    ed: {
      entry_id: "Monitor",
      title: "Title",
      systolic_threshold: "Systolic threshold (mmHg)",
      diastolic_threshold: "Diastolic threshold (mmHg)",
      period: "Period shown at first",
      show_table: "Show the table",
      show_charts: "Show the charts",
    },
  },
  ro: {
    title: "Tensiune arterială",
    all: "Toate persoanele",
    unassigned: "Neatribuite",
    days: (n) => `${n} zile`,
    year: "1 an",
    everything: "Tot",
    date: "Data și ora",
    sys: "Sistolică",
    sysShort: "Sis.",
    diaShort: "Dia.",
    dia: "Diastolică",
    pulse: "Puls",
    person: "Persoană",
    evaluation: "Evaluare",
    last: "Ultima măsurătoare",
    whose: "A cui e?",
    evShort: {
      normal: "Normal",
      elevated: "Crescută",
      stage1: "Stadiul 1",
      stage2: "Stadiul 2",
      crisis: "Criză",
      hypo: "Scăzută",
    },
    bp: "Tensiune",
    none: "Nicio măsurătoare în această perioadă.",
    loading: "Se încarcă…",
    noMonitor: "Tensiometrul Microlife nu a fost găsit. Este configurată integrarea?",
    average: "Medie",
    count: (n) => (n === 1 ? "1 măsurătoare" : `${n} măsurători`),
    selected: (n) => (n === 1 ? "1 selectată" : `${n} selectate`),
    moveTo: "Mută la",
    move: "Mută",
    cancel: "Renunță",
    hint: "Apasă pe un rând ca să îl muți la altă persoană.",
    failed: "Modificarea nu a putut fi salvată.",
    more: (n) => `Sunt listate doar cele mai noi ${n}; graficele le arată pe toate.`,
    ev: {
      normal: "Normal",
      elevated: "Tensiune crescută",
      stage1: "Hipertensiune stadiul 1",
      stage2: "Hipertensiune stadiul 2",
      crisis: "Criză hipertensivă",
      hypo: "Hipotensiune",
    },
    ed: {
      entry_id: "Tensiometru",
      title: "Titlu",
      systolic_threshold: "Prag sistolică (mmHg)",
      diastolic_threshold: "Prag diastolică (mmHg)",
      period: "Perioada afișată la început",
      show_table: "Afișează tabelul",
      show_charts: "Afișează graficele",
    },
  },
};

const PERIODS = ["7", "30", "90", "365", "all"];
const ALL = "__all__";
const NOBODY = "__none__";
const MAX_ROWS = 300;
const COLOR = { sys: "#2f7fd6", dia: "#2e9d5b", pulse: "#17a2a8", limit: "#e0444e" };
// Text on the evaluation badge: dark where white would be hard to read.
const EV_TEXT = { elevated: "#1f1a00" };
const EV_COLOR = {
  normal: "#2e9d5b",
  elevated: "#d9a400",
  stage1: "#e8833a",
  stage2: "#e0444e",
  crisis: "#b3202c",
  hypo: "#2f7fd6",
};

const language = (hass) => {
  const code =
    (hass && ((hass.locale && hass.locale.language) || hass.language)) ||
    document.documentElement.lang ||
    "en";
  return String(code).toLowerCase().startsWith("ro") ? "ro" : "en";
};

const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );

// Same order as the integration's evaluation sensor.
const classify = (s, d) => {
  if (s >= 180 || d >= 120) return "crisis";
  if (s >= 140 || d >= 90) return "stage2";
  if (s >= 130 || d >= 80) return "stage1";
  if (s >= 120) return "elevated";
  if (s < 90 || d < 60) return "hypo";
  return "normal";
};

const periodLabel = (t, value) => {
  if (value === "all") return t.everything;
  if (value === "365") return t.year;
  return t.days(Number(value));
};

const niceStep = (span, target) => {
  const raw = span / target;
  for (const step of [5, 10, 20, 25, 50]) if (step >= raw) return step;
  return 100;
};

class MicrolifeBpCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._data = null;
    this._error = null;
    this._person = ALL;
    this._period = "30";
    this._selected = new Set();
    this._target = null;
    this._width = 0;
    this._unsub = null;
    this._subscribing = false;
    this._retry = null;
    this._message = null;
    this._attempts = 0;
    this._readyConnection = null;
    this._onReady = () => {
      // The old subscription died with the old connection.
      this._unsub = null;
      clearTimeout(this._retry);
      this._retry = null;
      this._subscribe();
    };
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    const root = document.querySelector("home-assistant");
    const t = TEXT[language(root && root.hass)];
    return {
      schema: [
        {
          name: "entry_id",
          selector: { config_entry: { integration: "microlife_bp" } },
        },
        { name: "title", selector: { text: {} } },
        {
          type: "grid",
          name: "",
          schema: [
            {
              name: "systolic_threshold",
              selector: { number: { min: 90, max: 200, step: 1, mode: "box" } },
            },
            {
              name: "diastolic_threshold",
              selector: { number: { min: 50, max: 130, step: 1, mode: "box" } },
            },
          ],
        },
        {
          name: "period",
          selector: {
            select: {
              mode: "dropdown",
              options: PERIODS.map((value) => ({
                value,
                label: periodLabel(t, value),
              })),
            },
          },
        },
        { name: "show_table", selector: { boolean: {} } },
        { name: "show_charts", selector: { boolean: {} } },
      ],
      computeLabel: (schema) => t.ed[schema.name] || schema.name,
    };
  }

  setConfig(config) {
    const previous = this._config.entry_id;
    this._config = {
      systolic_threshold: 135,
      diastolic_threshold: 85,
      period: "30",
      show_table: true,
      show_charts: true,
      ...config,
    };
    this._period = PERIODS.includes(String(this._config.period))
      ? String(this._config.period)
      : "30";
    if (previous !== this._config.entry_id && this._unsub) {
      this._unsubscribe();
      this._data = null;
    }
    this._subscribe();
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._render();
    this._subscribe();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 6, min_rows: 4 };
  }

  connectedCallback() {
    if (!this._observer && window.ResizeObserver) {
      this._observer = new ResizeObserver((entries) => {
        const width = Math.round(entries[0].contentRect.width);
        if (width && Math.abs(width - this._width) > 4) {
          this._width = width;
          this._render();
        }
      });
    }
    if (this._observer) this._observer.observe(this);
    this._subscribe();
  }

  disconnectedCallback() {
    if (this._observer) this._observer.disconnect();
    if (this._readyConnection) {
      this._readyConnection.removeEventListener("ready", this._onReady);
      this._readyConnection = null;
    }
    this._unsubscribe();
  }

  _unsubscribe() {
    clearTimeout(this._retry);
    this._retry = null;
    if (this._unsub) {
      const unsub = this._unsub;
      this._unsub = null;
      Promise.resolve(unsub()).catch(() => {});
    }
  }

  _retryLater() {
    clearTimeout(this._retry);
    // Quick at first (a reload takes seconds), then slower.
    this._attempts += 1;
    const delay = this._attempts <= 5 ? 4000 : 30000;
    this._retry = setTimeout(() => {
      this._retry = null;
      this._subscribe();
    }, delay);
  }

  async _subscribe() {
    if (!this._hass || !this.isConnected || this._unsub || this._subscribing) return;
    if (this._retry) return;
    this._subscribing = true;
    const connection = this._hass.connection;
    if (this._readyConnection !== connection && connection.addEventListener) {
      // After Home Assistant restarts, the connection comes back before the
      // integration is loaded: subscribe again ourselves, with retries.
      if (this._readyConnection) {
        this._readyConnection.removeEventListener("ready", this._onReady);
      }
      connection.addEventListener("ready", this._onReady);
      this._readyConnection = connection;
    }
    const wanted = this._config.entry_id || null;
    const message = { type: "microlife_bp/subscribe" };
    if (wanted) message.entry_id = wanted;
    try {
      const unsub = await connection.subscribeMessage((payload) => {
        if (payload.unloaded) {
          // The integration is reloading: ask again in a moment.
          this._unsubscribe();
          this._retryLater();
          return;
        }
        this._error = null;
        this._attempts = 0;
        this._data = payload;
        const known = new Set(payload.records.map((r) => r.k));
        for (const key of [...this._selected]) if (!known.has(key)) this._selected.delete(key);
        if (
          this._person !== ALL &&
          this._person !== NOBODY &&
          !payload.persons.includes(this._person)
        ) {
          this._person = ALL;
        }
        this._render();
      }, message, { resubscribe: false });
      if (!this.isConnected) {
        Promise.resolve(unsub()).catch(() => {});
      } else if ((this._config.entry_id || null) !== wanted) {
        // Another monitor was chosen in the editor meanwhile.
        Promise.resolve(unsub()).catch(() => {});
        setTimeout(() => this._subscribe(), 0);
      } else {
        this._unsub = unsub;
      }
    } catch (err) {
      this._error = "noMonitor";
      this._render();
      this._retryLater();
    } finally {
      this._subscribing = false;
    }
  }

  async _assign(keys, person) {
    if (!this._data || !keys.length) return;
    try {
      await this._hass.connection.sendMessagePromise({
        type: "microlife_bp/assign",
        entry_id: this._data.entry_id,
        keys,
        person,
      });
      for (const key of keys) this._selected.delete(key);
      this._message = null;
    } catch (err) {
      this._message = "failed";
    }
    this._render();
  }

  _move() {
    return this._assign([...this._selected], this._target === NOBODY ? null : this._target);
  }

  // Newest reading of the selected person, whatever the period shown.
  _latest() {
    if (!this._data) return null;
    let latest = null;
    for (const r of this._data.records) {
      if (this._person === NOBODY && r.person) continue;
      if (this._person !== ALL && this._person !== NOBODY && r.person !== this._person) continue;
      const time = new Date(r.t).getTime();
      if (!latest || time >= latest.time) latest = { ...r, time };
    }
    return latest;
  }

  _records() {
    if (!this._data) return [];
    const since =
      this._period === "all" ? 0 : Date.now() - Number(this._period) * 86400000;
    return this._data.records
      .map((r) => ({ ...r, time: new Date(r.t).getTime() }))
      .filter((r) => {
        if (r.time < since) return false;
        if (this._person === ALL) return true;
        if (this._person === NOBODY) return !r.person;
        return r.person === this._person;
      })
      .sort((a, b) => a.time - b.time);
  }

  _formatters(lang) {
    const zone = this._hass && this._hass.config && this._hass.config.time_zone;
    const make = (options) => {
      try {
        return new Intl.DateTimeFormat(lang, { ...options, timeZone: zone });
      } catch (err) {
        return new Intl.DateTimeFormat(lang, options);
      }
    };
    return {
      full: make({
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      }),
      day: make({ day: "2-digit", month: "2-digit" }),
      dayYear: make({ day: "2-digit", month: "2-digit", year: "2-digit" }),
      short: make({
        day: "2-digit",
        month: "2-digit",
        year: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      }),
      hour: make({ day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }),
    };
  }

  _chart(records, series, limits, title, unit, fmt) {
    const width = Math.max(260, this._chartWidth || 600);
    const height = 220;
    const pad = { left: 38, right: 12, top: 26, bottom: 30 };
    const innerW = width - pad.left - pad.right;
    const innerH = height - pad.top - pad.bottom;

    const values = records.flatMap((r) => series.map((s) => r[s.key]));
    for (const limit of limits) values.push(limit.value);
    let low = Math.min(...values);
    let high = Math.max(...values);
    const step = niceStep(Math.max(high - low, 20), 5);
    low = Math.floor((low - 3) / step) * step;
    high = Math.ceil((high + 3) / step) * step;

    let start = records[0].time;
    let end = records[records.length - 1].time;
    if (this._period !== "all") {
      end = Math.max(end, Date.now());
      start = Math.min(start, end - Number(this._period) * 86400000);
    }
    if (end - start < 3600000) {
      start -= 1800000;
      end += 1800000;
    }
    const x = (time) => pad.left + ((time - start) / (end - start)) * innerW;
    const y = (value) => pad.top + (1 - (value - low) / (high - low)) * innerH;

    let out = `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="${esc(title)}">`;
    out += `<text class="ct" x="${pad.left}" y="15">${esc(title)}</text>`;
    let legendX = width - pad.right;
    for (const s of [...series].reverse()) {
      const label = esc(s.label);
      const w = label.length * 6.4 + 22;
      legendX -= w;
      out += `<rect x="${legendX}" y="7" width="12" height="3" rx="1.5" fill="${s.color}"/>`;
      out += `<text class="lg" x="${legendX + 16}" y="13">${label}</text>`;
    }
    for (let v = low; v <= high + 0.001; v += step) {
      out += `<line class="grid" x1="${pad.left}" x2="${width - pad.right}" y1="${y(v)}" y2="${y(v)}"/>`;
      out += `<text class="ax" x="${pad.left - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
    }
    const span = end - start;
    const ticks = Math.max(2, Math.min(7, Math.floor(innerW / 70)));
    const tickFmt = span < 2 * 86400000 ? fmt.hour : span > 300 * 86400000 ? fmt.dayYear : fmt.day;
    for (let i = 0; i <= ticks; i++) {
      const time = start + (span * i) / ticks;
      const anchor = i === 0 ? "start" : i === ticks ? "end" : "middle";
      out += `<line class="grid v" x1="${x(time)}" x2="${x(time)}" y1="${pad.top}" y2="${pad.top + innerH}"/>`;
      out += `<text class="ax" x="${x(time)}" y="${height - 10}" text-anchor="${anchor}">${esc(tickFmt.format(new Date(time)))}</text>`;
    }
    for (const limit of limits) {
      out += `<line class="limit" x1="${pad.left}" x2="${width - pad.right}" y1="${y(limit.value)}" y2="${y(limit.value)}"/>`;
    }
    for (const s of series) {
      const points = records.map((r) => `${x(r.time).toFixed(1)},${y(r[s.key]).toFixed(1)}`);
      if (points.length > 1) {
        out += `<polyline fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="${points.join(" ")}"/>`;
      }
      const radius = records.length > 120 ? 1.6 : records.length > 40 ? 2.4 : 3.2;
      for (const r of records) {
        out += `<circle cx="${x(r.time).toFixed(1)}" cy="${y(r[s.key]).toFixed(1)}" r="${radius}" fill="${s.color}"><title>${esc(fmt.full.format(new Date(r.time)))} · ${esc(s.label)} ${r[s.key]} ${unit}</title></circle>`;
      }
    }
    return out + "</svg>";
  }

  _render() {
    if (!this._hass) return;
    const lang = language(this._hass);
    const t = TEXT[lang];
    const config = this._config;
    const fmt = this._formatters(lang);
    const title = config.title || (this._data && this._data.name) || t.title;
    const persons = (this._data && this._data.persons) || [];
    // False when an administrator allowed moving only to administrators.
    const canMove = !this._data || this._data.can_move !== false;
    if (!canMove) this._selected.clear();
    const sysLimit = Number(config.systolic_threshold) || 135;
    const diaLimit = Number(config.diastolic_threshold) || 85;

    const wide = this._width >= 760 && config.show_table && config.show_charts;
    const cardInner = Math.max(240, (this._width || 600) - 32);
    // The evaluation is a coloured dot everywhere; its text needs room.
    const leftWidth = wide ? (this._width >= 960 ? 530 : 450) : 0;
    this._chartWidth = wide ? cardInner - leftWidth - 16 : cardInner;
    const compact = !wide && cardInner < 520;
    const evText = wide ? this._width >= 960 : !compact;
    const evCell = (r) => {
      const ev = classify(r.s, r.d);
      const text = evText ? ` ${esc(t.evShort[ev])}` : "";
      return `<td class="l ev" title="${esc(t.ev[ev])}"><span class="dot" style="background:${EV_COLOR[ev]}"></span>${text}</td>`;
    };

    let body = "";
    if (this._error && !this._data) {
      body = `<div class="empty">${esc(t[this._error])}</div>`;
    } else if (!this._data) {
      body = `<div class="empty">${esc(t.loading)}</div>`;
    } else {
      const records = this._records();
      const latest = this._latest();
      if (latest) {
        const ev = classify(latest.s, latest.d);
        let who = "";
        if (latest.person && this._person === ALL) who = ` · ${esc(latest.person)}`;
        let whose = "";
        if (!latest.person && persons.length && canMove) {
          whose =
            `<div class="whose"><span>${esc(t.whose)}</span>` +
            persons
              .map((p) => `<button class="who" data-who="${esc(p)}">${esc(p)}</button>`)
              .join("") +
            "</div>";
        }
        body += `<div class="last" style="--ev:${EV_COLOR[ev]};--evtext:${EV_TEXT[ev] || "#fff"}">
          <div class="lastmain">
            <div class="lastlabel">${esc(t.last)}</div>
            <div class="bpnum">${latest.s}<span class="slash">/</span>${latest.d}<span class="unit">mmHg</span></div>
            <div class="pulsenum"><span class="heart">♥</span>${latest.p}<span class="unit">bpm</span></div>
          </div>
          <div class="lastside">
            <span class="badge">${esc(t.ev[ev])}</span>
            <div class="when">${esc(fmt.full.format(new Date(latest.time)))}${who}</div>
            ${whose}
          </div>
        </div>`;
        if (this._message && !config.show_table) body += `<div class="note err">${esc(t[this._message])}</div>`;
      }
      if (!records.length) {
        body += `<div class="empty">${esc(t.none)}</div>`;
      } else {
        const mean = (key) =>
          Math.round(records.reduce((sum, r) => sum + r[key], 0) / records.length);
        body += `<div class="summary">${esc(t.average)}: <b>${mean("s")}/${mean("d")}</b> mmHg · ${esc(t.pulse.toLowerCase())} <b>${mean("p")}</b> · ${esc(t.count(records.length))}</div>`;

        let table = "";
        if (config.show_table) {
          const showPerson = persons.length > 0;
          const canPick = showPerson && canMove;
          const rows = [...records].reverse().slice(0, MAX_ROWS);
          table += `<div class="tablebox"><table><thead><tr><th class="l">${esc(t.date)}</th><th>${esc(compact ? t.sysShort : t.sys)}</th><th>${esc(compact ? t.diaShort : t.dia)}</th><th>${esc(t.pulse)}</th>`;
          if (showPerson) table += `<th class="l">${esc(t.person)}</th>`;
          table += `<th class="l ev">${evText ? esc(t.evaluation) : ""}</th>`;
          table += "</tr></thead><tbody>";
          for (const r of rows) {
            const selected = this._selected.has(r.k) ? " sel" : "";
            const pick = canPick ? ` data-k="${esc(r.k)}" tabindex="0"` : "";
            table += `<tr class="${canPick ? "pick" : ""}${selected}"${pick}>`;
            table += `<td class="l">${esc((compact ? fmt.short : fmt.full).format(new Date(r.time)))}</td>`;
            table += `<td class="${r.s >= sysLimit ? "hi" : ""}">${r.s}</td>`;
            table += `<td class="${r.d >= diaLimit ? "hi" : ""}">${r.d}</td>`;
            table += `<td>${r.p}</td>`;
            if (showPerson) table += `<td class="l">${r.person ? esc(r.person) : "–"}</td>`;
            table += evCell(r);
            table += "</tr>";
          }
          table += "</tbody></table></div>";
          if (records.length > MAX_ROWS) table += `<div class="note">${esc(t.more(MAX_ROWS))}</div>`;
          if (canPick) {
            if (this._selected.size) {
              if (this._target !== NOBODY && !persons.includes(this._target)) this._target = persons[0];
              const options = [
                `<option value="${NOBODY}"${this._target === NOBODY ? " selected" : ""}>${esc(t.unassigned)}</option>`,
                ...persons.map(
                  (p) =>
                    `<option value="${esc(p)}"${this._target === p ? " selected" : ""}>${esc(p)}</option>`
                ),
              ].join("");
              table += `<div class="bar"><span>${esc(t.selected(this._selected.size))} · ${esc(t.moveTo)}</span><select id="target">${options}</select><button id="move" class="primary">${esc(t.move)}</button><button id="cancel">${esc(t.cancel)}</button></div>`;
            } else {
              table += `<div class="note">${esc(t.hint)}</div>`;
            }
            if (this._message) table += `<div class="note err">${esc(t[this._message])}</div>`;
          }
        }

        let charts = "";
        if (config.show_charts) {
          charts += this._chart(
            records,
            [
              { key: "s", label: t.sys, color: COLOR.sys },
              { key: "d", label: t.dia, color: COLOR.dia },
            ],
            [{ value: sysLimit }, { value: diaLimit }],
            `${t.bp} (mmHg)`,
            "mmHg",
            fmt
          );
          charts += this._chart(
            records,
            [{ key: "p", label: t.pulse, color: COLOR.pulse }],
            [],
            `${t.pulse} (bpm)`,
            "bpm",
            fmt
          );
        }
        body += `<div class="content${wide ? " wide" : ""}">`;
        if (table) body += `<div class="left">${table}</div>`;
        if (charts) body += `<div class="charts">${charts}</div>`;
        body += "</div>";
      }
    }

    const personOptions = [
      [ALL, t.all],
      ...persons.map((p) => [p, p]),
      ...(persons.length ? [[NOBODY, t.unassigned]] : []),
    ]
      .map(
        ([value, label]) =>
          `<option value="${esc(value)}"${this._person === value ? " selected" : ""}>${esc(label)}</option>`
      )
      .join("");
    const periodOptions = PERIODS.map(
      (value) =>
        `<option value="${value}"${this._period === value ? " selected" : ""}>${esc(periodLabel(t, value))}</option>`
    ).join("");

    const scroll = this.shadowRoot.querySelector(".tablebox");
    const scrollTop = scroll ? scroll.scrollTop : 0;

    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; }
        ha-card { padding: 16px; box-sizing: border-box; color: var(--primary-text-color); }
        .head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-bottom: 8px; }
        .title { flex: 1 1 auto; font-size: 1.25rem; font-weight: 500; color: var(--primary-text-color); min-width: 120px; }
        select, button {
          font: inherit; font-size: 0.9rem; color: var(--primary-text-color);
          background: var(--secondary-background-color, rgba(127,127,127,.12));
          border: 1px solid var(--divider-color, rgba(127,127,127,.3));
          border-radius: 8px; padding: 6px 10px; min-height: 34px;
        }
        button { cursor: pointer; }
        button.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
        select:focus-visible, button:focus-visible, tr:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
        .summary { color: var(--secondary-text-color); font-size: 0.9rem; margin-bottom: 12px; }
        .summary b { color: var(--primary-text-color); font-weight: 600; }
        .content { display: flex; flex-direction: column-reverse; gap: 16px; }
        .content.wide { flex-direction: row; align-items: flex-start; }
        .content.wide .left { flex: 0 0 ${leftWidth}px; max-width: ${leftWidth}px; }
        .dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; vertical-align: baseline; }
        .last { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 28px; padding: 14px 16px; margin-bottom: 12px;
          border: 1px solid var(--divider-color, rgba(127,127,127,.3)); border-left: 5px solid var(--ev); border-radius: 10px; }
        .lastlabel { font-size: 0.8rem; color: var(--secondary-text-color); margin-bottom: 2px; }
        .bpnum { font-size: 2.3rem; font-weight: 600; line-height: 1.15; font-variant-numeric: tabular-nums; }
        .pulsenum { font-size: 1.35rem; font-weight: 500; line-height: 1.3; font-variant-numeric: tabular-nums; }
        .slash { margin: 0 0.12em; color: var(--secondary-text-color); font-weight: 400; }
        .unit { font-size: 0.9rem; font-weight: 400; color: var(--secondary-text-color); margin-left: 0.35em; }
        .heart { color: #e0444e; margin-right: 0.3em; }
        .lastside { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; }
        .badge { display: inline-block; padding: 4px 12px; border-radius: 999px; background: var(--ev); color: var(--evtext, #fff); font-size: 0.95rem; font-weight: 600; }
        .when { font-size: 0.9rem; color: var(--secondary-text-color); }
        .whose { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 0.9rem; }
        .charts { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; gap: 8px; }
        svg { display: block; max-width: 100%; height: auto; }
        .tablebox { max-height: 440px; overflow: auto; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); border-radius: 10px; }
        table { width: 100%; border-collapse: collapse; font-size: 0.9rem; color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
        th, td { padding: 8px 8px; text-align: center; white-space: nowrap; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.2)); }
        th { position: sticky; top: 0; z-index: 1; background: var(--card-background-color, var(--ha-card-background, #fff)); color: var(--secondary-text-color); font-weight: 500; }
        .l { text-align: left; }
        tbody tr:last-child td { border-bottom: 0; }
        tr.pick { cursor: pointer; }
        tr.pick:hover td { background: rgba(127,127,127,.10); }
        tr.sel td { background: color-mix(in srgb, var(--primary-color) 22%, transparent); }
        td.hi { color: var(--error-color, #db4437); font-weight: 700; }
        .note { color: var(--secondary-text-color); font-size: 0.8rem; margin-top: 8px; }
        .note.err { color: var(--error-color, #db4437); }
        .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; font-size: 0.9rem; color: var(--primary-text-color); }
        .empty { padding: 32px 8px; text-align: center; color: var(--secondary-text-color); }
        .ct { font-size: 13px; font-weight: 500; fill: var(--primary-text-color); }
        .lg, .ax { font-size: 11px; fill: var(--secondary-text-color); }
        .grid { stroke: var(--divider-color, rgba(127,127,127,.3)); stroke-width: 1; }
        .grid.v { opacity: .5; }
        .limit { stroke: ${COLOR.limit}; stroke-width: 1.5; stroke-dasharray: 3 4; }
      </style>
      <ha-card>
        <div class="head">
          <div class="title">${esc(title)}</div>
          <select id="person" aria-label="${esc(t.person)}">${personOptions}</select>
          <select id="period">${periodOptions}</select>
        </div>
        ${body}
      </ha-card>`;

    const root = this.shadowRoot;
    const again = root.querySelector(".tablebox");
    if (again) again.scrollTop = scrollTop;
    root.getElementById("person").addEventListener("change", (ev) => {
      this._person = ev.target.value;
      this._selected.clear();
      this._render();
    });
    root.getElementById("period").addEventListener("change", (ev) => {
      this._period = ev.target.value;
      this._selected.clear();
      this._render();
    });
    const toggle = (row) => {
      const key = row.dataset.k;
      if (this._selected.has(key)) this._selected.delete(key);
      else this._selected.add(key);
      this._message = null;
      this._render();
    };
    for (const row of root.querySelectorAll("tr.pick")) {
      row.addEventListener("click", () => toggle(row));
      row.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          toggle(row);
        }
      });
    }
    for (const button of root.querySelectorAll("button.who")) {
      button.addEventListener("click", () => {
        const latest = this._latest();
        if (latest && !latest.person) this._assign([latest.k], button.dataset.who);
      });
    }
    const target = root.getElementById("target");
    if (target) {
      target.addEventListener("change", (ev) => {
        this._target = ev.target.value;
      });
      root.getElementById("move").addEventListener("click", () => this._move());
      root.getElementById("cancel").addEventListener("click", () => {
        this._selected.clear();
        this._render();
      });
    }
  }
}

if (!customElements.get("microlife-bp-card")) {
  customElements.define("microlife-bp-card", MicrolifeBpCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "microlife-bp-card",
    name: "Microlife BP",
    description: "Blood pressure readings: table and charts / Tensiune: tabel și grafice",
    preview: false,
    documentationURL: "https://github.com/roabiss/HA-Microlife-BP-A6-BT",
  });
}
