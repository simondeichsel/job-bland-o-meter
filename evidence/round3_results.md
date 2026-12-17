# Round 3: consistency and method comparison (Cohere `command-a-03-2025`)

Rules fixed in advance: [PREREGISTRATION_round3.md](../experiments/ranking/PREREGISTRATION_round3.md).
Pairs: 30, of which 6 marked *equal* by me, so **24 pairs count**. One pair = 4 points.

## 1. How consistent am I?

| Measure | Result |
|---|---|
| Same label as one day earlier (20 postings) | **9 of 20**; within one step 18 of 20 |
| Spearman old vs new labels | 0.26 |
| **Ceiling:** my new labels vs my own pair answers | **77%** |
| My old labels vs my pair answers | 54% |

## 2. How consistent is the LLM? (method A, 3 runs)

| Measure | Result |
|---|---|
| Sentences with the same tag in all 3 runs | 1065 of 1122 (95%) |
| Spearman between runs' scores | 0.92, 0.96, 0.87 |

## 3. Which method agrees best with my pairs?

| Method | Pair agreement (primary) | Spearman vs my new labels | Note |
|---|---|---|---|
| *Ceiling: my own labels* | *77%* | – | |
| A. Sentence tags (current product), mean of 3 runs | **70%** | 0.77 | runs: 71%, 69%, 71% |
| B. Holistic score 0-10 | **58%** | 0.51 | quotes verified 60/60 |
| C. Pairwise, both orders | **56%** | – | answer flips with order in 9 of 30 pairs |
| D. Checklist (8 questions) | **71%** | 0.34 |  |

**Decision rule (≥ 12 points better than A):** best other method is D at 71% vs A at 70% → **does not beat A**.

## 4. Sentence diagnosis (2 postings picked on purpose; not part of any score)

My marks vs A (run 1), specific or not: **47 of 64** agree.

| Posting | No. | Me | Tool | Sentence |
|---|---|---|---|---|
| senior-technical-product-man | 3 | specific | G | We are building a full-stack AI cloud platform that supports developers and enterprises from data and model tr |
| senior-technical-product-man | 5 | specific | G | From large-scale GPU orchestration to inference optimization, we own the hard problems across compute, storage |
| senior-technical-product-man | 6 | specific | G | Listed on Nasdaq (NBIS) and headquartered in Amsterdam, we have a global footprint with R&D hubs across Europe |
| senior-technical-product-man | 7 | specific | G | Our team of 1,500+ includes hundreds of engineers with deep expertise across hardware, software and AI R&D. |
| senior-technical-product-man | 9 | generic | S | We’re building Nebius Token Factory, an AI inference platform for high-performance, cost-efficient workloads a |
| senior-technical-product-man | 10 | generic | S | As a Senior/Principal Product Manager, Inference Platform, you’ll join a team of PMs under the Inference Platf |
| senior-technical-product-man | 11 | generic | S | The scope evolves quickly with the market (new models, modalities, hardware and customer needs), with a strong |
| senior-technical-product-man | 13 | generic | S | Own the roadmap and outcomes for a part of the inference platform, aligning several cross-functional engineeri |
| senior-technical-product-man | 19 | specific | G | Experience shipping technical platform products, with the seniority to lead work across multiple engineering t |
| senior-technical-product-man | 20 | specific | G | Real technical depth in how AI inference works, including model serving, distributed systems and production in |
| senior-technical-product-man | 24 | specific | G | B2B/enterprise experience with technical buyers. |
| senior-product-manager-munic | 5 | generic | S | As freelance Senior Product Manager for CPro, our Belgian brand, you do exactly that. |
| senior-product-manager-munic | 6 | specific | G | You take new products to launch and shape how the brand looks, speaks and grows. |
| senior-product-manager-munic | 13 | specific | G | You drive the brand positioning , packaging and brand guidelines , and steer the design agencies |
| senior-product-manager-munic | 18 | specific | G | Several years of dog and cat food product management, including EU feed legislation, packaging, brand manageme |
| senior-product-manager-munic | 19 | specific | G | Experience in product development with contract manufacturers and in range management , plus confident handlin |
| senior-product-manager-munic | 21 | generic | S | Fluent French and English (C1) |

## 5. Winner checked with gpt-5.5 (pre-registered, once)

A stays the winner (no method beats it by ≥ 12 points). Its gpt-5.5 scores come from the evaluation run `2026-12-17T09-27-35` (same prompt, same 20 postings, recorded before these labels existed), so no new API call was needed.

| Method A model | Pair agreement on my 24 non-equal pairs |
|---|---|
| Cohere `command-a-03-2025` (mean of 3 runs) | 70% |
| gpt-5.5 via OpenRouter (1 run) | 62.5% |

Difference 7.5 points: under the 12-point line, so within noise for 24 pairs.

## 6. Follow-up A2: should company facts count as specific? (after seeing the labels, not pre-registered)

The sentence check (section 4) showed that I mark hard company facts ("Listed on Nasdaq", "team of 1,500+") and named knowledge in requirements ("EU feed legislation") as specific, while the product prompt tags them G. A2 widens the definition of S to include both. One Cohere run, same 20 postings. Prompt text: `A2_NEW_TAGS` in [round3_methods.py](../experiments/ranking/round3_methods.py).

| | A (product definition, run 1) | A2 (wider definition) |
|---|---|---|
| My 64 sentence marks matched | 47 | **52** |
| My 24 pair choices matched | 71% | 67% (within noise) |
| Spearman vs my 20 new labels | **0.78** | 0.49 |
| Mean score | 26 | 41 |
| Labels with the 35 / 25 thresholds | 5 clear · 7 some · 8 vague | 14 clear · 4 some · 2 vague |

**Decision (2026-12-17): keep the product definition.** Company facts are real information, but they are the same for every job at that company, so a bland job description can hide behind them. Counting them raises every score and blurs the ranking of the jobs themselves. Sentence by sentence A2 matches me better; posting by posting it matches me worse.
