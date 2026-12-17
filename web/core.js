// Pure rules of the Job Bland-o-Meter, ported from the Python pipeline in src/.
// No DOM and no network here, so web/tests/core.test.mjs can check them in Node against the Python results.
// Python stays the source of truth: the prompt and the constants come from web/data/prompt.json.

// ---------------------------------------------------------------------------------------------- text
// src/input_validation.py html_to_text: Arbeitnow sends escaped HTML. BeautifulSoup's get_text(" ") puts a space
// at every tag boundary and the code puts a line break around block tags.

const BLOCK_TAGS = new Set(["p", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "div", "tr", "ul", "ol", "blockquote"]);
const NAMED = {
  amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", euro: "€", pound: "£", copy: "©", reg: "®",
  ndash: "–", mdash: "—", hellip: "…", lsquo: "‘", rsquo: "’", ldquo: "“", rdquo: "”", bdquo: "„", sbquo: "‚",
  bull: "•", middot: "·", trade: "™", deg: "°", times: "×", shy: "­",
  auml: "ä", ouml: "ö", uuml: "ü", Auml: "Ä", Ouml: "Ö", Uuml: "Ü", szlig: "ß",
  eacute: "é", egrave: "è", ecirc: "ê", Eacute: "É", agrave: "à", aacute: "á", acirc: "â", ccedil: "ç",
  iacute: "í", oacute: "ó", ocirc: "ô", uacute: "ú", ntilde: "ñ", oslash: "ø", aring: "å", aelig: "æ",
};

export function decodeEntities(s) {
  return s.replace(/&(#x[0-9a-f]+|#\d+|[a-z][a-z0-9]*);/gi, (m, e) => {
    if (e[0] === "#") {
      const code = e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return Number.isFinite(code) && code > 0 && code < 0x110000 ? String.fromCodePoint(code) : m;
    }
    return NAMED[e] ?? m;
  });
}

export function htmlToText(rawHtml, decode = decodeEntities) {
  let s = decode(rawHtml || "");
  s = s.replace(/<!--[\s\S]*?-->/g, " ");
  s = s.replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1\s*>/gi, " ");
  s = s.replace(/<\/?([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>/g, (_, tag) => (BLOCK_TAGS.has(tag.toLowerCase()) ? " \n " : " "));
  s = decode(s);
  return s
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean)
    .join("\n");
}

// src/sentences.py: units are lines, long lines split at sentence ends; only at whitespace, so every unit is verbatim.
const BOUNDARY = /(?<=[.!?])\s+(?=[A-ZÄÖÜ0-9•\-–])/;
const cp = (s) => Array.from(s); // Python counts code points, JavaScript UTF-16 units

export function splitUnits(text, cfg) {
  const cut = cp(text || "").slice(0, cfg.max_description_chars).join("");
  const units = [];
  for (const line of cut.split("\n")) for (const u of line.split(BOUNDARY)) units.push(u.trim());
  return units.filter((u) => cp(u).length >= cfg.min_unit_chars).slice(0, cfg.max_units);
}

export const numbered = (units) => units.map((u, i) => `[${i + 1}] ${u}`).join("\n");

// src/llm_transform.py build_messages
export function buildMessages(job, cfg) {
  const units = splitUnits(job.description_text, cfg);
  const user = `Title: ${job.title}\nCompany: ${job.company}\n\n<posting>\n${numbered(units)}\n</posting>`;
  return [{ role: "system", content: cfg.system_prompt }, { role: "user", content: user }];
}

// ---------------------------------------------------------------------------------------------- answer checks
// src/llm_validation.py. Level 1 (unusable answer) throws LLMError; level 2 drops one fact and keeps the posting.

export class LLMError extends Error {
  constructor(code, message, field = null) {
    super(field ? `${field}: ${message}` : message);
    this.code = code;
    this.field = field;
  }
}

const W = "[\\p{L}\\p{N}_]"; // Python's \w with Unicode
const SINGLE_FACTS = ["salary", "team_or_reporting_line", "hiring_process", "experience_required", "language_requirements"];
const LIST_FACTS = { tools_and_tech: 10, measurable_responsibilities: 5 };
const FACT_KEYS = ["salary", "remote_policy", "team_or_reporting_line", "tools_and_tech", "measurable_responsibilities",
  "hiring_process", "experience_required", "language_requirements"];
const TOP_KEYS = ["facts", "sentence_tags", "telling_sentences", "summary"];
const TAGS = ["S", "G", "A"];
const REMOTE_VALUES = ["remote", "hybrid", "onsite", "not_stated"];
const PAY_WORDS = new RegExp(
  `(?<!${W})(salary|salaries|pay|paid|compensation|gross|base|ote|per (year|annum|month|hour)|p\\.\\s?a\\.?|annual|` +
  `gehalt|vergütung|verguetung|brutto|jährlich|jaehrlich|monatlich|pro (jahr|monat|stunde)|jahresgehalt|` +
  `salaire|rémunération|brut)(?!${W})`, "iu");
const NOT_PAY_WORDS = new RegExp(
  `(?<!${W})(funding|funded|investment|investors?|budget|revenue|turnover|valuation|raised?|` +
  `finanzierung|investition|umsatz)(?!${W})`, "iu");
const NUMBER = /\d+(?:[.,]\d+)*/g;
const CHAR_MAP = { "–": "-", "—": "-", "‑": "-", "‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"', " ": " " };

export const normalise = (t) => t.replace(/[–—‑‘’‚“”„ ]/g, (c) => CHAR_MAP[c]).replace(/\s+/g, " ").trim().toLowerCase();

export function parseJson(rawText) {
  let text = (rawText || "").trim();
  const fenced = text.match(/^```(?:json)?\s*([\s\S]*?)\s*```$/);
  if (fenced) text = fenced[1];
  let data;
  try { data = JSON.parse(text); } catch (e) { throw new LLMError("LLM_INVALID_JSON", `answer is not valid JSON (${e.message})`); }
  if (data === null || typeof data !== "object" || Array.isArray(data)) throw new LLMError("LLM_INVALID_JSON", "answer must be a JSON object");
  return data;
}

const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const strOrNull = (v) => v === null || typeof v === "string";

export function checkShape(d) {
  for (const k of TOP_KEYS) if (!(k in d)) throw new LLMError("LLM_MISSING_FIELD", "required key is missing", k);
  const f = d.facts;
  if (!isObj(f)) throw new LLMError("LLM_INVALID_VALUE", "must be an object", "facts");
  for (const k of FACT_KEYS) if (!(k in f)) throw new LLMError("LLM_MISSING_FIELD", "required key is missing", `facts.${k}`);
  for (const k of SINGLE_FACTS) if (!strOrNull(f[k])) throw new LLMError("LLM_INVALID_VALUE", "must be a string or null", `facts.${k}`);
  for (const k in LIST_FACTS) if (!Array.isArray(f[k])) throw new LLMError("LLM_INVALID_VALUE", "must be a list", `facts.${k}`);
  const r = f.remote_policy;
  if (!isObj(r) || !("value" in r)) throw new LLMError("LLM_INVALID_VALUE", "must be an object with 'value' and 'quote'", "facts.remote_policy");
  if (!REMOTE_VALUES.includes(r.value)) throw new LLMError("LLM_INVALID_VALUE", `must be one of ${REMOTE_VALUES.join(", ")}`, "facts.remote_policy.value");
  if (r.quote !== undefined && !strOrNull(r.quote)) throw new LLMError("LLM_INVALID_VALUE", "must be a string or null", "facts.remote_policy.quote");
  if (!isObj(d.sentence_tags)) throw new LLMError("LLM_INVALID_VALUE", 'must be an object like {"1": "S", "2": "G"}', "sentence_tags");
  if (!Array.isArray(d.telling_sentences)) throw new LLMError("LLM_INVALID_VALUE", "must be a list of sentence numbers", "telling_sentences");
  if (typeof d.summary !== "string") throw new LLMError("LLM_INVALID_VALUE", "must be a string", "summary");
}

export function checkTagCoverage(d, n) {
  let valid = 0;
  for (let i = 1; i <= n; i++) if (TAGS.includes(d.sentence_tags[String(i)])) valid++;
  if (n && valid < 0.5 * n) throw new LLMError("LLM_INVALID_VALUE", `only ${valid} of ${n} sentences have a valid tag (S, G or A); tag every sentence`, "sentence_tags");
}

function salaryProblem(q) {
  const hasNumber = /\d/.test(q), hasPay = PAY_WORDS.test(q);
  if (hasNumber && hasPay) {
    const other = q.match(NOT_PAY_WORDS);
    return other ? `the number may not be pay: the quote mentions '${other[0]}'` : null;
  }
  return "a salary quote needs a number and a pay word";
}

export function cleanAnswer(d, n, descriptionText) {
  const source = normalise(descriptionText);
  const warnings = [];
  const drop = (code, field, value, reason) => warnings.push({ code, field, value, reason });
  const keepQuote = (field, quote) => {
    if (typeof quote !== "string") { drop("LLM_FACT_MISMATCH", field, quote, "not a string"); return null; }
    const q = normalise(quote), len = cp(q).length;
    if (len < 3 || len > 200) { drop("LLM_FACT_MISMATCH", field, quote, `quote must be 3 to 200 characters, has ${len}`); return null; }
    if (!source.includes(q)) { drop("LLM_QUOTE_NOT_IN_SOURCE", field, quote, "quote does not occur in the posting"); return null; }
    return quote.trim();
  };

  const f = d.facts, facts = {};
  for (const k of SINGLE_FACTS) facts[k] = f[k] === null || !f[k].trim() ? null : keepQuote(`facts.${k}`, f[k]);
  if (facts.salary !== null) {
    const reason = salaryProblem(facts.salary);
    if (reason) { drop("LLM_FACT_MISMATCH", "facts.salary", facts.salary, reason); facts.salary = null; }
  }
  for (const [k, limit] of Object.entries(LIST_FACTS)) {
    let kept = [...new Set(f[k].map((item, i) => keepQuote(`facts.${k}[${i}]`, item)).filter((q) => q !== null))];
    if (kept.length > limit) { drop("LLM_FACT_MISMATCH", `facts.${k}`, kept.slice(limit), `more than ${limit} items`); kept = kept.slice(0, limit); }
    facts[k] = kept;
  }
  const r = f.remote_policy, quote = r.quote ?? null;
  if (r.value === "not_stated") facts.remote_policy = { value: "not_stated", quote: null };
  else if (quote === null || !String(quote).trim()) {
    drop("LLM_FACT_MISMATCH", "facts.remote_policy", r.value, "a remote policy other than not_stated needs a quote");
    facts.remote_policy = { value: "not_stated", quote: null };
  } else {
    const kq = keepQuote("facts.remote_policy.quote", quote);
    facts.remote_policy = kq ? { value: r.value, quote: kq } : { value: "not_stated", quote: null };
  }

  const tags = [];
  for (let i = 1; i <= n; i++) {
    const t = d.sentence_tags[String(i)];
    if (!TAGS.includes(t)) drop("LLM_FACT_MISMATCH", "sentence_tags", i, "missing or unknown tag; counted as generic (G)");
    tags.push(TAGS.includes(t) ? t : "G");
  }
  const unknown = Object.keys(d.sentence_tags).filter((k) => !(/^\d+$/.test(k) && +k >= 1 && +k <= n && String(+k) === k));
  if (unknown.length) drop("LLM_FACT_MISMATCH", "sentence_tags", unknown, "no sentence with this number; ignored");

  let telling = [];
  for (let item of d.telling_sentences) {
    if (typeof item === "string" && /^\s*\d+\s*$/.test(item)) item = parseInt(item, 10);
    const ok = Number.isInteger(item) && item >= 1 && item <= n && tags[item - 1] === "S";
    if (!ok) drop("LLM_FACT_MISMATCH", "telling_sentences", item, "not the number of a sentence tagged S");
    else if (!telling.includes(item)) telling.push(item);
  }
  if (telling.length > 3) { drop("LLM_FACT_MISMATCH", "telling_sentences", telling.slice(3), "more than 3 items"); telling = telling.slice(0, 3); }

  let summary = d.summary.split(/\s+/).filter(Boolean).join(" ");
  const words = summary ? summary.split(" ").length : 0;
  const unknownNumbers = (summary.match(NUMBER) || []).filter((x) => !source.includes(normalise(x)));
  if (summary && (words < 8 || words > 30)) { drop("LLM_FACT_MISMATCH", "summary", summary, "must have 8 to 30 words"); summary = ""; }
  else if (unknownNumbers.length) { drop("LLM_FACT_MISMATCH", "summary", summary, "numbers not in the posting"); summary = ""; }

  return { answer: { facts, sentence_tags: tags, telling_sentences: telling, summary }, warnings };
}

export function checkAnswer(rawText, descriptionText, cfg) {
  const d = parseJson(rawText);
  checkShape(d);
  const n = splitUnits(descriptionText, cfg).length;
  checkTagCoverage(d, n);
  return cleanAnswer(d, n, descriptionText);
}

// ---------------------------------------------------------------------------------------------- score (src/scoring.py)

export const countTags = (tags) => [tags.filter((t) => t === "S").length, tags.filter((t) => t === "G").length];

function roundHalfEven(x) { // Python's round()
  const f = Math.floor(x), diff = x - f;
  if (Math.abs(diff - 0.5) < 1e-9) return f % 2 === 0 ? f : f + 1;
  return Math.round(x);
}

export const scoreFor = (s, g, cfg) => roundHalfEven((100 * s) / (s + g + cfg.short_posting_prior));
export const labelFor = (score, cfg) => (score >= cfg.clear_min_score ? "clear" : score >= cfg.some_min_score ? "some details" : "vague");

// ---------------------------------------------------------------------------------------------- titles (src/source_client.py)

const STUDENT = new RegExp(`(?<!${W})(werkstudent${W}*|praktik${W}*|intern|internship|trainee|stagiaire|stage|working student)(?!${W})`, "iu");
export const isStudentRole = (title) => STUDENT.test(title || "");

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");
// Words in order; between them any separator and an optional "of": "vp product" matches "VP of Product".
const keywordRegex = (k) => k.split(/\s+/).filter((p) => p && p !== "of").map(esc).join("[^\\p{L}\\p{N}_]+(?:of[^\\p{L}\\p{N}_]+)?");

export function titleMatcher(keywords) {
  const words = keywords.map((k) => k.trim().toLowerCase()).filter(Boolean);
  if (!words.length) return () => false;
  const re = new RegExp(`(?<!${W})(${words.map(keywordRegex).join("|")})(?!${W})`, "iu");
  return (title) => re.test(title || "");
}

// ---------------------------------------------------------------------------------------------- places (src/locations.py, extended)

const GERMANY = [
  "germany", "deutschland", "german",
  "baden-württemberg", "baden-wurttemberg", "bavaria", "bayern", "berlin", "brandenburg", "bremen", "hamburg",
  "hesse", "hessen", "lower saxony", "niedersachsen", "mecklenburg-vorpommern", "mecklenburg-western pomerania",
  "north rhine-westphalia", "nordrhein-westfalen", "nrw", "rhineland-palatinate", "rheinland-pfalz", "saarland",
  "saxony", "sachsen", "saxony-anhalt", "sachsen-anhalt", "schleswig-holstein", "thuringia", "thüringen",
  "munich", "münchen", "muenchen", "cologne", "köln", "koeln", "frankfurt", "stuttgart", "düsseldorf", "duesseldorf",
  "dortmund", "essen", "leipzig", "dresden", "hanover", "hannover", "nuremberg", "nürnberg", "nuernberg", "duisburg",
  "bochum", "wuppertal", "bielefeld", "bonn", "münster", "muenster", "karlsruhe", "mannheim", "augsburg", "wiesbaden",
  "aachen", "kiel", "freiburg", "mainz", "heidelberg", "darmstadt", "potsdam", "regensburg", "ingolstadt", "ulm",
  "erlangen", "wolfsburg", "braunschweig", "magdeburg", "rostock", "lübeck", "luebeck", "kassel", "saarbrücken",
  "jena", "würzburg", "wuerzburg", "osnabrück", "oldenburg", "göttingen", "heilbronn", "walldorf",
];

export const COUNTRIES = {
  de: { name: "Germany", words: GERMANY },
  at: { name: "Austria", words: ["austria", "österreich", "oesterreich", "vienna", "wien", "graz", "linz", "salzburg", "innsbruck", "klagenfurt"] },
  ch: { name: "Switzerland", words: ["switzerland", "schweiz", "suisse", "svizzera", "zürich", "zurich", "geneva", "genève", "geneve", "basel", "bern", "lausanne", "lucerne", "luzern", "zug", "st. gallen", "winterthur", "lugano"] },
  nl: { name: "Netherlands", words: ["netherlands", "nederland", "holland", "noord-holland", "zuid-holland", "amsterdam", "rotterdam", "the hague", "den haag", "utrecht", "eindhoven", "groningen", "delft", "leiden", "haarlem"] },
  uk: { name: "United Kingdom", words: ["united kingdom", "uk", "england", "scotland", "wales", "great britain", "london", "manchester", "birmingham", "edinburgh", "glasgow", "bristol", "leeds", "liverpool", "cambridge", "oxford", "belfast", "cardiff", "newcastle", "sheffield", "nottingham", "reading", "brighton"] },
  fr: { name: "France", words: ["france", "île-de-france", "ile-de-france", "hauts-de-france", "paris", "lyon", "marseille", "toulouse", "nice", "nantes", "lille", "bordeaux", "strasbourg", "montpellier", "rennes", "grenoble"] },
  es: { name: "Spain", words: ["spain", "españa", "espana", "madrid", "barcelona", "valencia", "seville", "sevilla", "málaga", "malaga", "bilbao"] },
  it: { name: "Italy", words: ["italy", "italia", "milan", "milano", "rome", "roma", "turin", "torino", "florence", "firenze", "bologna", "naples", "napoli"] },
  be: { name: "Belgium", words: ["belgium", "belgique", "belgië", "belgie", "brussels", "bruxelles", "brussel", "antwerp", "antwerpen", "ghent", "gent", "liège", "liege", "leuven"] },
  pl: { name: "Poland", words: ["poland", "polska", "warsaw", "warszawa", "kraków", "krakow", "wrocław", "wroclaw", "gdańsk", "gdansk", "poznań", "poznan", "łódź", "lodz"] },
  ie: { name: "Ireland", words: ["ireland", "dublin", "cork", "galway", "limerick"] },
  pt: { name: "Portugal", words: ["portugal", "lisbon", "lisboa", "porto"] },
  se: { name: "Sweden", words: ["sweden", "sverige", "stockholm", "gothenburg", "göteborg", "malmö", "malmo"] },
  dk: { name: "Denmark", words: ["denmark", "danmark", "copenhagen", "københavn", "aarhus"] },
};

const wordRe = (words) => new RegExp(`(?<!${W})(${words.map(esc).join("|")})(?!${W})`, "iu");
const COUNTRY_RE = Object.fromEntries(Object.entries(COUNTRIES).map(([k, c]) => [k, wordRe(c.words)]));
const REMOTE_RE = wordRe(["remote", "homeoffice", "home office", "home-office", "work from home", "wfh"]);
const NEGATED_REMOTE = new RegExp(`(?<!${W})(?:no|not|non|kein|keine|nicht)[\\s-]+(?:fully\\s+|100\\s*%\\s*)?` + REMOTE_RE.source, "giu");

const mentionsRemote = (t) => REMOTE_RE.test((t || "").replace(NEGATED_REMOTE, ""));
export const isRemote = (job) => Boolean(job.remote) || mentionsRemote(job.location) || mentionsRemote(job.title);
export const inCountry = (job, code) => code === "any" || Boolean(COUNTRY_RE[code]?.test(job.location || ""));
export const placeMatches = (job, code, includeRemote) => inCountry(job, code) || (includeRemote && isRemote(job));

// ---------------------------------------------------------------------------------------------- fields and synonyms

export const FIELDS = [
  { id: "product", name: "Product management", triggers: ["product", "produkt", "pm", "cpo"], titles: [
    "product manager", "product owner", "product lead", "product leader", "product management", "group product manager",
    "head of product", "director of product", "product director", "vp product", "vice president product",
    "chief product officer", "cpo", "produktmanager", "produktmanagerin", "produktmanagement", "produktowner"] },
  { id: "software", name: "Software engineering", triggers: ["software", "developer", "engineer", "engineering", "entwickler", "programm", "coding", "backend", "frontend"], titles: [
    "software engineer", "software developer", "backend engineer", "backend developer", "frontend engineer",
    "frontend developer", "full stack", "fullstack", "web developer", "mobile developer", "ios developer",
    "android developer", "software architect", "softwareentwickler", "softwareentwicklerin", "entwickler"] },
  { id: "data", name: "Data and analytics", triggers: ["data", "analytics", "analyst", "daten", "machine", "ml", "ai", "bi"], titles: [
    "data scientist", "data analyst", "data engineer", "analytics engineer", "machine learning engineer", "ml engineer",
    "ai engineer", "business intelligence", "bi analyst", "datenanalyst", "data science"] },
  { id: "design", name: "UX and product design", triggers: ["design", "ux", "ui", "gestalt"], titles: [
    "ux designer", "ui designer", "ui/ux designer", "ux/ui designer", "product designer", "ux researcher",
    "interaction designer", "service designer", "visual designer", "design lead", "head of design"] },
  { id: "marketing", name: "Marketing", triggers: ["marketing", "growth", "seo", "brand", "content", "crm"], titles: [
    "marketing manager", "performance marketing", "growth marketing", "growth manager", "content marketing",
    "product marketing manager", "brand manager", "seo manager", "online marketing", "marketing lead",
    "head of marketing", "crm manager", "marketingmanager"] },
  { id: "sales", name: "Sales and business development", triggers: ["sales", "vertrieb", "business development", "account", "bizdev"], titles: [
    "account executive", "sales manager", "business development", "key account manager", "account manager",
    "sales representative", "sales lead", "head of sales", "vertriebsmitarbeiter", "vertriebsleiter", "vertrieb"] },
  { id: "project", name: "Project and program management", triggers: ["project", "projekt", "program", "programme", "scrum", "agile", "delivery"], titles: [
    "project manager", "projektmanager", "projektleiter", "program manager", "programme manager", "scrum master",
    "agile coach", "delivery manager", "pmo"] },
  { id: "people", name: "HR and recruiting", triggers: ["hr", "people", "recruit", "talent", "personal", "human"], titles: [
    "recruiter", "talent acquisition", "hr manager", "hr business partner", "people partner", "people operations",
    "hr generalist", "head of people", "personalreferent", "personalreferentin"] },
  { id: "finance", name: "Finance and controlling", triggers: ["finance", "financial", "accounting", "controlling", "buchhalt", "fp&a"], titles: [
    "financial analyst", "controller", "accountant", "finance manager", "fp&a", "head of finance", "cfo",
    "buchhalter", "buchhalterin", "controlling"] },
  { id: "customer", name: "Customer success and support", triggers: ["customer", "support", "success", "kunden", "service"], titles: [
    "customer success manager", "customer success", "customer support", "customer service", "support engineer",
    "technical support", "kundenservice", "kundenberater"] },
  { id: "devops", name: "DevOps and cloud", triggers: ["devops", "cloud", "sre", "infrastructure", "platform", "sysadmin"], titles: [
    "devops engineer", "site reliability engineer", "sre", "cloud engineer", "platform engineer",
    "infrastructure engineer", "systems administrator", "systemadministrator"] },
];

// Best built-in field for what the user typed, or null. A trigger must start one of the typed words.
export function fieldFor(input) {
  const typed = (input || "").toLowerCase().trim();
  if (!typed) return null;
  const words = typed.split(/[^\p{L}\p{N}&]+/u).filter(Boolean);
  let best = null, bestHits = 0;
  for (const f of FIELDS) {
    if (f.name.toLowerCase() === typed) return f;
    const hits = f.triggers.filter((t) => (t.includes(" ") ? typed.includes(t) : words.some((w) => w.startsWith(t)))).length
      + (f.titles.includes(typed) ? 2 : 0);
    if (hits > bestHits) { best = f; bestHits = hits; }
  }
  return best;
}

export function titlesFor(input) {
  const typed = (input || "").toLowerCase().trim();
  const f = fieldFor(typed);
  const list = f ? [...f.titles] : [];
  if (typed && !list.includes(typed) && !(f && f.name.toLowerCase() === typed)) list.unshift(typed);
  return [...new Set(list)];
}

// The one extra prompt of the website: turn a field into job titles. Its answer is shown and can be edited.
export const SYNONYM_PROMPT = `You suggest job titles for a job search. You return JSON only.
Given a job field, return {"titles": [...]} with 6 to 14 job titles that people in this field hold.
Rules: lower case; 1 to 4 words each; English first, then common German titles; no seniority words
(senior, junior, lead is allowed only as part of a real title); no company names; most common first.`;

export function cleanTitles(rawText) {
  const d = parseJson(rawText);
  if (!Array.isArray(d.titles)) throw new LLMError("LLM_MISSING_FIELD", "required key is missing", "titles");
  return [...new Set(d.titles.filter((t) => typeof t === "string").map((t) => t.toLowerCase().replace(/\s+/g, " ").trim())
    .filter((t) => t.length >= 2 && t.length <= 40 && t.split(" ").length <= 4))].slice(0, 14);
}

// ---------------------------------------------------------------------------------------------- one posting

// Arbeitnow record → the shape the rest uses, or null if it fails the input contract's main checks.
export function toJob(raw) {
  if (!raw || typeof raw !== "object") return null;
  for (const k of ["slug", "company_name", "title", "description", "url"]) if (typeof raw[k] !== "string" || !raw[k].trim()) return null;
  if (!Number.isInteger(raw.created_at) || !raw.url.startsWith("https://")) return null;
  const text = htmlToText(raw.description);
  if (cp(text).length < 300) return null;
  return {
    job_id: raw.slug.trim(), company: raw.company_name.trim(), title: raw.title.trim(), url: raw.url.trim(),
    created_at: raw.created_at, description_text: text, remote: Boolean(raw.remote), location: raw.location || "",
  };
}

// Full result for one posting from the raw LLM text. Throws LLMError for an unusable answer.
export function scorePosting(job, rawText, cfg) {
  const units = splitUnits(job.description_text, cfg);
  const { answer, warnings } = checkAnswer(rawText, job.description_text, cfg);
  const [s, g] = countTags(answer.sentence_tags);
  const score = scoreFor(s, g, cfg);
  return { units, answer, warnings: warnings.length, specific: s, generic: g, score, label: labelFor(score, cfg) };
}
