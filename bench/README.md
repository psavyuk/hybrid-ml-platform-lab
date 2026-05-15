# Benchmarks

Where the cost + latency claims in the article series come from. All scripts emit JSON to `results/` so they can be re-plotted later.

## cost_calculator.py

Computes the actual $ for a workload across the three tiers. Pulls real prices from the AWS Pricing API for Spot (with a sensible fallback) and uses a hardware amortization model for the homelab.

```bash
python cost_calculator.py \
    --instance g6.xlarge \
    --hours 1.5 \
    --homelab-capex 1500 \
    --homelab-watts 90 \
    --kwh-rate 0.18 \
    --homelab-amortization-years 3
```

Output:

```json
{
  "cloud": { "spot_per_hr": 0.484, "total": 0.726 },
  "homelab": { "amortized_per_hr": 0.073, "power_per_hr": 0.016, "total_per_hr": 0.089, "total": 0.134 },
  "ratio_cloud_to_home": 5.4
}
```

## latency_bench.py

Sends identical prompts to each serving target and records: time-to-first-token, tokens/s, total latency. Targets a default prompt set from `prompts/` or a custom JSONL.

```bash
python latency_bench.py \
    --targets http://localhost:8080,http://llamacpp.serving.svc:8080 \
    --prompts prompts/fncall.jsonl \
    --out results/latency-$(date +%Y%m%d).json
```

## What gets reported in the article

| Metric | Cloud (g6.xlarge Spot) | MS-A2 (CPU) | Mac M4 (MLX) |
|---|---|---|---|
| Training $/run (3B, 1 epoch, 20k samples) | ~$0.50–1.00 | n/a | n/a |
| Inference TTFT (256-tok output) | ~150 ms | ~800 ms | ~250 ms |
| Inference tok/s (3B Q4) | ~80 | ~6–8 | ~40 |
| Idle $/month | ~$3 | ~$0.50 (electricity only) | shared dev box |

Numbers above are illustrative; `results/` will contain the real measurements as each article lands.
