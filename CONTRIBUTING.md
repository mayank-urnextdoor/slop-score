# Contributing

Thanks for taking the time to help. Bug reports, false positives and new phrase suggestions
are all useful.

## Setup

```bash
git clone https://github.com/mayank-urnextdoor/slop-score
cd slop-score
python -m venv .venv
. .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -e ".[dev,llm]"
```

## Before opening a pull request

```bash
ruff check .
ruff format --check .
pytest
slop-score README.md CONTRIBUTING.md --fail-above 15 -q
```

The test suite runs offline. Tests for `--rewrite` use a fake client, so you don't need an API
key, and no test should make a network call.

## Reporting a false positive

Open an issue with the smallest text that reproduces it, the score you got, and the finding you
think is wrong. If the text is human-written and reads well, that is a bug in the heuristics,
not in your writing.

## Suggesting a phrase or word

Phrase lists live in `src/slop_score/lexicon.py`. Each entry is a regex, a suggestion and a
weight. When you propose one:

- Include two or three real examples of where it shows up.
- Say why it carries little information, not just that models use it.
- Pick a weight relative to the existing entries. Use a high weight for phrases that are almost
  never needed (`it's important to note`) and a low one for ordinary words that are merely
  overused (`robust`).
- Add a test with a sentence that should match and one that should not.

## Adding a detector

1. Subclass `slop_score.detectors.Detector` and implement `find`. Override `evaluate` if the
   default rate-per-100-words scoring doesn't fit.
2. Declare every tunable value in `default_options` so it can be set from config.
3. Register it in `BUILTIN_DETECTORS` in `src/slop_score/detectors/__init__.py`. Order matters
   for lexical detectors: on overlap, the earlier one wins.
4. Add tests for a positive case, a negative case and the threshold edge.
5. Document it in the detector table in the README.

Detectors must stay deterministic and offline. Anything that needs a model belongs in the
`rewrite` package, behind the optional `llm` extra.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/) prefixes such as `feat:`,
`fix:`, `docs:`, `test:` and `chore:`.
