# Website

A static page that runs the Job Bland-o-Meter in the browser: **https://simondeichsel.github.io/job-bland-o-meter/**

Type a job field and a country. The page reads the newest ads from the Arbeitnow job board, keeps the first 10 whose
title matches the field or one of its synonyms, and asks an AI to tag every sentence. Code checks the answer and
scores it exactly like the Python tool.

## How it is built

| File | What it does |
|---|---|
| `index.html`, `style.css` | The page |
| `app.js` | Search, AI calls, cards, key settings |
| `core.js` | The rules, ported from `src/`: HTML to text, sentences, answer checks, score, label, title and place filters, synonyms. No DOM, no network |
| `data/prompt.json` | The system prompt and scoring constants, **exported from `src/`** (never edited by hand) |
| `data/demo.json` | The 7 demo ads, scored by the Python pipeline from the recorded Cohere answers |
| `tests/` | `node --test web/tests/core.test.mjs`: the JavaScript rules must give the same text, sentences, checked answer, score and label as Python |
| `tools/export_from_python.py` | Writes the three JSON files from `src/` |

There is no server. The visitor's browser calls Arbeitnow and the AI provider directly (all three allow it).
The visitor brings their own key (Cohere free trial, or OpenRouter); it is kept in the browser's session storage, or in
local storage if they tick "Remember". Answers are cached in local storage per ad and model, so a repeat search costs nothing.

Differences from the Python tool:
- **Synonyms.** The field is expanded to job titles from a built-in list (11 fields, English and German), and the visitor can edit them or ask the AI for more (one extra, separate prompt: `SYNONYM_PROMPT` in `core.js`).
- **Countries.** 13 countries plus "any", detected from the location text (Germany uses the same word list as `src/locations.py`).
- **No Google Sheet.** The result is shown on the page and can be copied as CSV.

## Change it

```bash
python -m web.tools.export_from_python   # after any change to the prompt or scoring in src/
node --test web/tests/core.test.mjs                   # must pass
cd web && python3 -m http.server 8765    # then open http://127.0.0.1:8765
```

A push to `main` that touches `web/` runs the tests and publishes the site (`.github/workflows/pages.yml`).
