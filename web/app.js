// Job Bland-o-Meter website: search, AI calls and display. The rules live in core.js (tested against Python).
import * as core from "./core.js";

{
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const sleep = (ms, signal) => new Promise((res, rej) => {
    const t = setTimeout(res, ms);
    signal?.addEventListener("abort", () => { clearTimeout(t); rej(new DOMException("aborted", "AbortError")); }, { once: true });
  });

  const ARBEITNOW = "https://www.arbeitnow.com/api/job-board-api";
  const MAX_PAGES = 10;      // 300 ads per page, newest first
  const WANTED = 10;
  const PAGE_PAUSE = 1200;   // be gentle with the free API
  const COHERE_MODEL = "command-a-03-2025";
  const COHERE_GAP = 3200;   // trial keys allow 20 calls a minute
  const LABELS = { clear: "Clear", "some details": "Some details", vague: "Vague" };
  const CLS = { clear: "clear", "some details": "some", vague: "vague" };
  const SCALE = 60;          // the meter runs from 0 to 60; real scores rarely go higher

  let cfg = null, sample = [];
  let titles = [], titlesFrom = "";
  let sampleMode = false, chipsOpen = false;
  let results = [];          // {job, state: wait|busy|done|err|none, r, error, model}
  let run = null;            // AbortController of the running search
  let sortBy = "score";
  let lastCohereCall = 0;

  // ------------------------------------------------------------------ storage (may be blocked: never required)
  const store = {
    get(k, s = localStorage) { try { return s.getItem(k); } catch { return null; } },
    set(k, v, s = localStorage) { try { s.setItem(k, v); } catch { /* full or blocked */ } },
    del(k, s = localStorage) { try { s.removeItem(k); } catch { /* blocked */ } },
  };
  const prefs = (() => { try { return JSON.parse(store.get("bom:prefs") || "{}"); } catch { return {}; } })();
  const savePrefs = () => store.set("bom:prefs", JSON.stringify({
    field: $("field").value, country: $("country").value, remote: $("remote").checked,
    provider: provider(), model: $("model").value,
  }));

  const provider = () => document.querySelector('input[name="provider"]:checked')?.value || "cohere";
  const keyName = (p) => `bom:key:${p}`;
  const getKey = (p = provider()) => store.get(keyName(p)) || store.get(keyName(p), sessionStorage) || "";
  const modelId = () => (provider() === "cohere" ? COHERE_MODEL : $("model").value);
  const calibrated = () => modelId() === COHERE_MODEL || modelId() === "cohere/command-a";

  // ------------------------------------------------------------------ AI calls
  class KeyProblem extends Error {}

  async function callAI(messages, signal) {
    const p = provider(), key = getKey(p);
    if (!key) throw new KeyProblem("No AI key yet.");
    for (let attempt = 1; ; attempt++) {
      if (p === "cohere") {
        const wait = COHERE_GAP - (Date.now() - lastCohereCall);
        if (wait > 0) await sleep(wait, signal);
        lastCohereCall = Date.now();
      }
      let resp;
      try {
        resp = p === "cohere"
          ? await fetch("https://api.cohere.com/v2/chat", {
            method: "POST", signal,
            headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
            body: JSON.stringify({ model: COHERE_MODEL, messages, response_format: { type: "json_object" }, temperature: 0 }),
          })
          : await fetch("https://openrouter.ai/api/v1/chat/completions", {
            method: "POST", signal,
            headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json", "X-Title": "Job Bland-o-Meter" },
            body: JSON.stringify({
              model: modelId(), messages, response_format: { type: "json_object" }, max_tokens: 16000,
              ...(modelId().startsWith("openai/gpt-5") ? {} : { temperature: 0 }),
            }),
          });
      } catch (e) {
        if (e.name === "AbortError") throw e;
        if (attempt < 3) { await sleep(1000 * attempt, signal); continue; }
        throw new Error("The AI service could not be reached. Check your connection.");
      }
      if (resp.status === 401 || resp.status === 403) throw new KeyProblem("The AI provider refused the key. Check that it was copied completely.");
      if (resp.status === 402) throw new KeyProblem("Your OpenRouter account has no credit left.");
      if ((resp.status === 429 || resp.status >= 500) && attempt < 4) {
        const after = Number(resp.headers.get("retry-after"));
        await sleep(Number.isFinite(after) && after > 0 ? after * 1000 : 4000 * attempt, signal);
        continue;
      }
      if (!resp.ok) throw new Error(resp.status === 429 ? "Too many requests: the provider's rate limit is reached. Try again in a minute." : `The AI provider answered with HTTP ${resp.status}.`);
      const data = await resp.json();
      const text = p === "cohere"
        ? (data?.message?.content || []).map((c) => c.text || "").join("")
        : data?.choices?.[0]?.message?.content || "";
      return text;
    }
  }

  // One posting, like src/llm_transform.py transform(): one retry that says what was wrong.
  async function readPosting(job, signal) {
    const cacheKey = `bom:r:${modelId()}:${job.job_id}`;
    const cached = store.get(cacheKey);
    if (cached) { try { return core.scorePosting(job, cached, cfg); } catch { store.del(cacheKey); } }
    let messages = core.buildMessages(job, cfg);
    for (let attempt = 1; attempt <= 2; attempt++) {
      const text = await callAI(messages, signal);
      try {
        const r = core.scorePosting(job, text, cfg);
        store.set(cacheKey, text);
        return r;
      } catch (e) {
        if (!(e instanceof core.LLMError) || attempt === 2) throw e;
        messages = [...messages, { role: "assistant", content: text },
          { role: "user", content: `Your answer was rejected: [${e.code}] ${e.message}. Return only the JSON object described, with all keys.` }];
      }
    }
  }

  // ------------------------------------------------------------------ search
  async function fetchPage(page, signal) {
    for (let attempt = 1; ; attempt++) {
      try {
        const resp = await fetch(`${ARBEITNOW}?page=${page}`, { signal });
        if (resp.status === 429 || resp.status >= 500) throw new Error(`HTTP ${resp.status}`);
        if (!resp.ok) throw Object.assign(new Error(`The job board answered with HTTP ${resp.status}.`), { final: true });
        const body = await resp.json();
        if (!Array.isArray(body?.data)) throw new Error("unexpected answer");
        return body.data;
      } catch (e) {
        if (e.name === "AbortError" || e.final) throw e;
        if (attempt >= 3) throw new Error("The job board (Arbeitnow) could not be reached. Try again in a minute.");
        await sleep(1500 * attempt, signal);
      }
    }
  }

  async function search(ev) {
    ev?.preventDefault();
    const field = $("field").value.trim();
    if (!field) { $("field").focus(); status("Type a job field first, for example “product management”."); return; }
    await ready;
    if (!cfg) return;
    if (!titles.length || field.toLowerCase() !== titlesFrom) setTitles(core.titlesFor(field), field);
    savePrefs();
    run?.abort();
    const ctl = new AbortController(); run = ctl;
    const { signal } = ctl;
    const country = $("country").value, withRemote = $("remote").checked;
    const match = core.titleMatcher(titles);
    const seen = new Set(), found = [];
    results = [];
    sampleMode = false;
    $("go").disabled = true;
    renderSummary();
    renderList();
    document.getElementById("results").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });

    try {
      for (let page = 1; page <= MAX_PAGES && found.length < WANTED; page++) {
        status(`Scanning the job board: page ${page} of up to ${MAX_PAGES} · ${found.length} of ${WANTED} found`, (page - 1) / MAX_PAGES * 0.5, true);
        if (page > 1) await sleep(PAGE_PAUSE, signal);
        const data = await fetchPage(page, signal);
        if (!data.length) break;
        for (const raw of data) {
          if (found.length >= WANTED) break;
          if (!raw || seen.has(raw.slug)) continue;
          seen.add(raw.slug);
          if (typeof raw.title !== "string" || !match(raw.title) || core.isStudentRole(raw.title)) continue;
          const job = core.toJob(raw);
          if (!job || !core.placeMatches(job, country, withRemote)) continue;
          const twin = `${job.title.toLowerCase()}|${job.description_text.slice(0, 400)}`;
          if (seen.has(twin)) continue; // the same ad posted twice, e.g. under two company names
          seen.add(twin);
          found.push(job);
        }
      }
      if (!found.length) {
        status(null);
        renderEmpty(field, country);
        return;
      }
      found.sort((a, b) => b.created_at - a.created_at);
      const key = getKey();
      results = found.map((job) => ({ job, state: key ? "wait" : "none" }));
      renderSummary();
      renderList();
      if (!key) { status(null); return; }
      await labelAll(signal);
    } catch (e) {
      if (e.name === "AbortError") return;
      status(e.message, null, false, true);
    } finally {
      if (run === ctl) { $("go").disabled = false; run = null; }
    }
  }

  async function labelAll(signal) {
    const todo = results.filter((x) => x.state === "wait" || x.state === "err");
    let done = 0;
    const step = () => status(`Reading the ads: ${done} of ${todo.length} done${provider() === "cohere" ? " · about 6 seconds each" : ""}`, 0.5 + (done / todo.length) * 0.5, true);
    step();
    const one = async (x) => {
      x.state = "busy"; renderCard(x);
      try {
        x.r = await readPosting(x.job, signal);
        x.model = modelId();
        x.state = "done";
      } catch (e) {
        if (e.name === "AbortError") throw e;
        x.state = "err"; x.error = e.message;
        if (e instanceof KeyProblem) {
          for (const y of results) if (y.state === "wait") { y.state = "none"; renderCard(y); }
          renderCard(x); renderSummary();
          throw e;
        }
      }
      done++; renderCard(x); renderSummary(); step();
    };
    const queue = [...todo];
    const workers = provider() === "cohere" ? 1 : 3;
    await Promise.all(Array.from({ length: workers }, async () => { while (queue.length) await one(queue.shift()); }));
    status(null);
    if (sortBy === "score") renderList();
  }

  // ------------------------------------------------------------------ rendering
  function status(text, progress = null, cancellable = false, isError = false) {
    const el = $("status");
    if (!text) { el.hidden = true; el.innerHTML = ""; return; }
    el.hidden = false;
    el.className = "status" + (isError ? " err" : "");
    el.innerHTML = `<p>${esc(text)}</p>` +
      (progress !== null ? `<div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(progress * 100)}"><i style="width:${Math.round(progress * 100)}%"></i></div>` : "") +
      (cancellable ? '<button class="btn ghost small" type="button" data-act="cancel">Stop</button>' : "") +
      (isError && /key|credit/i.test(text) ? '<button class="btn ghost small" type="button" data-act="key">Check key</button>' : "");
  }

  const ago = (ts) => {
    const days = Math.floor((Date.now() / 1000 - ts) / 86400);
    return days <= 0 ? "today" : days === 1 ? "yesterday" : days < 30 ? `${days} days ago` : new Date(ts * 1000).toLocaleDateString();
  };
  const place = (job) => [job.location, core.isRemote(job) && !/remote/i.test(job.location) ? "remote possible" : ""].filter(Boolean).join(" · ") || "location not stated";

  function scoreBlock(x) {
    if (x.state === "done") {
      const { score, label } = x.r;
      const w = Math.min(100, (score / SCALE) * 100);
      return `<div class="score"><span class="pill ${CLS[label]}">${LABELS[label]}</span>
        <span class="num" aria-label="score ${score}">${score}</span>
        <div class="meter" aria-hidden="true"><i class="c-${CLS[label]}" style="width:${w}%"></i><b style="left:${(cfg.some_min_score / SCALE) * 100}%"></b><b style="left:${(cfg.clear_min_score / SCALE) * 100}%"></b></div>
        <small>${x.r.specific} specific · ${x.r.generic} generic</small></div>`;
    }
    if (x.state === "busy") return '<div class="score"><span class="pill wait">Reading…</span></div>';
    if (x.state === "wait") return '<div class="score"><span class="pill wait">In line</span></div>';
    if (x.state === "err") return '<div class="score"><span class="pill err">Not labelled</span></div>';
    return '<div class="score"><span class="pill none">No label yet</span></div>';
  }

  function cardBody(x) {
    const { job } = x;
    const head = `<h3><a href="${esc(job.url)}" target="_blank" rel="noopener">${esc(job.title)}</a></h3>
      <p class="meta">${esc(job.company)} · ${esc(place(job))} · posted ${esc(ago(job.created_at))}</p>`;
    if (x.state === "busy" || x.state === "wait") {
      return head + '<div class="skel w1"></div><div class="skel w2"></div><div class="skel w3"></div>';
    }
    if (x.state === "err") {
      return head + `<p class="note">${esc(x.error)}</p><div class="cta"><button class="btn ghost small" type="button" data-act="retry" data-id="${esc(job.job_id)}">Try again</button></div>`;
    }
    if (x.state === "none") return head;
    const { answer, units } = x.r;
    const f = answer.facts;
    const facts = [
      f.salary && `<span title="${esc(f.salary)}">${/^\s*(salary|gehalt|pay)/i.test(f.salary) ? "" : "<b>Salary</b> "}${esc(f.salary)}</span>`,
      f.remote_policy.value !== "not_stated" && `<span title="${esc(f.remote_policy.quote)}"><b>${esc(f.remote_policy.value)}</b></span>`,
      f.team_or_reporting_line && `<span title="${esc(f.team_or_reporting_line)}"><b>Team</b> ${esc(f.team_or_reporting_line)}</span>`,
      f.hiring_process && `<span title="${esc(f.hiring_process)}"><b>Hiring</b> ${esc(f.hiring_process)}</span>`,
      f.tools_and_tech.length && `<span title="${esc(f.tools_and_tech.join(", "))}"><b>Tools</b> ${esc(f.tools_and_tech.slice(0, 4).join(", "))}</span>`,
    ].filter(Boolean).join("");
    const telling = answer.telling_sentences.map((n) => `<li>“${esc(units[n - 1])}”</li>`).join("");
    const counts = { S: 0, G: 0, A: 0 };
    answer.sentence_tags.forEach((t) => counts[t]++);
    const sents = units.map((u, i) => `<li class="${answer.sentence_tags[i]}">${esc(u)}</li>`).join("");
    const uncal = x.model && !/command-a/.test(x.model) ? '<p class="note">Labelled with GPT-5.5: it scores higher than the Cohere model the thresholds were fitted on.</p>' : "";
    return head +
      (answer.summary ? `<p class="summ">${esc(answer.summary)}</p>` : "") +
      (telling ? `<ul class="telling" aria-label="Most telling sentences">${telling}</ul>` : '<p class="note">No sentence says something you couldn’t guess from the title.</p>') +
      (facts ? `<div class="facts">${facts}</div>` : "") +
      `<details><summary>Show how all ${units.length} sentences were tagged</summary>
        <div class="key-row"><span><i class="sw" style="background:var(--mark)"></i>specific ${counts.S}</span><span>generic ${counts.G}</span><span>admin ${counts.A} (not counted)</span></div>
        <ol class="sents">${sents}</ol></details>` +
      (x.r.warnings ? `<p class="note">${x.r.warnings} answer detail${x.r.warnings > 1 ? "s" : ""} failed the checks and ${x.r.warnings > 1 ? "were" : "was"} dropped.</p>` : "") + uncal;
  }

  const cardHtml = (x, prefix = "job-") => `<article class="job" id="${prefix}${esc(x.job.job_id)}" aria-busy="${x.state === "busy"}">${scoreBlock(x)}<div>${cardBody(x)}</div></article>`;

  function renderCard(x) {
    const el = document.getElementById(`job-${x.job.job_id}`);
    if (el) el.outerHTML = cardHtml(x); else renderList();
  }

  function sorted() {
    const rank = (x) => (x.state === "done" ? x.r.score : -1);
    return [...results].sort((a, b) => (sortBy === "score" ? rank(b) - rank(a) || b.job.created_at - a.job.created_at : b.job.created_at - a.job.created_at));
  }

  function renderList() {
    const banner = sampleMode ? `<p class="banner">Sample: 7 real product ads from the demo, labelled earlier by Cohere. Search above to read today’s ads.</p>` : "";
    $("list").innerHTML = banner + sorted().map((x) => cardHtml(x)).join("");
  }

  function renderSummary() {
    const isSample = sampleMode;
    const el = $("summary");
    if (!results.length) { el.hidden = true; el.innerHTML = ""; return; }
    const count = { clear: 0, "some details": 0, vague: 0 };
    let labelled = 0;
    for (const x of results) if (x.state === "done") { count[x.r.label]++; labelled++; }
    const n = results.length;
    const field = isSample ? "product management" : $("field").value.trim();
    const where = isSample ? "Germany and remote" : $("country").value === "any" ? "any country" : core.COUNTRIES[$("country").value].name + ($("remote").checked ? " or remote" : "");
    const seg = (k) => (count[k] ? `<i class="c-${CLS[k]}" style="width:${(count[k] / n) * 100}%"></i>` : "");
    const sub = labelled === n
      ? `${count.clear} clear · ${count["some details"]} with some details · ${count.vague} vague`
      : results.some((x) => x.state === "none") ? "Not labelled yet: add an AI key to read them." : `${labelled} of ${n} labelled so far`;
    const unlabelled = results.filter((x) => x.state === "none").length;
    el.hidden = false;
    if (unlabelled === n) {
      el.innerHTML = `<div><h2>${n} ${esc(field.toLowerCase())} job${n > 1 ? "s" : ""} · ${esc(where)}</h2><p class="sub">Found. Now let an AI read them.</p></div>
        <div class="keycta"><p><b>Add a free AI key to label these ads.</b> A Cohere trial key takes two minutes and costs nothing. Your key stays in your browser.</p>
        <div class="tools"><button class="btn primary" type="button" data-act="key">Add AI key</button><button class="btn ghost small" type="button" data-act="sample">See sample results</button></div></div>`;
      return;
    }
    el.innerHTML = `<div><h2>${n} ${esc(field.toLowerCase())} job${n > 1 ? "s" : ""} · ${esc(where)}</h2><p class="sub">${esc(sub)}</p></div>
      <div class="tools">
        <label class="sr" for="sort">Sort</label>
        <select id="sort"><option value="score"${sortBy === "score" ? " selected" : ""}>Most specific first</option><option value="date"${sortBy === "date" ? " selected" : ""}>Newest first</option></select>
        <button class="btn ghost small" type="button" data-act="csv"${labelled ? "" : " disabled"}>Copy as CSV</button>
      </div>
      <div class="dist" aria-hidden="true">${seg("clear")}${seg("some details")}${seg("vague")}</div>
      <div class="legend"><span><i class="sw c-clear"></i><b>${count.clear}</b> clear</span><span><i class="sw c-some"></i><b>${count["some details"]}</b> some details</span><span><i class="sw c-vague"></i><b>${count.vague}</b> vague</span>${calibrated() || isSample ? "" : "<span>GPT-5.5 scores run higher than the thresholds assume</span>"}</div>`;
  }

  function renderEmpty(field, country) {
    const where = country === "any" ? "" : ` in ${core.COUNTRIES[country].name}`;
    $("summary").hidden = true;
    $("list").innerHTML = `<div class="empty"><h3>No current ${esc(field)} ads${esc(where)}</h3>
      <p>We checked the newest ${MAX_PAGES * 300} ads on Arbeitnow. Try another country, allow remote jobs, or add more job titles above. Arbeitnow is strongest in Germany, the UK, France, Switzerland and the Netherlands.</p></div>`;
  }

  // ------------------------------------------------------------------ titles (chips)
  function setTitles(list, from = titlesFrom) {
    titlesFrom = from.toLowerCase().trim();
    titles = [...new Set(list.map((t) => t.toLowerCase().trim()).filter(Boolean))];
    const shown = chipsOpen ? titles : titles.slice(0, 6);
    $("chips").innerHTML = shown.map((t) => `<li>${esc(t)}<button type="button" data-act="rm" data-t="${esc(t)}" aria-label="Remove ${esc(t)}">×</button></li>`).join("") +
      (titles.length > 6 ? `<li class="more"><button type="button" data-act="chips" aria-expanded="${chipsOpen}">${chipsOpen ? "show fewer" : `+ ${titles.length - 6} more`}</button></li>` : "");
    $("titles").hidden = !titles.length;
  }

  async function suggestTitles() {
    const field = $("field").value.trim();
    if (!field) { $("field").focus(); return; }
    if (!getKey()) { openKey(); return; }
    const btn = $("suggest");
    btn.disabled = true; btn.textContent = "Asking the AI…";
    try {
      const text = await callAI([{ role: "system", content: core.SYNONYM_PROMPT }, { role: "user", content: `Job field: ${field}` }]);
      setTitles([...titles, ...core.cleanTitles(text)]);
    } catch (e) {
      status(e.message, null, false, true);
    } finally {
      btn.disabled = false; btn.textContent = "Suggest more with AI";
    }
  }

  // ------------------------------------------------------------------ key panel
  function keyStatus() {
    const k = getKey();
    $("key-open").textContent = k
      ? `AI key: ${provider() === "cohere" ? "Cohere" : "OpenRouter"} ✓ · change`
      : "Add an AI key to label the ads (free)";
  }
  function syncKeyForm() {
    const p = provider();
    $("model-row").hidden = p !== "openrouter";
    $("key-label").textContent = p === "cohere" ? "Cohere API key" : "OpenRouter API key";
    $("key").value = getKey(p);
    $("remember").checked = Boolean(store.get(keyName(p)));
    $("key-help").innerHTML = p === "cohere"
      ? 'Get a free trial key at <a href="https://dashboard.cohere.com/api-keys" target="_blank" rel="noopener">dashboard.cohere.com</a> (sign up, then “API keys”). Trial keys allow about 20 ads a minute.'
      : 'Create a key at <a href="https://openrouter.ai/keys" target="_blank" rel="noopener">openrouter.ai/keys</a>. Command A costs about 1 to 2 cents per ad.';
  }
  function openKey() {
    $("keybox").hidden = false;
    syncKeyForm();
    $("keybox").scrollIntoView({ behavior: "smooth", block: "nearest" });
    $("key").focus();
  }
  function saveKey(ev) {
    ev.preventDefault();
    const p = provider(), k = $("key").value.trim();
    store.del(keyName(p)); store.del(keyName(p), sessionStorage);
    if (k) store.set(keyName(p), k, $("remember").checked ? localStorage : sessionStorage);
    savePrefs(); keyStatus();
    $("keybox").hidden = true;
    if (k && results.some((x) => x.state === "none" || x.state === "err")) {
      for (const x of results) if (x.state === "none" || x.state === "err") x.state = "wait";
      renderList(); renderSummary();
      const ctl = new AbortController(); run = ctl;
      labelAll(ctl.signal).catch((e) => e.name !== "AbortError" && status(e.message, null, false, true)).finally(() => { if (run === ctl) run = null; });
    }
  }

  // ------------------------------------------------------------------ sample and example
  async function showSample() {
    await ready;
    if (!sample.length) return;
    run?.abort();
    results = sample.map((s) => ({ job: s, state: "done", r: s, model: s.model }));
    sampleMode = true;
    renderSummary();
    renderList();
    status(null);
    $("results").scrollIntoView({ behavior: "smooth" });
  }

  function csv() {
    const rows = [["label", "score", "specific", "generic", "company", "title", "location", "url", "salary", "remote", "telling_sentence_1", "summary"]];
    for (const x of sorted()) {
      if (x.state !== "done") continue;
      const f = x.r.answer.facts;
      rows.push([x.r.label, x.r.score, x.r.specific, x.r.generic, x.job.company, x.job.title, x.job.location, x.job.url,
        f.salary || "", f.remote_policy.value, x.r.units[(x.r.answer.telling_sentences[0] || 0) - 1] || "", x.r.answer.summary]);
    }
    return rows.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
  }

  // ------------------------------------------------------------------ events
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("[data-act]");
    if (!b) return;
    const act = b.dataset.act;
    if (act === "cancel") { run?.abort(); run = null; $("go").disabled = false; status("Stopped."); for (const x of results) if (x.state === "wait" || x.state === "busy") { x.state = "err"; x.error = "Stopped before this ad was read."; } renderList(); renderSummary(); }
    if (act === "key") openKey();
    if (act === "sample") showSample();
    if (act === "chips") { chipsOpen = !chipsOpen; setTitles(titles); }
    if (act === "rm") setTitles(titles.filter((t) => t !== b.dataset.t));
    if (act === "retry") {
      const x = results.find((y) => y.job.job_id === b.dataset.id);
      if (!x) return;
      const ctl = new AbortController();
      x.state = "wait"; renderCard(x);
      labelAll(ctl.signal).catch((e) => e.name !== "AbortError" && status(e.message, null, false, true));
    }
    if (act === "csv") {
      try { await navigator.clipboard.writeText(csv()); b.textContent = "Copied ✓"; } catch { b.textContent = "Copy failed"; }
      setTimeout(() => { b.textContent = "Copy as CSV"; }, 2000);
    }
  });
  document.addEventListener("change", (ev) => {
    if (ev.target.id === "sort") { sortBy = ev.target.value; renderList(); }
    if (ev.target.name === "provider") { syncKeyForm(); keyStatus(); savePrefs(); }
    if (ev.target.id === "model" || ev.target.id === "country" || ev.target.id === "remote") savePrefs();
  });
  $("search").addEventListener("submit", search);
  $("field").addEventListener("change", () => setTitles(core.titlesFor($("field").value), $("field").value));
  $("field").addEventListener("input", () => {
    const f = core.FIELDS.find((x) => x.name.toLowerCase() === $("field").value.trim().toLowerCase());
    if (f) setTitles(core.titlesFor(f.name), f.name);
  });
  $("add-title").addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const t = ev.target.value.trim();
    if (t) setTitles([...titles, t]);
    ev.target.value = "";
  });
  $("suggest").addEventListener("click", suggestTitles);
  $("key-open").addEventListener("click", () => ($("keybox").hidden ? openKey() : ($("keybox").hidden = true)));
  $("keyform").addEventListener("submit", saveKey);
  $("forget").addEventListener("click", () => {
    const p = provider();
    store.del(keyName(p)); store.del(keyName(p), sessionStorage);
    $("key").value = ""; $("remember").checked = false; keyStatus();
  });
  $("sample").addEventListener("click", showSample);

  // ------------------------------------------------------------------ start
  async function start() {
    $("field-list").innerHTML = core.FIELDS.map((f) => `<option value="${esc(f.name)}">`).join("");
    $("country").innerHTML = `<option value="any">Any country</option>` +
      Object.entries(core.COUNTRIES).map(([k, c]) => `<option value="${k}">${esc(c.name)}</option>`).join("");
    $("field").value = prefs.field || "Product management";
    $("country").value = prefs.country && (prefs.country === "any" || core.COUNTRIES[prefs.country]) ? prefs.country : "de";
    $("remote").checked = prefs.remote ?? true;
    if (prefs.provider) document.querySelector(`input[name="provider"][value="${prefs.provider === "openrouter" ? "openrouter" : "cohere"}"]`).checked = true;
    if (prefs.model) $("model").value = prefs.model;
    setTitles(core.titlesFor($("field").value), $("field").value);
    keyStatus();
    try {
      [cfg, sample] = await Promise.all([fetch("data/prompt.json").then((r) => r.json()), fetch("data/demo.json").then((r) => r.json())]);
    } catch {
      status("The page could not load its rules. Reload to try again.", null, false, true);
      $("go").disabled = true;
      return;
    }
    const ex = sample.find((s) => s.company === "Bowatt") || sample[0];
    $("example").innerHTML = cardHtml({ job: ex, state: "done", r: ex, model: ex.model }, "example-");
  }
  const ready = start();
}
