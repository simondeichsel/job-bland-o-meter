// Run from the project folder:  node --test web/tests/core.test.mjs
// Checks the JavaScript port against results the Python pipeline produced (web/tests/fixtures.json,
// written by python -m web.tools.export_from_python). No network.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as core from "../core.js";

const here = new URL(".", import.meta.url);
const cfg = JSON.parse(readFileSync(new URL("../data/prompt.json", here), "utf8"));
const fixtures = JSON.parse(readFileSync(new URL("fixtures.json", here), "utf8"));

for (const fx of fixtures) {
  const id = fx.expected.job_id.slice(0, 40);

  test(`same text as Python: ${id}`, () => {
    assert.equal(core.htmlToText(fx.raw.description), fx.description_text);
  });

  test(`same sentences and user message as Python: ${id}`, () => {
    const job = core.toJob(fx.raw);
    assert.deepEqual(core.splitUnits(job.description_text, cfg), fx.expected.units);
    assert.equal(core.buildMessages(job, cfg)[1].content, fx.user_message);
    assert.equal(core.buildMessages(job, cfg)[0].content, cfg.system_prompt);
  });

  test(`same checked answer, score and label as Python: ${id}`, () => {
    const r = core.scorePosting(core.toJob(fx.raw), fx.raw_answer, cfg);
    assert.deepEqual(r.answer, fx.expected.answer);
    assert.equal(r.warnings, fx.expected.warnings);
    assert.equal(r.score, fx.expected.score);
    assert.equal(r.label, fx.expected.label);
  });
}

test("Python rounding: halves go to the even number", () => {
  // 5 / (5 + 2 + 5) * 100 = 41.67; 1 / (1 + 2 + 5) = 12.5 -> 12 in Python, not 13
  assert.equal(core.scoreFor(1, 2, cfg), 12);
  assert.equal(core.labelFor(35, cfg), "clear");
  assert.equal(core.labelFor(34, cfg), "some details");
  assert.equal(core.labelFor(24, cfg), "vague");
});

test("unusable answers are refused, one bad fact is only dropped", () => {
  const job = core.toJob(fixtures[0].raw);
  assert.throws(() => core.scorePosting(job, "not json", cfg), { code: "LLM_INVALID_JSON" });
  assert.throws(() => core.scorePosting(job, "{}", cfg), { code: "LLM_MISSING_FIELD" });
  const good = JSON.parse(fixtures[0].raw_answer);
  good.facts.salary = "€50,000 marketing budget per year";
  const r = core.scorePosting(job, JSON.stringify(good), cfg);
  assert.equal(r.answer.facts.salary, null);
  good.facts.team_or_reporting_line = "Reporting to the Queen of England";
  assert.equal(core.scorePosting(job, JSON.stringify(good), cfg).answer.facts.team_or_reporting_line, null);
});

test("titles: synonyms, 'of' and separators, no student roles", () => {
  const m = core.titleMatcher(core.titlesFor("product management"));
  assert.ok(m("Senior Product Manager (m/f/d)"));
  assert.ok(m("VP of Product"));
  assert.ok(m("Produktmanagerin Digital"));
  assert.ok(!m("Production Engineer"));
  assert.ok(core.isStudentRole("Werkstudent Produktmanagement"));
  assert.ok(!core.isStudentRole("Internal Tools Product Manager"));
  assert.equal(core.fieldFor("UX design").id, "design");
  assert.equal(core.fieldFor("data science").id, "data");
  assert.equal(core.fieldFor("Vertrieb").id, "sales");
  assert.deepEqual(core.titlesFor("beekeeping"), ["beekeeping"]);
});

test("places: country words, remote and negated remote", () => {
  assert.ok(core.inCountry({ location: "Munich, Bayern" }, "de"));
  assert.ok(core.inCountry({ location: "Altendorf, Schwyz, Schweiz" }, "ch"));
  assert.ok(core.inCountry({ location: "De Lier, Zuid-Holland, Netherlands" }, "nl"));
  assert.ok(!core.inCountry({ location: "London" }, "de"));
  assert.ok(core.placeMatches({ location: "London", remote: true }, "de", true));
  assert.ok(!core.placeMatches({ location: "London", remote: true }, "de", false));
  assert.ok(!core.isRemote({ location: "Berlin", title: "PM (no remote)" }));
  assert.ok(core.inCountry({ location: "anywhere" }, "any"));
});

test("synonym answers are cleaned", () => {
  assert.deepEqual(core.cleanTitles('{"titles": ["Product Manager", "product manager", "a very long title with many words"]}'), ["product manager"]);
  assert.throws(() => core.cleanTitles('{"x": 1}'), { code: "LLM_MISSING_FIELD" });
});
