# Job Bland-o-Meter

**Fetches job postings, finds the ones that say something concrete, and puts them in a Google Sheet as `read / skim / skip`.**

Most job postings are boilerplate: "fast-paced environment", "passion for innovation", "competitive salary". This tool reads each posting first, quotes the concrete facts (salary, reporting line, hiring process, tools, years of experience…) and the boilerplate phrases, and scores how specific the posting is. Every quote is checked word for word against the original posting, so the tool can't invent a salary.

It builds on my Week 2 Day 5 project *Bland-o-Meter* (blandness as something you can measure, based on Adam Mastroianni's *The Decline of Deviance*).

```
Arbeitnow API  →  validate  →  LLM: extract facts + boilerplate  →  validate + score  →  Google Sheets
```

> **Status: Day 1 of 5.** Contracts and design are done, and the code starts on Day 2. Setup and run instructions will be filled in as the code is written.

## Documents

| File | What it contains |
|---|---|
| [contracts.md](contracts.md) | Input, LLM and output contracts, with error codes and examples |
| [agents.md](agents.md) | Instructions for the coding agent: scope, rules, definition of done |
| [docs/system-flow.md](docs/system-flow.md) | Flow diagram and trust boundaries |
| [docs/success-criteria.md](docs/success-criteria.md) | Measurable success criteria and scope limits |
| [examples/](examples/) | Valid and invalid input, expected LLM response, expected sheet row |

## Setup (Day 2)

Needs Python 3.11+, an OpenAI API key, and a Google Cloud service account with the Sheets API enabled. Step-by-step instructions follow on Day 2.

## Data source

Job data comes from the free public [Arbeitnow Job Board API](https://www.arbeitnow.com/blog/job-board-api). Each row in the sheet links back to the original posting on Arbeitnow.
