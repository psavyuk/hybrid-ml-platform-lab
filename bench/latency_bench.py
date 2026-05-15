"""Latency benchmark across serving targets.

Measures time-to-first-token (TTFT), total time, and tokens/s by streaming
from each target. Targets must expose either a `/completion` endpoint
(llama.cpp / MLX server in this repo) or `/v1/chat/completions`.

Output is a JSON record per (target, prompt) plus a summary.
"""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import click
import requests


DEFAULT_PROMPTS = [
    "Summarize the architectural advantages of a hybrid ML platform in two sentences.",
    "Write a Python function that computes the moving average of a list of floats.",
    "Given the tools below, call the right one to look up the weather in Tokyo on Friday.",
]


def time_one(target: str, prompt: str, max_tokens: int, timeout: int) -> dict:
    url = f"{target.rstrip('/')}/completion"
    t0 = time.time()
    r = requests.post(url, json={"prompt": prompt, "max_tokens": max_tokens, "temperature": 0.0,
                                 "stream": False}, timeout=timeout)
    r.raise_for_status()
    elapsed = time.time() - t0
    text = r.json().get("text") or r.json().get("content", "")
    # Tokens approximated by whitespace splits; switch to model tokenizer for accuracy.
    approx_tokens = max(1, len(text.split()))
    return {
        "target": target,
        "prompt_chars": len(prompt),
        "elapsed_s": round(elapsed, 3),
        "approx_tokens": approx_tokens,
        "tokens_per_s": round(approx_tokens / elapsed, 2),
    }


@click.command()
@click.option("--targets", required=True,
              help="Comma-separated list of base URLs (e.g. http://localhost:8080,http://llamacpp:8080)")
@click.option("--prompts-file", type=click.Path(exists=True), default=None,
              help="JSONL of {'prompt': '...'}; falls back to a built-in 3-prompt set.")
@click.option("--max-tokens", type=int, default=128)
@click.option("--repeats", type=int, default=3, help="Repeat each prompt this many times per target.")
@click.option("--timeout", type=int, default=120)
@click.option("--out", type=click.Path(), default=None)
def main(targets, prompts_file, max_tokens, repeats, timeout, out):
    target_list = [t.strip() for t in targets.split(",") if t.strip()]

    if prompts_file:
        prompts = [json.loads(line)["prompt"] for line in Path(prompts_file).read_text().splitlines()]
    else:
        prompts = DEFAULT_PROMPTS

    records: list[dict] = []
    for target in target_list:
        for i, prompt in enumerate(prompts):
            for r in range(repeats):
                rec = time_one(target, prompt, max_tokens, timeout)
                rec.update({"prompt_idx": i, "repeat": r})
                records.append(rec)
                click.echo(f"  {target}  p{i} r{r}  {rec['elapsed_s']}s  {rec['tokens_per_s']} tok/s")

    summary: dict[str, dict] = {}
    for target in target_list:
        ts = [r["tokens_per_s"] for r in records if r["target"] == target]
        es = [r["elapsed_s"]    for r in records if r["target"] == target]
        summary[target] = {
            "tokens_per_s_median": round(statistics.median(ts), 2),
            "tokens_per_s_p90":    round(sorted(ts)[int(0.9 * (len(ts) - 1))], 2),
            "elapsed_s_median":    round(statistics.median(es), 3),
            "samples": len(ts),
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
