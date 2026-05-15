# Dataset

`Salesforce/xlam-function-calling-60k` — 60k function-calling examples.

## Prep

The training script subsamples and formats the dataset automatically at runtime. No prep step needed for cloud training.

For MLX training on the Mac, the data needs to be pre-tokenized and saved in mlx-lm's expected format:

```bash
python prep_xlam.py --out ./xlam-mlx --subsample 5000
```

That writes `train.jsonl` and `valid.jsonl` to `./xlam-mlx/`, which `make train-mac` consumes.

## License + attribution

xlam-function-calling-60k is CC-BY-4.0. Attribute Salesforce if you publish derived weights.
