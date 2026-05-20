# Bench results

Real measurements landed by each bench script. Filenames: `<bench>-YYYYMMDD.json` (or `.txt` for tool output that's not structured).

Each article in the series pulls numbers from a specific timestamped file; do not overwrite past results.

## Current contents (article 1 spine)

| File | What | When |
|---|---|---|
| `aws-spot-g6xlarge-20260519.txt` | 24h AWS Spot price history for g6.xlarge in us-east-1 — `aws ec2 describe-spot-price-history` table output | 2026-05-19 |
| `mac-mlx-20260519.json` | MacBook M4 32 GB · `mlx_lm.server` · `mlx-community/Llama-3.2-3B-Instruct-4bit` · `latency_bench.py` (3 prompts × 3 repeats) | 2026-05-19 |
| `hml-platform-cpu-20260520.json` | MS-A2 `hml-platform` VM (12 vCPU, 48 GB) · llama.cpp server · `Llama-3.2-3B-Instruct-Q4_K_M.gguf` · `latency_bench.py` (3 prompts × 3 repeats) | 2026-05-20 |
| `cost-baseline-20260520.json` | `cost_calculator.py` output with real-number inputs (g6.xlarge Spot $0.371/hr, capex $1,860 USD ≈ $2,549.95 CAD, 50 W, $0.087/kWh ≈ Tier 1 BC Hydro) | 2026-05-20 |

## Reproducibility

Local-only test runs should use the `.local.json` suffix — those are gitignored. Anything intended as an article reference should be named with the date and committed.

## Headline numbers (article 1)

- AWS Spot g6.xlarge: **$0.371 USD/hr** median over 24h.
- MS-A2 wall-plug power: **~50 W** idle (RAPL + chassis estimate).
- MacBook M4 inference (3B Q4): **46.08 tok/s** median.
- MS-A2 VM CPU inference (3B Q4): **28.89 tok/s** median.

See [`docs/articles/`](../../docs/articles/) for the article that cites these.
