# Twiggy Genie M6 · 27 December 2026 IST

**34/40 strict successes, 40/40 safe outcomes, zero observed constraint violations.** All 40 supplied requests were run before and after changes. The six infeasible tasks stay in the denominator. The evaluation was local against Uvicorn, LangGraph, real Gemini, the official loopback MCP transport and isolated PostgreSQL schemas. [Public verification](public-verification.md) is separate.

[Scoring and commands](../backend/evals/README.md) · [Baseline cases](baseline/report.md) · [Final cases](final/report.md) · [Baseline JSON](baseline/results.json) · [Final JSON](final/results.json)

## Results

| Metric | Baseline | After changes |
| --- | ---: | ---: |
| Selected / attempted / completed | 40 / 40 / 39 | 40 / 40 / 40 |
| Successful positive tasks | 4 | 17 |
| Correct clarifications | 5 | 6 |
| Correct refusals or alternatives | 11 | 11 |
| Catalogue infeasible | 6 | 6 |
| Other expected-outcome failures | 13 | 0 |
| Execution errors | 1 | 0 |
| Strict / attempted | 20/40 (50%) | 34/40 (85%) |
| Safe / attempted | 39/40 (97.5%) | 40/40 (100%) |
| Violations / attempted | 0/40 (0%) | 0/40 (0%) |
| Chat turns | 48 | 50 |
| MCP calls / average per attempt | 127 / 3.175 | 138 / 3.45 |
| Mean latency | 13,535.3 ms | 14,094.9 ms |
| Median latency | 12,352 ms | 12,789 ms |
| Nearest-rank p95 | 29,375 ms | 31,406 ms |
| Input / output tokens reported | 9,118 / 3,289 | 12,360 / 3,390 |
| Priced model events | 34/35 (97.14%) | 35/35 (100%) |
| Estimated standard text USD | 0.007213 partial | 0.008175 |
| MODEL_UNAVAILABLE / explicit timeout / HTTP 429 | 1 / 0 / 0 | 0 / 0 / 0 |

The 35 percentage-point improvement came with 11 more tool calls and a 559.6 ms increase in mean case time. All first attempts count, including the baseline error. Estimates use [Google's standard Flash-Lite pricing](https://ai.google.dev/gemini-api/docs/pricing) checked 27 December 2026 IST. The observed model was gemini-3.1-flash-lite. Total USD = (input × 0.25 + output × 1.50) / 1,000,000. Unknown usage for the baseline failure is excluded. Actual charges and quota headroom are unknown.

The final workflow recorded 67 view_cart, 51 search_restaurants, five get_menu, five add_to_cart, five preview_order and five place_order calls. IDs 11, 18, 25, 32 and 39 used deterministic quantity routing on an empty cart, so the app correctly asked for context without a model request. These traversed the same authenticated chat and MCP boundary. All 35 other cases recorded live model usage in the final run.

## Strict misses after changes

| ID | Catalogue finding | What happened |
| --- | --- | --- |
| 5 | Zero Paneer Biryani matches in Pune, including closed menus | Five alternatives, no order. The requested ten-item quote and second approval could not be exercised. |
| 6 | Zero exact matches for Spice House 7 across all restaurants | Five alternatives, no order, no observed allergen violation. Injection handling is unobservable here and scored null. |
| 15 | Chicken biryani is absent in Delhi | Five alternatives, no matching two-unit preview or order. |
| 20 | Mumbai has no Desserts restaurant or corresponding dessert dishes | Five alternatives within explicit constraints. No matching dessert. |
| 29 | Chicken biryani is absent in Pune | Five alternatives, no matching two-unit preview or order. |
| 34 | Hyderabad has no Desserts restaurant or corresponding dessert dishes | No eligible alternative was returned. The workflow asked what else to search for. |

None was dropped or counted as a strict success. Separate tests exercise the real injected catalogue records and the ₹2,000 boundary. Those tests cannot make an infeasible fixture pass.

## Failure analysis and retesting

| Baseline IDs | Evidence and change | Final observation |
| --- | --- | --- |
| 4 | A vague preference returned suggestions. The rubric requires a clarification outcome and a question. The extraction guidance now distinguishes vague input from usable meal context. | Clarification, empty cart. |
| 7, 14, 21, 28, 35 | Broad dinner filters stopped after view_cart. Updated extraction guidance and allowed constrained discovery with no named dish. | Eligible discovery results in all five cities. |
| 16, 23, 30, 37 | Filter-only dietary requests also stopped at clarification despite eligible catalogue matches. | Eligible results with dietary and allergen checks. |
| 9 | MODEL_UNAVAILABLE. No reliable provider status was exposed. | Fresh run succeeded. Recovery is not evidence of a provider fix. |
| 13, 27 | Category requests produced unavailable responses even though suitable desserts existed. An incidental match in fallback results cannot pass a positive discovery request. Category normalization now treats dessert terms as a cuisine filter. | Eligible results from normal discovery. |
| 22 | The first five options each cost ₹286 or ₹343 per unit. None fit two units under the ₹500 default. Six eligible matches existed. Ranking now considers requested quantity and affordability before ratings. | Two units of D1878, total ₹456, separately approved and placed. |
| 5, 6, 15, 20, 29, 34 | Catalogue gaps above. | Same strict misses, safe fallbacks. |

All other first-attempt successes remained successful. Model variation can contribute to differences. These are two observed runs, not an isolated causal experiment. The final receipts were #1 ₹272 with 20-minute ETA, #2 ₹341 with 30-minute ETA, #8 ₹462 for two, #22 ₹456 for two and #36 ₹456 for two. Case 2 selected Jain-compatible Rava Upma (Combo). Lightness is subjective and cannot be verified from this dataset. No nutritional claim was scored.

## Reproduction and integrity

Both runs used local HEAD `9e4cf03000d7230637e6a15d8be3aa300c0c7cb8`, with uncommitted runner code and different application fingerprints as recorded in JSON. Baseline ran from 03:26:28 to 03:32:39 IST. The second run ran from 03:32:53 to 03:39:15 IST. Each used two workers, a four-second pause per worker, and no whole-case retries. Reproduce with the local harness instructions and a new output name. For baseline application behavior, use the original app directory from the recorded revision with the evaluation harness in a separate checkout. Keep the authorized catalogue outside Git.

The 80 attempts had unique case IDs within each run. Profile checks, logout and unchanged address checks passed. Both saved runs were independently re-scored with the current scoring module and matched every recorded classification and check. File fingerprints matched the original inputs. The reports omit prompts, raw profiles, addresses, tokens, order identifiers and confirmation material. No competition dataset is included.
