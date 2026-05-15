"""Function-call accuracy eval.

Compares model output against a held-out gold set. Returns a single accuracy
score and a confusion-style breakdown:

  - exact_match     — JSON deep-equal
  - tool_name_match — same tool name, args differ
  - args_match      — same args, tool name wrong (shouldn't happen often)
  - malformed       — model output is not valid JSON
  - miss            — none of the above

Designed to run against any serving endpoint (local llama.cpp, MLX, OpenAI-compat).
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import requests
import yaml
from datasets import load_dataset
from rich.console import Console
from rich.table import Table

console = Console()


def parse_response(text: str) -> dict | None:
    """Find the first JSON object in the response."""
    start = text.find("{")
    if start < 0:
        return None
    depth, end = 0, -1
    for i, ch in enumerate(text[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end < 0:
        return None
    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError:
        return None


def classify(pred: dict | None, gold: dict) -> str:
    if pred is None:
        return "malformed"
    if pred == gold:
        return "exact_match"
    if pred.get("name") == gold.get("name"):
        return "tool_name_match"
    if pred.get("arguments") == gold.get("arguments"):
        return "args_match"
    return "miss"


def query(endpoint: str, prompt: str) -> str:
    r = requests.post(endpoint, json={
        "prompt": prompt,
        "max_tokens": 256,
        "temperature": 0.0,
    }, timeout=60)
    r.raise_for_status()
    return r.json().get("text") or r.json().get("content", "")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--endpoint", default="http://localhost:8080/completion")
    p.add_argument("--limit", type=int, default=500)
    args = p.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text())

    ds = load_dataset(cfg["data"]["dataset"], split="train")
    ds = ds.shuffle(seed=42).select(range(args.limit))

    results = Counter()
    t0 = time.time()
    for i, ex in enumerate(ds):
        prompt = f"{ex['tools']}\n\nUser: {ex['query']}\n\nAssistant:"
        try:
            out = query(args.endpoint, prompt)
        except Exception as e:
            console.print(f"[red]err {i}: {e}[/]")
            results["error"] += 1
            continue

        pred = parse_response(out)
        gold = json.loads(ex["answers"]) if isinstance(ex["answers"], str) else ex["answers"]
        results[classify(pred, gold)] += 1

        if (i + 1) % 50 == 0:
            console.print(f"  {i+1}/{args.limit}  acc={results['exact_match']/(i+1):.3f}")

    elapsed = time.time() - t0

    table = Table(title=f"Eval results ({args.limit} examples, {elapsed:.1f}s)")
    table.add_column("category")
    table.add_column("count", justify="right")
    table.add_column("pct", justify="right")
    for k in ["exact_match", "tool_name_match", "args_match", "miss", "malformed", "error"]:
        n = results[k]
        table.add_row(k, str(n), f"{100*n/args.limit:.1f}%")
    console.print(table)


if __name__ == "__main__":
    main()
