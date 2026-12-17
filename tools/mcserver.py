"""Drive a local vanilla Minecraft server for tests and fixture generation.

The server runs offline, bound to 127.0.0.1, inside a scratch directory, and
is controlled through its console (stdin/stdout). It is used to:

* build fixture worlds with exactly known contents (/setblock, /summon ...)
* verify that chunks written by mcworld load cleanly and contain what we
  wrote (``execute if block``, ``data get``).

The server jar is located through the MCDUNGEON_SERVER_JAR environment
variable, defaulting to the recommended version's server (see
mcworld.version) where tools/fetch_server.py downloads it.
Tests of worlds newer than the recommended version use a second server:
the newest cached one whose worlds are newer than the recommended
version's, or MCDUNGEON_NEWER_SERVER_JAR (see newer_server_jar).
"""

import glob
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import threading
import time
import zipfile

from mcworld.version import RECOMMENDED_DATA_VERSION, RECOMMENDED_GAME_VERSION

CACHE = os.path.expanduser('~/.cache/mcdungeon-dev')


def cached_jar(version):
    """Where tools/fetch_server.py keeps a version's server jar."""
    return os.path.join(CACHE, 'server-%s' % version, 'server.jar')


DEFAULT_JAR = cached_jar(RECOMMENDED_GAME_VERSION)

#: Parts of the warnings the server logs because it runs offline
#: (online-mode=false), which problems() leaves out.
OFFLINE_NOTICES = ('OFFLINE', 'online-mode', 'make no attempt', 'hackers', 'codename')


def server_jar():
    """Path to the server jar, or None if it is not available."""
    jar = os.environ.get('MCDUNGEON_SERVER_JAR', DEFAULT_JAR)
    return jar if os.path.isfile(jar) else None


def jar_data_version(jar):
    """The data version of the worlds a server jar saves."""
    with zipfile.ZipFile(jar) as z:
        return json.loads(z.read('version.json'))['world_version']


def _newer(jar):
    try:
        return jar_data_version(jar) > RECOMMENDED_DATA_VERSION
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return False


def newer_server_jar():
    """Path to a server whose worlds are newer than the recommended
    version's, or None if there is none: MCDUNGEON_NEWER_SERVER_JAR if it
    is set, otherwise the newest such server in the cache (where
    tools/fetch_server.py puts them)."""
    jar = os.environ.get('MCDUNGEON_NEWER_SERVER_JAR')
    if jar is not None:
        return jar if os.path.isfile(jar) and _newer(jar) else None
    newer = [j for j in glob.glob(os.path.join(CACHE, 'server-*', 'server.jar')) if _newer(j)]
    return max(newer, key=jar_data_version) if newer else None


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


# Console lines look like: "[21:49:33] [Server thread/INFO]: message"
_LINE = re.compile(r'^\[[0-9:]+\] \[(?P<thread>[^/\]]+)/(?P<level>[A-Z]+)\]: (?P<msg>.*)$')


class ServerError(RuntimeError):
    pass


class MinecraftServer:
    """A vanilla server running in ``workdir``.

    Use as a context manager::

        with MinecraftServer(workdir, seed='mcdungeon') as srv:
            srv.command('setblock 0 64 0 minecraft:stone')
    """

    def __init__(self, workdir, level_name='world', seed=None, jar=None,
                 properties=None, memory='2G', extra_args=()):
        self.workdir = os.path.abspath(workdir)
        self.level_name = level_name
        self.seed = seed
        self.jar = jar or server_jar()
        if self.jar is None:
            raise ServerError('Minecraft server jar not found. Run tools/fetch_server.py '
                              'or set MCDUNGEON_SERVER_JAR.')
        self.properties = properties or {}
        self.memory = memory
        self.extra_args = list(extra_args)   # e.g. ['--forceUpgrade']
        self.proc = None
        self.log = []                  # every console line, in order
        self._lines = queue.Queue()    # lines not yet consumed by a wait

    # --- lifecycle ---

    def _write_config(self):
        os.makedirs(self.workdir, exist_ok=True)
        # Accepting the EULA was approved by the project owner for local,
        # offline test use only.
        with open(os.path.join(self.workdir, 'eula.txt'), 'w') as f:
            f.write('eula=true\n')
        props = {
            'level-name': self.level_name,
            'online-mode': 'false',
            'server-ip': '127.0.0.1',
            'server-port': str(_free_port()),
            'enable-rcon': 'false',
            'enable-query': 'false',
            'spawn-protection': '0',
            'view-distance': '4',
            'simulation-distance': '4',
            'sync-chunk-writes': 'true',
            'log-ips': 'false',
            # Keep ticking with no players connected; otherwise the server
            # pauses after a minute and stops lighting and loading chunks.
            'pause-when-empty-seconds': '-1',
        }
        if self.seed is not None:
            props['level-seed'] = str(self.seed)
        props.update(self.properties)
        with open(os.path.join(self.workdir, 'server.properties'), 'w') as f:
            for k, v in props.items():
                f.write('%s=%s\n' % (k, v))

    def _reader(self):
        for raw in self.proc.stdout:
            line = raw.rstrip('\n')
            self.log.append(line)
            self._lines.put(line)
        self._lines.put(None)  # EOF marker

    def start(self, timeout=300):
        self._write_config()
        self.proc = subprocess.Popen(
            ['java', '-Xmx' + self.memory, '-jar', self.jar, '--nogui'] + self.extra_args,
            cwd=self.workdir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1)
        threading.Thread(target=self._reader, daemon=True).start()
        self.wait_for(r'Done \([0-9.]+s\)!', timeout=timeout)
        return self

    def stop(self, timeout=120):
        if self.proc is None or self.proc.poll() is not None:
            return
        self.command('save-all flush', expect=r'Saved the game', timeout=timeout)
        self._send('stop')
        try:
            self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            raise ServerError('Server did not stop in time')

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.stop()
        elif self.proc is not None and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()

    # --- console ---

    def _send(self, cmd):
        if self.proc is None or self.proc.poll() is not None:
            raise ServerError('Server is not running')
        self.proc.stdin.write(cmd + '\n')
        self.proc.stdin.flush()

    def wait_for(self, pattern, timeout=60):
        """Consume console lines until one's message matches ``pattern``.
        Returns the regex match."""
        rx = re.compile(pattern)
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ServerError('Timed out waiting for %r. Last lines:\n%s'
                                  % (pattern, '\n'.join(self.log[-15:])))
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                continue
            if line is None:
                raise ServerError('Server exited while waiting for %r. Last lines:\n%s'
                                  % (pattern, '\n'.join(self.log[-30:])))
            m = _LINE.match(line)
            msg = m.group('msg') if m else line
            hit = rx.search(msg)
            if hit:
                return hit

    # Console feedback that means a command was rejected.
    COMMAND_ERRORS = (r'Unknown or incomplete command|Incorrect argument|Failed to parse|'
                      r'Expected |Invalid |Unknown (block|item|entity)|<--\[HERE\]')

    def command(self, cmd, expect=None, timeout=60):
        """Run a console command. If ``expect`` is given, wait for a console
        line matching it and return the match; otherwise return the next
        console line produced (the command's feedback). Raises ServerError if
        the server rejects the command."""
        # Drain stale lines so the response we read belongs to this command.
        while True:
            try:
                if self._lines.get_nowait() is None:
                    raise ServerError('Server has exited')
            except queue.Empty:
                break
        self._send(cmd)
        if expect is None:
            return self.wait_for(r'.', timeout=timeout)
        m = self.wait_for('(?:%s)|(?P<_cmd_error>%s)' % (expect, self.COMMAND_ERRORS),
                          timeout=timeout)
        if m.group('_cmd_error'):
            raise ServerError('Command rejected: %s\n  %s' % (cmd, self.log[-1]))
        return m

    def wait_ticks(self, ticks):
        """Wait until the game has run ``ticks`` more game ticks."""
        def now():
            return int(self.command('time query gametime', expect=r'time is (\d+)').group(1))
        end = now() + ticks
        while now() < end:
            time.sleep(0.2)

    def block_is(self, x, y, z, state):
        """True if the block at x, y, z matches ``state`` (a block state
        string such as 'minecraft:oak_stairs[facing=east]')."""
        m = self.command('execute if block %d %d %d %s' % (x, y, z, state),
                         expect=r'Test (passed|failed)')
        return m.group(1) == 'passed'

    def problems(self):
        """Console lines at WARN or ERROR level, which after loading
        externally written chunks usually indicate a format problem. The
        warnings about running offline, which this class asks for, are
        left out."""
        out = []
        for line in self.log:
            m = _LINE.match(line)
            if (m and m.group('level') in ('WARN', 'ERROR')
                    and not any(n in line for n in OFFLINE_NOTICES)):
                out.append(line)
        return out

    @property
    def world_dir(self):
        return os.path.join(self.workdir, self.level_name)


def full_chunks(world_dir, chunks, dimension='minecraft:overworld'):
    """The chunks, of the (cx, cz) given, that are saved fully generated
    in ``world_dir`` (in ``dimension``), read while a server may be running
    there.

    The server writes chunks whenever it likes, even between save-all
    commands, so a read can catch one half written (a bad length, or data
    that won't decompress). Any chunk that fails to read counts as not
    finished; check again later, and read the world once more after the
    server stops, when an error is real."""
    from mcworld import World
    out = set()
    with World(world_dir, dimension=dimension, readonly=True) as w:
        for c in chunks:
            try:
                if w.has_chunk(*c) and w.read_chunk(*c).is_full:
                    out.add(c)
            except Exception:
                pass
    return out


def install_world(src, workdir, level_name='world'):
    """Copy an existing world into a server work directory."""
    dst = os.path.join(workdir, level_name)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    for name in ('session.lock',):
        p = os.path.join(dst, name)
        if os.path.exists(p):
            os.remove(p)
    return dst
