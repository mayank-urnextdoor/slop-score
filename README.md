# slop-score

[![CI](https://github.com/mayank-urnextdoor/slop-score/actions/workflows/ci.yml/badge.svg)](https://github.com/mayank-urnextdoor/slop-score/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mayank-urnextdoor/slop-score)](https://github.com/mayank-urnextdoor/slop-score/releases/latest)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A style linter for prose. It reads a Markdown or text file, scores from 0 to 100 how formulaic
it sounds, and points at the exact words that cost points, with a suggested fix for each.

The patterns it looks for are the ones people now associate with unedited LLM output. Think of
stock phrases like `it's important to note` and words like `delve` or `tapestry`. Think of a post
that opens with `In today's fast-paced world` and closes with `In conclusion`, where every
sentence has the same length and every bullet starts with an emoji and a bold label.

> [!IMPORTANT]
> slop-score is not an AI detector. It measures style, not authorship. People write
> `Moreover,` too, and a model can be prompted to write plain prose. A high score means the
> text has habits worth editing out. It proves nothing about who or what wrote it, so please
> don't use it to accuse anyone of anything.

**Status:** alpha, [v0.1.0](https://github.com/mayank-urnextdoor/slop-score/releases/tag/v0.1.0).
Install from GitHub; it is not on PyPI yet. Scores can change between versions as the word
lists and weights are tuned.

**Contents:** [Why](#why) · [Demo](#demo) · [Install](#install) ·
[Command line](#command-line) · [Library](#library) · [Detectors](#detectors) ·
[Configuration](#configuration) · [Using it in CI](#using-it-in-ci) ·
[Limitations](#limitations) · [Roadmap](#roadmap) · [Contributing](#contributing)

## Why

Documentation, READMEs and changelogs increasingly start life as a model draft. The drafts are
often fine on facts and tiring to read. Reviewers end up leaving the same comments over and
over: cut the throat-clearing, drop the recap paragraph, stop bolding everything. This tool
turns those comments into a check you can run locally, in pre-commit, or in CI.

Design goals:

- Deterministic and offline. The core uses regular expressions and simple statistics. No model,
  no network, no telemetry. The same input always gives the same score.
- Explainable. Every point on the score traces back to a detector, and every finding has a
  character span, a message and a suggestion.
- Configurable. Weights, thresholds and word lists live in a TOML file. Detectors are plain
  Python classes, and third-party ones can be added through an entry point.

## Demo

Here is the opening of a typical generated blog post, `remote-work.md`:

```markdown
In today's fast-paced world, remote work has become a pivotal part of how teams operate. It's
important to note that this shift is not just a trend — it's a fundamental transformation.
Moreover, companies that embrace flexibility can foster a culture of trust, innovation, and growth.
```

The full post, saved in [`tests/fixtures/sloppy.md`](tests/fixtures/sloppy.md), scores 94.9:

```text
$ slop-score remote-work.md --max-findings 5
┌─ remote-work.md ────────────────────────────────────────────────────────────────────┐
│  94.9 / 100  heavy   145 words, 14 sentences                                        │
│                                                                                     │
│ detector        weight  signal  points  why                                         │
│ stock-phrases     0.70    0.92    33.1  7 hits, 5.1 weighted per 100 words          │
│ framing           0.60    0.99    28.6  5 formulaic frame(s)                        │
│ llm-vocabulary    0.60    0.51    11.7  4 hits, 1.8 weighted per 100 words          │
│ transitions       0.40    0.75    11.4  3 hits, 2.1 weighted per 100 words          │
│ markdown          0.40    0.68    10.1  6 decorated element(s)                      │
│ hedging           0.35    0.00     0.0  1.4 hedges per 100 words (threshold 2)      │
│ em-dash           0.35    0.00     0.0  0.7 dashes per 100 words (threshold 0.8)    │
│ rule-of-three     0.30    0.00     0.0  1 triplet(s), 0.7 per 100 words             │
│ burstiness        0.35    0.00     0.0  0% of sentences in uniform runs, overall    │
│                                         variation 0.31                              │
└─────────────────────────────────────────────────────────────────────────────────────┘
    3:1  framing  Generic opener: 'In today's fast-paced world'
         In today's fast-paced world, remote work has become a pivotal part of how t…
         -> Open with your actual point, not the state of the world.
   3:55  llm-vocabulary  Overused word: 'pivotal'
         …remote work has become a pivotal part of how teams operate. It's important …
         -> Use 'key' or 'central'.
   3:90  stock-phrases  Stock phrase: 'It's important to note that'
         …rt of how teams operate. It's important to note that this shift is not just…
         -> Cut the throat-clearing and state the point.
  3:129  stock-phrases  Stock phrase: 'is not just a trend — it's'
         … to note that this shift is not just a trend — it's a fundamental transform…
         -> The 'it's not X, it's Y' reversal is a strong tell. State Y directly.
  3:186  transitions  Filler transition: 'Moreover,'
         …damental transformation. Moreover, companies that embrace flexibility can f…
         -> Usually removable; the next sentence already adds to the last.
  … 20 more finding(s); use --max-findings 0 for all
```

In a terminal the score is colored and each excerpt has the matched span highlighted. The
handwritten bug report in [`tests/fixtures/clean.md`](tests/fixtures/clean.md) scores 0.0.
CI runs the tool on this README and fails the build if it scores above 15.

## Install

Python 3.11 or newer. The package is not on PyPI yet, so install from GitHub:

```bash
# latest release (recommended)
pip install "git+https://github.com/mayank-urnextdoor/slop-score@v0.1.0"

# latest commit on main
pip install "git+https://github.com/mayank-urnextdoor/slop-score"

# with the optional LLM rewrite feature
pip install "slop-score[llm] @ git+https://github.com/mayank-urnextdoor/slop-score@v0.1.0"
```

Check the install with `slop-score --version`. The only runtime dependency is `rich`; the
`llm` extra adds the `anthropic` SDK.

For development:

```bash
git clone https://github.com/mayank-urnextdoor/slop-score
cd slop-score
python -m venv .venv && . .venv/bin/activate   # on Windows: .venv\Scripts\activate
pip install -e ".[dev,llm]"
pytest
```

## Command line

```bash
slop-score README.md docs/*.md        # terminal report for each file
cat draft.txt | slop-score            # read from stdin (or pass -)
slop-score docs/*.md -q               # one line per file
slop-score docs/*.md --json           # machine-readable report
slop-score docs/*.md --fail-above 40  # exit 1 if any file scores above 40
slop-score --list-detectors           # ids, weights and descriptions
```

| Option | What it does |
| --- | --- |
| `PATH ...` | Files or glob patterns. `-` reads stdin, as does piping text in with no path. |
| `--json` | Print a JSON report instead of the terminal view. |
| `-q`, `--quiet` | One summary line per file. |
| `--fail-above N` | Exit 1 if any file scores above `N`. Overrides `fail_above` in config. |
| `--disable ID`, `--only ID` | Switch detectors off, or run only some. Both can be repeated. |
| `--config FILE`, `--no-config` | Use a specific config file, or ignore config files. |
| `--max-findings N` | Findings shown per file in the terminal view. Default 50; `0` shows all. |
| `--no-color` | Plain output without colors. |
| `--list-detectors` | Print detector ids, weights and descriptions, then exit. |
| `--rewrite`, `--model MODEL`, `-o FILE` | Optional LLM rewrite; see [below](#optional-llm-rewrite). |
| `--version` | Print the version and exit. |

PowerShell and cmd.exe don't expand `*`, so slop-score expands patterns itself. That also
means a quoted recursive pattern works in any shell: `slop-score "docs/**/*.md"`. Files are
read as UTF-8, with or without a BOM, or as UTF-16 with a BOM (what `>` writes in Windows
PowerShell 5.1).

The exit code is `0` when every file passes and `1` when any file is above the threshold.
With no threshold (neither `--fail-above` nor `fail_above` in config), every score passes.
Usage, config and file errors exit with `2`.

### JSON output

The top level is always an object, so scripts don't need to special-case a single file.
This is `slop-score remote-work.md --json --fail-above 40`:

```json
{
  "tool": "slop-score",
  "version": "0.1.0",
  "fail_above": 40.0,
  "reports": [
    {
      "source": "remote-work.md",
      "score": 94.9,
      "label": "heavy",
      "word_count": 145,
      "sentence_count": 14,
      "detectors": [
        {
          "detector": "framing",
          "name": "Generic openers and closers",
          "weight": 0.6,
          "subscore": 0.986,
          "contribution": 28.6,
          "summary": "5 formulaic frame(s)",
          "findings": [
            {
              "detector": "framing",
              "start": 38,
              "end": 65,
              "message": "Generic opener: 'In today's fast-paced world'",
              "suggestion": "Open with your actual point, not the state of the world.",
              "weight": 1.5,
              "line": 3,
              "column": 1,
              "excerpt": "In today's fast-paced world"
            }
          ]
        }
      ],
      "failed": true
    }
  ]
}
```

This sample is trimmed. Real output lists every detector, including the ones with no findings.

### Optional: LLM rewrite

`--rewrite` sends the text and the list of findings to Claude and prints a revised version,
then scores the revision so you can compare:

```bash
export ANTHROPIC_API_KEY=...
slop-score draft.md --rewrite                       # show the rewrite in the terminal
slop-score draft.md --rewrite -o draft.revised.md   # write it to a file
slop-score draft.md --rewrite --model claude-opus-5-5
```

The default model is `claude-sonnet-5-5`. The request opts into the API's server-side refusal
fallback, so if the primary model declines, a fallback model answers in the same call.

The feature degrades quietly. Without the `llm` extra or an `ANTHROPIC_API_KEY`, or when the
API call fails, slop-score prints a one-line warning and carries on with the normal report.
The exit code still reflects the score of the original text.

Treat the rewrite as a draft to review. It is the one part of this tool that is neither
deterministic nor offline.

## Library

```python
from slop_score import analyze, load_config

with open("draft.md", encoding="utf-8") as fh:
    text = fh.read()

report = analyze(text, source="draft.md")
print(f"{report.score:.1f} {report.label}")  # for example: 94.9 heavy

for result in report.results:  # per-detector breakdown
    print(result.detector, result.subscore, result.contribution, result.summary)

for finding in report.findings:  # all findings in document order
    print(finding.span.start, finding.span.end, finding.message, finding.suggestion)

# with settings from a config file (load_config also reads [tool.slop-score] in pyproject.toml)
report = analyze(text, load_config(".slop-score.toml"))
```

To analyse many documents with the same settings, build an `Analyzer` once and call
`Analyzer.analyze` for each one.

### Writing a detector

A detector is a class with an `id`, a `name`, a `description`, a `default_weight` and a `find`
method that yields findings. `find` receives a `Document`. It exposes the original text and a
masked copy with code and URLs blanked out. The copy has the same length, so offsets line up.
The parsed blocks and sentences are there too.

```python
from slop_score import Analyzer, Detector
from slop_score.text import Document


class ExclamationDetector(Detector):
    id = "exclamations"
    name = "Exclamation marks"
    description = "Counts '!' outside code."
    default_weight = 0.3

    def find(self, doc: Document):
        for i, ch in enumerate(doc.masked):
            if ch == "!":
                yield self.finding(
                    i, i + 1, "Exclamation mark", "Let the content carry the energy."
                )


report = Analyzer(detectors=[ExclamationDetector()]).analyze("Ship it! Now!")
```

By default the sub-score is the weighted number of findings per 100 words, passed through a
saturating curve. Override `evaluate` for anything else, such as a threshold or a
document-level measure.

To make a detector available to the CLI and config files, publish it under the
`slop_score.detectors` entry-point group:

```toml
[project.entry-points."slop_score.detectors"]
exclamations = "my_package.detectors:ExclamationDetector"
```

## Detectors

| id | Looks for | Default weight | Reports when |
| --- | --- | --- | --- |
| `stock-phrases` | Set phrases that carry no information: `it's important to note`, `plays a crucial role`, `a testament to`, `it's not X, it's Y` | 0.70 | any match |
| `framing` | Formulaic openers (`In today's fast-paced world`, `Let's dive in`), recap closers (`In conclusion`) in the last two paragraphs, chat sign-offs (`I hope this helps`) | 0.60 | any match |
| `llm-vocabulary` | Overused words: `delve`, `tapestry`, `multifaceted`, `leverage`, `seamless`. Each word has its own weight, so `delve` costs more than `robust`. | 0.60 | any match |
| `transitions` | Sentence-initial `Moreover,` `Furthermore,` `Additionally,` `Notably,` | 0.40 | any match |
| `markdown` | Dense bold text, emoji used as bullet or heading markers, lists where most items start with a bold label | 0.40 | above per-pattern minimums |
| `hedging` | Qualifiers such as `might`, `arguably`, `to some extent`, and stacked ones like `could potentially` | 0.35 | more than 2 per 100 words |
| `em-dash` | Em dashes, `--`, and spaced en dashes used as connectors | 0.35 | more than 0.8 per 100 words |
| `burstiness` | Runs of five or more sentences whose lengths barely vary | 0.35 | variation below 0.18 |
| `rule-of-three` | Three-item lists like `fast, reliable, and scalable` | 0.30 | 2 or more, above 1 per 100 words |

The scan skips code blocks, inline code, URLs, link targets, YAML front matter and HTML
comments. To exclude a section of prose, wrap it in `<!-- slop-score: off -->` and
`<!-- slop-score: on -->`.

### How the score is computed

Each detector produces a signal `s` between 0 and 1. With detector weight `w`, the overall
score is

```text
score = 100 * (1 - (1 - w1*s1) * (1 - w2*s2) * ... )
```

This "noisy OR" has a few useful properties. One strong signal can raise the score on its own,
while weak signals add up. The total never passes 100, and a detector can never contribute more
than its weight allows. The `points` column splits the total in proportion to `-log(1 - w*s)`,
so the column always sums to the score.

Rate-based detectors normalise by word count, with a floor of 50 words so a single match in a
two-line snippet doesn't produce an absurd rate. The `framing` signal is not normalised: one
`In conclusion` is as much of a tell in a long post as in a short one.

Score bands: under 15 is `clean`, under 35 `mild`, under 60 `noticeable`, and the rest `heavy`.

## Configuration

slop-score looks for `.slop-score.toml` in the current directory and its parents. If it finds
none, it uses a `[tool.slop-score]` table in `pyproject.toml`. Pass `--config FILE` to choose a
file, or `--no-config` to use the defaults.

```toml
fail_above = 40                    # CLI --fail-above takes precedence
disable = ["em-dash"]              # detector ids to switch off
allow = ["robust", "leverage"]     # matched text to ignore (case-insensitive)

[detectors.hedging]
weight = 0.2                       # 0 to 1
max_per_100_words = 3.0

[detectors.stock-phrases]
extra = [
  { pattern = "move the needle", suggestion = "Say what improves and by how much." },
  { pattern = "circle back(?: on)?", regex = true, weight = 0.8 },
]

[detectors.burstiness]
enabled = false
```

`extra` patterns are plain phrases unless `regex = true`. A bare string such as
`extra = ["move the needle"]` is shorthand for `{ pattern = "move the needle" }`. Whitespace in a plain phrase matches
any run of whitespace, including line breaks. The lexical detectors accept `extra`: that means
`stock-phrases`, `llm-vocabulary`, `transitions` and `hedging`. Your patterns are checked
before the built-in ones, so they win where both match. Regex patterns are combined into one
expression internally, so avoid named groups and backreferences in them. Unknown keys,
detector ids and options are errors, so a typo fails loudly instead of being ignored.

Detector options and their defaults:

| Detector | Options |
| --- | --- |
| `hedging` | `max_per_100_words = 2.0` |
| `em-dash` | `max_per_100_words = 0.8` |
| `rule-of-three` | `max_per_100_words = 1.0`, `min_count = 2` |
| `burstiness` | `window = 5`, `min_variation = 0.18`, `min_sentence_words = 4`, `min_sentences = 6` |
| `markdown` | `max_bold_per_100_words = 2.0`, `min_bold_lead_items = 3`, `min_emoji_markers = 2` |
| `framing` | `closing_blocks = 2` |

A commented example lives in [`examples/slop-score.toml`](examples/slop-score.toml).

## Using it in CI

### pre-commit

```yaml
repos:
  - repo: https://github.com/mayank-urnextdoor/slop-score
    rev: v0.1.0
    hooks:
      - id: slop-score
        args: ["--fail-above", "35"]
        files: ^docs/
```

The hook runs on Markdown files and fails above 40 unless you pass different `args`. Use a
release tag or a commit SHA for `rev`. pre-commit warns about branch names like `main`
because it never updates them after the first install; run `pre-commit autoupdate` to move
to a newer release.

### GitHub Actions

[`examples/github-action.yml`](examples/github-action.yml) is a workflow that installs
slop-score and checks the Markdown files changed in a pull request. The core of it:

```yaml
- run: pip install "git+https://github.com/mayank-urnextdoor/slop-score@v0.1.0"
- run: slop-score docs/*.md --fail-above 40
```

Use `--json` if you want to post the results somewhere else, for example as a PR comment.

## Limitations

- English only. The word lists, sentence splitter and abbreviations all assume English.
- Heuristics misfire. `robust` is a normal word in an engineering doc, and a legal text may need
  every hedge it has. Tune with `allow`, weights and thresholds rather than rewriting good
  prose to please the linter.
- The phrase lists reflect what generated text looked like when they were written. Model
  habits change, and they are easy to prompt away. A low score doesn't mean a text is good.
- Markdown support is a line-based approximation, not a full CommonMark parser. Nested
  structures such as code inside block quotes can be misclassified.
- Scores are only comparable between runs with the same configuration and version.
- The `--rewrite` output comes from a model. Review it like any other contribution.

## Roadmap

- `--diff` mode that scores only the lines changed against a git ref
- SARIF output for GitHub code scanning annotations
- Optional autofix for the safe cases, such as deleting `It's important to note that`
- A small labelled corpus to calibrate default weights and thresholds against
- Per-language phrase packs

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Suggestions for new phrases are welcome; please include
a few real examples of where they show up.

## License

[MIT](LICENSE)
