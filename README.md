# Claude model cost calculator

## The problem

Claude models are priced per million tokens, with separate rates for input,
output and cache reads. A rate card does not tell you what one of *your* tasks
costs, or what a batch of them adds up to. That depends on the mix: output
tokens cost five times as much as input tokens, while cache reads cost far less
than fresh input. This tool takes the token counts for one task and the number
of tasks, then shows the cost per task and the total for each model, with the
cheapest one marked.

## Web page

Open `index.html` in a browser. It is a single file with no external
dependencies. Results update as you type.

| Field | Meaning |
| --- | --- |
| Input tokens per task | Uncached input only |
| Output tokens per task | Tokens the model generates |
| Cache-read tokens per task | Input served from the prompt cache |
| Number of tasks | How many times the task runs |

## Command line

Needs Python 3.8 or later, standard library only.

```console
$ python3 cost.py --input 10000 --output 2000 --tasks 100
Model               Per task   Total
Opus 5.6               $0.08   $8.00
Sonnet 5.6             $0.04   $4.00  cheapest
Opus 5.6 Fast mode     $0.16  $16.00
```

Short flags are `-i`, `-o`, `-c` (cache read) and `-t`. Add `--json` for machine
readable output, and see `python3 cost.py --help` for all options.

Counts may be written as `1000000`, `1,000,000`, `10,00,000` or `1_000_000`.

## How it calculates

    per task = (input × input price + output × output price
                + cache read × cache read price) / 1,000,000
    total    = per task × tasks

Arithmetic is done in integers, so figures are exact and not rounded.

## Prices

USD per million tokens, sourced Dec 2026.

| Model | Input | Output | Cache read |
| --- | --- | --- | --- |
| Opus 5.6 | $4 | $20 | $0.20 |
| Sonnet 5.6 | $2 | $10 | $0.10 |
| Opus 5.6 Fast mode | $8 | $40 | not available |

Source: https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6

Prices can change. Check the source before relying on a figure. To update them,
edit `MODELS` in both `cost.py` and `index.html`, then run the tests.

## Limits

- No cache-read price for Fast mode was available, so Fast mode shows `n/a`
  whenever cache-read tokens are above zero.
- Cache writes are not included, so a workload that writes to the cache will
  cost more than shown.
- It compares price only. It says nothing about which model does your task well,
  and different models may use different numbers of tokens for the same task.

## Tests

```console
$ python3 -m unittest -v
```

The tests also run the script inside `index.html` with Node and check that it
gives the same results as `cost.py`. That check is skipped if Node is missing.

![Claude model cost calculator showing Opus 5.6, Sonnet 5.6 and Fast mode costs for 100 tasks](screenshots/calculator.png)
