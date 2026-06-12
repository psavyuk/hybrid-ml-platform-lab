# Benchmarks

Where the cost + latency claims in the article series come from. All scripts emit JSON to [`results/`](results/) so runs can be re-plotted and audited later.

## cost_calculator.py

Computes the actual $ for a workload across the three tiers. Uses a snapshot of AWS Spot prices and a hardware amortization model for the homelab.

```bash
python cost_calculator.py \
    --instance g6.xlarge \
    --hours 1.5 \
    --homelab-capex 1500 \
    --homelab-watts 90 \
    --kwh-rate 0.18 \
    --homelab-amortization-years 3
```

Sample output (the values above; real measured run with this lab's actual capex / power / kWh rate is in [`results/cost-baseline-20260520.json`](results/cost-baseline-20260520.json)):

```json
{
  "workload_hours": 1.5,
  "cloud":   { "spot_per_hr": 0.371, "total": 0.557 },
  "homelab": { "amortized_per_hr": 0.057, "power_per_hr": 0.016, "total_per_hr": 0.073, "total": 0.110 },
  "ratio_cloud_to_home": 5.06
}
```

## latency_bench.py

Sends identical prompts to each serving target and records: time-to-first-token, tokens/s, total latency. Defaults to a built-in 3-prompt set; pass `--prompts-file` for a custom JSONL.

```bash
python latency_bench.py \
    --targets http://localhost:8080,http://llamacpp.serving.svc:8080 \
    --out results/latency-$(date +%Y%m%d).json
```

### Concurrency sweep

`--concurrency N` issues requests through a thread pool and adds aggregate-throughput stats to the summary: `aggregate_tokens_per_s` (total completion tokens ÷ wall-clock), `requests_per_s`, and `errors`. Per-request `tokens_per_s_median` still measures individual request latency — the gap between the two is the batch-serving story.

```bash
# sweep a GPU target: single-stream vs batch
for c in 1 8 32; do
  python latency_bench.py \
      --targets http://l4-spot:8000 \
      --concurrency $c --repeats $c --warmup 2 \
      --out results/aws-l4-c${c}-$(date +%Y%m%d).json
done
```

Size `--repeats` to at least the concurrency level so the pool stays saturated. `--warmup N` sends unrecorded requests first (cold-start / prompt-cache fill); it defaults to 0 so single-stream runs stay comparable with the earlier committed results.

## Measured results

These are the actual median figures the top-level README cites. Each cell links to the raw JSON it came from.

| Metric                                        | AWS g6.xlarge (L4, Spot) | MS-A2 (Ryzen 9, CPU)                                                | MacBook M4 (MLX)                                                  |
|-----------------------------------------------|--------------------------|---------------------------------------------------------------------|-------------------------------------------------------------------|
| Inference tok/s (3B Q4, median)               | ~80 *(estimate)*         | **29** ([data](results/hml-platform-cpu-20260520.json))             | **46** ([data](results/mac-mlx-20260519.json))                    |
| Effective $/hr                                | **$0.37** Spot ([prices](results/aws-spot-g6xlarge-20260519.txt)) | **$0.075** amortized ([data](results/cost-baseline-20260520.json)) | shared dev box                                                    |
| Training $/run (3B, 1 epoch, 20k samples)     | ~$0.50–1.00 *(estimate)* | n/a                                                                 | n/a                                                               |
| Idle $/month                                  | ~$3 *(S3 + idle)*        | ~$0.50 *(electricity only)*                                         | shared dev box                                                    |

**Estimates** above (`~`-prefixed) are working assumptions for the article — they get replaced with measured numbers as each benchmark lands. **Bold** values are measured.

### Notes on the measured numbers

- **Mac M4 MLX, 46 tok/s** — `Llama-3.2-3B-Instruct` Q4, 9 samples across 3 prompts, p90 = 46.9 tok/s. Server: `mlx_lm.server`.
- **MS-A2 llama.cpp, 29 tok/s** — same model + quant, same prompt set, 9 samples, p90 = 29.1 tok/s. CPU-only inference on Ryzen 9 9955HX (no GPU). This is meaningfully higher than the rough "6–8 tok/s" placeholder used in early drafts; the Zen 5 CPU on Q4 is faster than expected.
- **Cost ratio 4.94×** — for the documented 1.5h workload at this lab's actual capex ($1860 CAD), power draw (50W), and electricity rate ($0.087/kWh BC Hydro tier-1). Different assumptions move the ratio; rerun `cost_calculator.py` with your own numbers.

## Adding a new benchmark

1. Write the script in `bench/`. Use `click` for the CLI; emit JSON to stdout.
2. Pipe stdout to `results/<name>-<YYYYMMDD>.json`.
3. Add a row (or update one) in the table above with a link to the JSON.
4. If the result invalidates a placeholder elsewhere in the repo, fix that too.
