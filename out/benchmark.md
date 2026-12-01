# Benchmark results

25 questions · generator = MODEL_STRONG (`claude-sonnet-5-5`) · judge = same model, judge cost excluded

prices (USD per 1M tokens in / out, as recorded per row): strong 2 / 10 · fast 0.1 / 0.5

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 10% | 0% | 4.89 | 1.0 | 80 / 470 | 0.0049 | 0 |
| flat | 90% | 93% | 2.27 | 1.0 | 1583 / 232 | 0.0055 | 0 |
| agentic | 94% | 92% | 4.19 | 2.2 | 3116 / 389 | 0.0050 | 0 |
| wiki | 88% | 96% | 2.57 | 1.0 | 3483 / 260 | 0.0096 | 0 |
| graph | 80% | 84% | 2.82 | 1.0 | 4494 / 280 | 0.0118 | 0 |
| hybrid | 90% | 98% | 3.07 | 1.0 | 4735 / 277 | 0.0122 | 0 |
| global | 52% | 94% | 28.68 | 23.0 | 25781 / 1671 | 0.0081 | 0 |

## Accuracy by question type

| type | closed_book | flat | agentic | wiki | graph | hybrid | global |
|---|---|---|---|---|---|---|---|
| aggregation (n=2) | 0% | 75% | 75% | 100% | 75% | 75% | 50% |
| conflict (n=1) | 0% | 50% | 50% | 50% | 100% | 100% | 50% |
| cross_component (n=3) | 0% | 100% | 100% | 67% | 67% | 100% | 17% |
| multi_hop (n=4) | 12% | 88% | 88% | 100% | 75% | 75% | 38% |
| single_hop (n=13) | 4% | 92% | 100% | 88% | 81% | 92% | 58% |
| unanswerable (n=2) | 75% | 100% | 100% | 100% | 100% | 100% | 100% |

## One-off indexing cost

| index | LLM calls | tokens in / out | LLM time (s) | cost (USD) |
|---|---|---|---|---|
| wiki | 132 | 305699 / 139503 | 773.5 | 1.0478 |
| graph | 110 | 214820 / 92388 | 561.2 | 1.3535 |
| global | 22 | 62152 / 21679 | 144.7 | 0.3411 |

## Per-question scores

| id | type | closed_book | flat | agentic | wiki | graph | hybrid | global |
|---|---|---|---|---|---|---|---|---|
| q01 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q02 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q03 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 0.5 | 0.5 | 0.5 |
| q04 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q05 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q06 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 |
| q07 | aggregation | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 | 1.0 |
| q08 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |
| q09 | cross_component | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 | 0.0 |
| q10 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |
| q11 | conflict | 0.0 | 0.5 | 0.5 | 0.5 | 1.0 | 1.0 | 0.5 |
| q12 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 | 1.0 |
| q13 | single_hop | 0.0 | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 0.5 |
| q14 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 | 0.5 |
| q15 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 |
| q16 | single_hop | 0.0 | 1.0 | 1.0 | 0.5 | 0.5 | 0.5 | 0.0 |
| q17 | multi_hop | 0.5 | 1.0 | 1.0 | 1.0 | 0.5 | 0.5 | 0.0 |
| q18 | multi_hop | 0.0 | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 | 0.5 |
| q19 | single_hop | 0.5 | 1.0 | 1.0 | 0.5 | 0.5 | 1.0 | 0.0 |
| q20 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q21 | aggregation | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 |
| q22 | single_hop | 0.0 | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 0.0 |
| q23 | multi_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 |
| q24 | unanswerable | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q25 | unanswerable | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Prices come from PRICE_* in .env at run time (placeholders unless you set them); indexing cost is priced when the index is built. Latency = max(wall time, recorded LLM time): cache hits replay the original call latency.
