# MCDungeon stand-alone builds

PyInstaller builds of MCDungeon that don't need Python, for Windows
(x64), macOS (Apple silicon) and Linux (x64). GitHub Actions makes them;
each platform is built on its own runner, since PyInstaller can't build
for another system.

## Files

| File | Purpose |
|---|---|
| `mcdungeon.spec` | The PyInstaller spec. Builds `dist/mcdungeon/`: the `mcdungeon` executable and its `_internal/` folder (Python, numpy, and MCDungeon with its configs, tables and game data), and next to the executable the README, LICENSE, CHANGELOG, `docs/`, `example_configs/`, a `configs/` folder for the user's own configs, and on Windows and macOS a launcher. |
| `entry.py` | The program PyInstaller builds: runs `mcdungeon.cli`. |
| `smoke_test.py` | Tries a build: runs a copy of it on `tests/fixtures/world-min` (add a dungeon with its HTML map and a treasure hunt, list them), with a config next to the executable that has to be used instead of the built-in one. `python packaging/smoke_test.py dist/mcdungeon` |
| `archive.py` | Packs a build as `dist/mcdungeon-NAME-PLATFORM.zip` (Windows) or `.tar.gz` (macOS, Linux, keeping the executable's permissions). |
| `requirements.txt` | The PyInstaller version the builds use. |
| `configs-README` | Becomes `configs/README` in a build: how to override a built-in config. |
| `launcher.bat`, `launcher.command` | Double-click launchers that run interactive mode, for Windows and macOS. |
| `mcdungeon.ico` | The Windows executable's icon. |

## Files next to the executable come first

In a build, MCDungeon's own files are inside `_internal/`. A file named
relative to them, such as `configs/default.cfg` or `tables/fortunes.txt`,
is looked for next to the executable first (see `mcdungeon.SEARCH` and
`mcdungeon.find`), so a user's copy there overrides the built-in one. For
a folder (`tables/books/`), the user's folder replaces the built-in one
as a whole.

## The workflows

All of them build with `.github/workflows/build.yml`: build, smoke test,
archive and upload each platform's archive, with Python 3.15. Each
archive is an artifact of its own, uploaded as it is rather than zipped
again, and named after the file: `mcdungeon-NAME-PLATFORM.zip` or
`.tar.gz`.

| Workflow | When | Result |
|---|---|---|
| `build.yml` | By hand (Actions, build, Run workflow), on any branch, tag or commit | Artifacts, kept for 7 days (or as chosen) |
| `release.yml` | A tag `vVERSION` is pushed; the tag must match `mcdungeon.__version__` (`v26.4-1`) | A draft GitHub Release with the archives, `SHA256SUMS`, and the version's section of the CHANGELOG as its notes. Check it and publish it. |
| `nightly.yml` | Every night at 06:17 UTC, if `experimental` has changed since the last nightly; or by hand (with "force" to build anyway) | The rolling `nightly` pre-release, replaced each time; the `nightly` tag moves to the commit built |
| `pr-build.yml` | A pull request has the `build` label: when it is added, and on each push while it stays | Artifacts, kept for 7 days, and a comment on the PR linking to them |

GitHub runs scheduled workflows only from the default branch, so
`nightly.yml` has to be on `master` for the nightly builds to run (it
builds `experimental` either way). GitHub also turns schedules off in a
public repository with no activity for 60 days.

To release: set `RELEASE` in `src/mcdungeon/__init__.py` (and the date
in the CHANGELOG), commit, then tag and push:

```
$ git tag v26.4-1
$ git push origin v26.4-1
```

## Building locally

On the system to build for, from the repository root:

```
$ python3 -m pip install . -r packaging/requirements.txt
$ pyinstaller --noconfirm --clean packaging/mcdungeon.spec
$ python3 packaging/smoke_test.py dist/mcdungeon
```

## Signing

The builds aren't signed. macOS keeps a downloaded build from running
until the quarantine flag is removed (`xattr -dr com.apple.quarantine`
on the folder), and Windows SmartScreen warns before running it. Signing
and notarizing would need an Apple Developer ID and a Windows
code-signing certificate, kept as repository secrets and used in
`build.yml`.
