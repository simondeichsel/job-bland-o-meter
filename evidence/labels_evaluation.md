# Blind hand check: my labels vs. the tool

Run `2026-12-16T11-54-20-labels` · model `gpt-5.5` · 10 postings labelled by hand before seeing the tool's result.

| Criterion | Target | Result |
|---|---|---|
| S6 labels match my judgement | ≥ 7 of 10 | **1 of 10** (not met); within one step: 7 of 10 |
| S4 no invented salary | 0 | **0** (met) |
| salary stated but not found | – | 0 |

| Company | Title | Me | Tool (score) | Same? | Salary stated: me / tool |
|---|---|---|---|---|---|
| Nebius | Senior Technical Product Manager - Inference  | skim | read (50) | ❌ | no / no |
| Wemolo | Product Manager (all genders) - IoT Platform | skim | read (88) | ❌ | no / no |
| DeepJudge | In-House Product Manager | skip | read (50) | ❌ | no / no |
| Spread Group | Senior Product Manager (f/m/d) | skip | read (62) | ❌ | no / no |
| Alphapet Ventures GmbH | Senior Product Manager (m/f/d) | skip | read (75) | ❌ | no / no |
| Emma – The Sleep Company | Global Product Director | skim | read (75) | ❌ | no / no |
| Jobgether | AI Research Lab Co-Founder / Head of Product | skim | read (50) | ❌ | no / no |
| Taskray | Director of Product | read | read (88) | ✅ | yes / yes |
| Graswald | Head of Product | skim | read (62) | ❌ | no / no |
| Autarcenergy | Product Manager (Italy Market) | skim | read (75) | ❌ | no / no |

Confusion (me → tool): {('skim', 'read'): 6, ('skip', 'read'): 3, ('read', 'read'): 1}

## What this shows

- **Safety works:** no salary invented; the one stated salary (Taskray) was found.
- **Usefulness does not:** the tool is systematically too generous (every miss is "tool more positive than me").
- **Why:** tools (10/10), team (9/10), responsibilities (9/10) and experience (9/10) are found in almost every posting,
  so counting them gives 4+ facts almost automatically. Only salary (1/10) separated my single *read*.
- **Present is not specific:** real but weak quotes pass the word-for-word check, e.g. "tools" = "0-to-1", "go-to-market",
  "human oversight"; "experience" = "strong product instincts".
- **Boilerplate count gives no signal:** 5 of 5 for every posting (the model fills the list to the maximum).
- My notes judge the whole posting ("at least precise in what they want", "vague, but with a good reason").

Note: one Alphapet posting with the same text under another ID appeared in a run before I labelled, so that label is not fully blind.
