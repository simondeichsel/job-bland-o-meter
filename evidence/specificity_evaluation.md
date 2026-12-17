# Specificity check: my labels vs. the tool

Run `2026-12-17T09-27-35-labels` · model `openai/gpt-5.5` · labels made before seeing the tool's result.
Mapping: high → clear, medium → some details, low → vague. Spearman: rank agreement of the score with my labels (−1 to 1);
with 10 postings per set, values below about 0.64 cannot be told apart from chance.

| Set | Same label (S6 target ≥ 7 of 10) | Within one step | Spearman | Invented salaries (S4) |
|---|---|---|---|---|
| development (`labels`) | **3 of 10** | 5 of 10 | 0.05 | 0 |
| blind test (`labels_blind`) | **3 of 10** | 9 of 10 | 0.71 | – |

### development (`labels`)

| Company | Title | Me | Tool (score; sentences) | Same? |
|---|---|---|---|---|
| Nebius | Senior Technical Product Manager - Inference  | some details | some details (27; 9 S / 19 G) | ✅ |
| Wemolo | Product Manager (all genders) - IoT Platform | vague | clear (44; 23 S / 24 G) | ❌ |
| DeepJudge | In-House Product Manager | clear | some details (26; 11 S / 27 G) | ❌ |
| Spread Group | Senior Product Manager (f/m/d) | vague | clear (40; 21 S / 26 G) | ❌ |
| Alphapet Ventures GmbH | Senior Product Manager (m/f/d) | vague | clear (35; 8 S / 10 G) | ❌ |
| Emma – The Sleep Company | Global Product Director | some details | clear (36; 15 S / 22 G) | ❌ |
| Jobgether | AI Research Lab Co-Founder / Head of Product | vague | clear (50; 15 S / 10 G) | ❌ |
| Taskray | Director of Product | clear | clear (56; 41 S / 27 G) | ✅ |
| Graswald | Head of Product | vague | clear (38; 29 S / 42 G) | ❌ |
| Autarcenergy | Product Manager (Italy Market) | clear | clear (60; 31 S / 16 G) | ✅ |

### blind test (`labels_blind`)

| Company | Title | Me | Tool (score; sentences) | Same? |
|---|---|---|---|---|
| 4ALLPORTAL GmbH | Head of Product Management (m/w/d) | some details | clear (38; 14 S / 18 G) | ❌ |
| gitlab | Staff Product Manager, Authentication | some details | clear (45; 17 S / 16 G) | ❌ |
| ocadogroup | Senior Product Manager - Retrieval | some details | clear (39; 16 S / 20 G) | ❌ |
| tem | Principal Product Manager - Rosso Trading | clear | clear (56; 45 S / 30 G) | ✅ |
| Kyra | Junior Product Manager (UK Based) | vague | some details (29; 17 S / 36 G) | ❌ |
| Kaluza | Product Manager Billing - (Fluent French & En | clear | clear (53; 23 S / 15 G) | ✅ |
| Teampicnic | Product Owner - Supply Chain | vague | some details (32; 11 S / 18 G) | ❌ |
| Voortman Steel Machinery | Product Owner Algoritmes | some details | some details (29; 19 S / 41 G) | ✅ |
| Slingshotai | Product Manager, AI | vague | clear (39; 25 S / 34 G) | ❌ |
| INDITEX | Product Manager - Zara Cambridge | vague | some details (29; 10 S / 20 G) | ❌ |

