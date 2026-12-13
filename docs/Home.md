![MCDungeon](images/mcdungeon_logo_600x96.png)

> [!IMPORTANT]
> This wiki is currently for the EXPERIMENTAL branch only!

MCDungeon generates dungeons and treasure hunts in Minecraft (Java
Edition) worlds. 

# Quick Start

MCDungeon works with worlds from **Minecraft 26.3** up. There are two ways
to run it:

| | Stand-alone | Python |
|---|---|---|
| **For** | Most people | Developers, and systems without a stand-alone build |
| **Needs** | Nothing | Python 3.11 or newer, and git |
| **Runs as** | `./mcdungeon` (`mcdungeon.exe` on Windows) | `python3 mcdungeon.py` |

> [!CAUTION]
> MCDungeon writes into your world's files. **Back up the world first**,
> and close it in Minecraft (or stop the server) before adding or removing
> anything.

## Stand-alone

### 1. Download

Get the archive for your system from the
[releases page](https://github.com/orphu/mcdungeon/releases):

| System | Archive |
|---|---|
| Windows (x64) | `mcdungeon-VERSION-win-x64.zip` |
| macOS (Apple silicon) | `mcdungeon-VERSION-macos-arm64.tar.gz` |
| Linux (x64) | `mcdungeon-VERSION-linux-x64.tar.gz` |

> [!TIP]
> The **nightly** pre-release on the same page is built from the latest
> code, if you want to try what's new.

### 2. Unpack

Each archive holds one folder, `mcdungeon-VERSION`.

- **Windows:** right-click the `.zip`, choose **Extract All...**
- **macOS / Linux:**

  ```sh
  tar -xzf mcdungeon-VERSION-PLATFORM.tar.gz
  ```

The builds aren't signed, so the system warns about them the first time:

- **macOS:** remove the quarantine flag before the first run, or it won't
  start:

  ```sh
  xattr -dr com.apple.quarantine mcdungeon-VERSION
  ```

- **Windows:** when SmartScreen warns, choose **More info**, then
  **Run anyway**.

### 3. Run

- **Windows and macOS:** double-click `launcher` (`launcher.bat` or
  `launcher.command`) to start interactive mode.
- **Any system,** from a terminal in the unpacked folder:

  ```sh
  ./mcdungeon interactive
  ```

Interactive mode lists your worlds and walks you through adding, listing,
regenerating and deleting dungeons and treasure hunts.

## Python

### 1. Clone

```sh
git clone https://github.com/orphu/mcdungeon.git
cd mcdungeon
```

### 2. Install the requirements

MCDungeon needs [numpy](https://numpy.org) and
[PyYAML](https://pyyaml.org):

```sh
python3 -m pip install numpy pyyaml
```

> [!TIP]
> Or install MCDungeon itself, which installs the requirements and adds a
> `mcdungeon` command: `python3 -m pip install .` Use it in place of
> `python3 mcdungeon.py` below.

### 3. Run

```sh
python3 mcdungeon.py interactive
```

## More Examples

```sh
# A dry run: plan a 5x4x3 dungeon in the world "Dungeon" and draw it in
# the terminal, without changing the world.
python3 mcdungeon.py add Dungeon 5 4 3 --term 1

# Add five dungeons, from 4x4x5 to 6x6x8 rooms, and save them.
python3 mcdungeon.py add Dungeon 4-6 4-6 5-8 -n 5 --write

# List the dungeons in a world named "Dungeon"
python3 mcdungeon.py list Dungeon

# Add a 8x4x5 dungeon and create an html map
python3 mcdungeon.py add Dungeon 8 4 5 --write --html dungeon_map

# Add a treasure hunt of 4 steps, each 5 to 10 chunks from the last, and
# save it.
python3 mcdungeon.py addth Dungeon 5-10 4 --write

# Every command and option.
python3 mcdungeon.py --help
```
