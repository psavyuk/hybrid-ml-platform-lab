"""Latency benchmark across serving targets.

Measures time-to-first-token (TTFT), total time, and tokens/s by streaming
from each target. Targets must expose either a `/completion` endpoint
(llama.cpp / MLX server in this repo) or `/v1/chat/completions`.

With --concurrency N > 1, requests are issued through a thread pool and the
summary additionally reports aggregate throughput (total completion tokens /
wall-clock for the whole phase) — the number that matters for batch serving.
Per-request tokens/s still measures individual request latency.

Output is a JSON record per (target, prompt) plus a summary.
"""
from __future__ import annotations

import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import click
import requests


DEFAULT_PROMPTS = [
    "Summarize the architectural advantages of a hybrid ML platform in two sentences.",
    "Write a Python function that computes the moving average of a list of floats.",
    "Given the tools below, call the right one to look up the weather in Tokyo on Friday.",
]


def time_one(target: str, prompt: str, max_tokens: int, timeout: int, model: str) -> dict:
    url = f"{target.rstrip('/')}/v1/chat/completions"
    t0 = time.time()
    r = requests.post(url, json={
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": False,
    }, timeout=timeout)
    r.raise_for_status()
    elapsed = time.time() - t0
    body = r.json()
    text = body["choices"][0]["message"]["content"]
    tokens = (body.get("usage") or {}).get("completion_tokens") or max(1, len(text.split()))
    return {
        "target": target,
        "prompt_chars": len(prompt),
        "elapsed_s": round(elapsed, 3),
        "completion_tokens": tokens,
        "tokens_per_s": round(tokens / elapsed, 2),
    }


def run_target(target: str, prompts: list[str], repeats: int, concurrency: int,
               max_tokens: int, timeout: int, model: str, warmup: int) -> tuple[list[dict], dict]:
    """Run all (prompt, repeat) requests against one target; return (records, phase_stats).

    Requests are issued through a pool of `concurrency` workers. Wall-clock is
    measured from first submission to last completion, so aggregate throughput
    reflects what the server actually sustains at this concurrency level.
    """
    for w in range(warmup):
        try:
            time_one(target, prompts[w % len(prompts)], max_tokens, timeout, model)
        except requests.RequestException as e:
            click.echo(f"  {target}  warmup {w} failed: {e}", err=True)

    jobs = [(i, r, prompt)
            for i, prompt in enumerate(prompts)
            for r in range(repeats)]

    records: list[dict] = []
    errors = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {
            pool.submit(time_one, target, prompt, max_tokens, timeout, model): (i, r)
            for i, r, prompt in jobs
        }
        for fut in as_completed(futures):
            i, r = futures[fut]
            try:
                rec = fut.result()
            except requests.RequestException as e:
                errors += 1
                click.echo(f"  {target}  p{i} r{r}  ERROR {e}", err=True)
                continue
            rec.update({"prompt_idx": i, "repeat": r, "model": model, "concurrency": concurrency})
            records.append(rec)
            click.echo(f"  {target}  p{i} r{r}  {rec['elapsed_s']}s  {rec['tokens_per_s']} tok/s")
    wall_clock = time.time() - t0

    total_tokens = sum(r["completion_tokens"] for r in records)
    phase = {
        "concurrency": concurrency,
        "wall_clock_s": round(wall_clock, 3),
        "total_completion_tokens": total_tokens,
        "aggregate_tokens_per_s": round(total_tokens / wall_clock, 2) if wall_clock > 0 else None,
        "requests_per_s": round(len(records) / wall_clock, 3) if wall_clock > 0 else None,
        "errors": errors,
    }
    return records, phase


@click.command()
@click.option("--targets", required=True,
              help="Comma-separated list of base URLs (e.g. http://localhost:8080,http://llamacpp:8080)")
@click.option("--model", default="default",
              help=("Model id sent in the request body. llama.cpp server ignores this. "
                    "mlx_lm.server uses it to LOAD the model per request — pass the HF repo id "
                    "(e.g. mlx-community/Llama-3.2-3B-Instruct-4bit)."))
@click.option("--prompts-file", type=click.Path(exists=True), default=None,
              help="JSONL of {'prompt': '...'}; falls back to a built-in 3-prompt set.")
@click.option("--max-tokens", type=int, default=128)
@click.option("--repeats", type=int, default=3, help="Repeat each prompt this many times per target.")
@click.option("--concurrency", type=int, default=1,
              help="Concurrent in-flight requests per target. >1 adds aggregate-throughput stats; "
                   "size --repeats so total requests comfortably exceeds concurrency "
                   "(e.g. --concurrency 32 --repeats 32).")
@click.option("--warmup", type=int, default=0,
              help="Unrecorded warmup requests per target before timing (recommended: 1-2; "
                   "default 0 to stay comparable with earlier committed results).")
@click.option("--timeout", type=int, default=120)
@click.option("--out", type=click.Path(), default=None)
def main(targets, model, prompts_file, max_tokens, repeats, concurrency, warmup, timeout, out):
    target_list = [t.strip() for t in targets.split(",") if t.strip()]

    if prompts_file:
        prompts = [json.loads(line)["prompt"] for line in Path(prompts_file).read_text().splitlines()]
    else:
        prompts = DEFAULT_PROMPTS

    records: list[dict] = []
    phases: dict[str, dict] = {}
    for target in target_list:
        recs, phase = run_target(target, prompts, repeats, concurrency,
                                 max_tokens, timeout, model, warmup)
        records.extend(recs)
        phases[target] = phase

    summary: dict[str, dict] = {}
    for target in target_list:
        ts = [r["tokens_per_s"] for r in records if r["target"] == target]
        es = [r["elapsed_s"]    for r in records if r["target"] == target]
        if not ts:
            summary[target] = {"samples": 0, **phases[target]}
            continue
        summary[target] = {
            "tokens_per_s_median": round(statistics.median(ts), 2),
            "tokens_per_s_p90":    round(sorted(ts)[int(0.9 * (len(ts) - 1))], 2),
            "elapsed_s_median":    round(statistics.median(es), 3),
            "samples": len(ts),
            **phases[target],
        }

    payload = {"records": records, "summary": summary}
    text = json.dumps(payload, indent=2)
    if out:
        Path(out).write_text(text)
        click.echo(f"wrote {out}")
    else:
        click.echo(text)


if __name__ == "__main__":
    main()
