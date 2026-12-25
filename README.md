# Pathproof

[![Tests](https://github.com/Vardan1022/pathproof/actions/workflows/tests.yml/badge.svg)](https://github.com/Vardan1022/pathproof/actions/workflows/tests.yml)
[Releases](https://github.com/Vardan1022/pathproof/releases) · [Report a case](https://github.com/Vardan1022/pathproof/issues/new/choose) · MIT

**Catch filenames that break a teammate’s checkout.** Git on Linux can track both `Lab/stack.c` and `lab/stack.c`. On a case-insensitive laptop those names can resolve to one file. Pathproof reads Git’s index or a committed tree, so it can see both entries even if your filesystem can’t.

### Try it

Requires Python 3.9+ and Git 2.30+. No packages to install. The checker reads names only and leaves your working tree alone.

```sh
git clone https://github.com/Vardan1022/pathproof.git
python3 pathproof/pathproof.py pathproof
python3 pathproof/pathproof.py /path/to/your/repo
```

For a five-file example containing `Lab/stack.c`, `lab/stack.c`, `src/aux.h`, `notes.` and `README.md`, the result is

```text
[collision] 'Lab' <> 'lab'  Use one spelling or distinct names.
[collision] 'Lab/stack.c' <> 'lab/stack.c'  Use one spelling or distinct names.
[device] 'src/aux.h'  Rename the Windows device name.
[ending] 'notes.'  Remove trailing spaces or periods.
5 tracked paths, 4 findings
```

If both files contain work, inspect each version on a case-sensitive filesystem before renaming. For a single case-only rename, use an unused intermediate filename with two `git mv` commands.

### Use it on a pull request

Save this as `.github/workflows/paths.yml`. It compares the proposed merge with the PR’s base. For a full check, omit `base` and use a shallow checkout.

```yaml
name: Check filenames
on: pull_request
permissions:
  contents: read
jobs:
  paths:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: Vardan1022/pathproof@v0.1.0
        with:
          base: ${{ github.event.pull_request.base.sha }}
```

### Command reference

| Option | What gets checked |
| --- | --- |
| No options | The full Git index, including staged names. Untracked files are skipped. |
| `--ref HEAD` | A commit or tree instead of the index. Works in bare repositories too. |
| `--base origin/main` | Suppress identical findings in a locally available tree. An expanded collision group is reported again. |
| `--json` | Emit an array with `code`, `paths` and `hint` for each finding. |

Exit status **0** means clean, **1** means findings, and **2** means a usage or Git error.

### How it decides

Each path contributes a file entry and its parent directory entries. Pathproof groups these by Unicode case folding, NFC normalization and removal of trailing spaces and dots per component. This also catches a file called `Docs` blocking a directory called `docs/`. Separate rules flag Windows device names, forbidden characters, trailing spaces or dots and invalid UTF-8.

These are conservative checks. Filesystems differ in their Unicode tables and case rules. Path length limits, symlink targets, submodule contents and imports inside source files are outside scope.

### Contributing

Run `python3 -m unittest discover -s tests -v`. The integration tests build temporary Git indexes without checking out problematic names. For a new rule, include a failing filename and a similar valid one. [Open an issue](https://github.com/Vardan1022/pathproof/issues/new/choose) with a minimal example if a result looks wrong.

Built with assistance from OpenAI Codex.
