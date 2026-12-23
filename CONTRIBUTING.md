# Contributing

Reports from real Rattle builds are the most useful contribution: what you ported, the Rattle
commit, and where the skill was wrong or silent.

## Setup

Python 3.10 or newer. The scripts use only the standard library.

```sh
python3 -m unittest discover -s tests
ruff check . && ruff format --check .
```

## Pull requests

- One logical change per pull request.
- Use [Conventional Commits](https://www.conventionalcommits.org) messages.
- Add a test for any change in a script.
- Cite the Rattle file and commit for any claim about the language.
- Note the change in [CHANGELOG.md](CHANGELOG.md).
