# Specificity check: my labels vs. the tool

Run `2026-12-16T14-53-19-labels` · model `command-a-03-2025` · labels made before seeing the tool's result.
Mapping: high → clear, medium → some details, low → vague. Spearman: rank agreement of the score with my labels (−1 to 1);
with 10 postings per set, values below about 0.64 cannot be told apart from chance.

| Set | Same label (S6 target ≥ 7 of 10) | Within one step | Spearman | Invented salaries (S4) |
|---|---|---|---|---|
| development (`labels`) | **4 of 10** | 7 of 10 | -0.08 | 0 |
| blind test (`labels_blind`) | **6 of 10** | 10 of 10 | 0.73 | – |

### development (`labels`)

| Company | Title | Me | Tool (score; sentences) | Same? |
|---|---|---|---|---|
| Nebius | Senior Technical Product Manager - Inference  | some details | vague (12; 4 S / 24 G) | ❌ |
| Wemolo | Product Manager (all genders) - IoT Platform | vague | some details (25; 13 S / 35 G) | ❌ |
| DeepJudge | In-House Product Manager | clear | vague (12; 5 S / 33 G) | ❌ |
| Spread Group | Senior Product Manager (f/m/d) | vague | some details (29; 15 S / 32 G) | ❌ |
| Alphapet Ventures GmbH | Senior Product Manager (m/f/d) | vague | clear (43; 10 S / 8 G) | ❌ |
| Emma – The Sleep Company | Global Product Director | some details | some details (32; 13 S / 22 G) | ✅ |
| Jobgether | AI Research Lab Co-Founder / Head of Product | vague | vague (19; 5 S / 17 G) | ✅ |
| Taskray | Director of Product | clear | clear (37; 27 S / 41 G) | ✅ |
| Graswald | Head of Product | vague | clear (37; 28 S / 43 G) | ❌ |
| Autarcenergy | Product Manager (Italy Market) | clear | clear (37; 19 S / 28 G) | ✅ |

### blind test (`labels_blind`)

| Company | Title | Me | Tool (score; sentences) | Same? |
|---|---|---|---|---|
| 4ALLPORTAL GmbH | Head of Product Management (m/w/d) | some details | vague (16; 6 S / 26 G) | ❌ |
| gitlab | Staff Product Manager, Authentication | some details | some details (29; 11 S / 22 G) | ✅ |
| ocadogroup | Senior Product Manager - Retrieval | some details | vague (18; 7 S / 28 G) | ❌ |
| tem | Principal Product Manager - Rosso Trading | clear | some details (34; 25 S / 43 G) | ❌ |
| Kyra | Junior Product Manager (UK Based) | vague | vague (21; 13 S / 44 G) | ✅ |
| Kaluza | Product Manager Billing - (Fluent French & En | clear | clear (44; 21 S / 22 G) | ✅ |
| Teampicnic | Product Owner - Supply Chain | vague | vague (12; 4 S / 25 G) | ✅ |
| Voortman Steel Machinery | Product Owner Algoritmes | some details | some details (28; 18 S / 42 G) | ✅ |
| Slingshotai | Product Manager, AI | vague | some details (27; 17 S / 41 G) | ❌ |
| INDITEX | Product Manager - Zara Cambridge | vague | vague (9; 3 S / 27 G) | ✅ |

