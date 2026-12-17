"""Download the official Minecraft server jar used for tests.

Fetches the version from Mojang's version manifest and verifies the jar's
SHA-1 against it. Running the server requires accepting Mojang's EULA
(https://aka.ms/MinecraftEULA); tools/mcserver.py does so for local, offline
test use.

Usage:
    python tools/fetch_server.py [VERSION]

VERSION defaults to the recommended version (see mcworld.version).
"""

import hashlib
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'src')]
from mcserver import RECOMMENDED_GAME_VERSION, cached_jar  # noqa: E402

MANIFEST = 'https://piston-meta.mojang.com/mc/game/version_manifest_v2.json'


def fetch(url):
    with urllib.request.urlopen(url) as r:
        return r.read()


def sha1(data):
    return hashlib.sha1(data).hexdigest()


def download(version):
    """The path of the server jar for ``version``, downloading it into the
    cache first if it is missing or does not match Mojang's checksum."""
    dest = cached_jar(version)
    dest_dir = os.path.dirname(dest)

    manifest = json.loads(fetch(MANIFEST))
    entry = next((v for v in manifest['versions'] if v['id'] == version), None)
    if entry is None:
        sys.exit('Version %s not found in the manifest' % version)
    meta_raw = fetch(entry['url'])
    if sha1(meta_raw) != entry['sha1']:
        sys.exit('Version metadata checksum mismatch')
    server = json.loads(meta_raw)['downloads']['server']

    if os.path.isfile(dest) and sha1(open(dest, 'rb').read()) == server['sha1']:
        print('Already present: %s' % dest)
        return dest
    jar = fetch(server['url'])
    if sha1(jar) != server['sha1']:
        sys.exit('Server jar checksum mismatch')
    os.makedirs(dest_dir, exist_ok=True)
    with open(dest, 'wb') as f:
        f.write(jar)
    print('Downloaded %s (%d bytes) to %s' % (version, len(jar), dest))
    return dest


def main():
    download(sys.argv[1] if len(sys.argv) > 1 else RECOMMENDED_GAME_VERSION)


if __name__ == '__main__':
    main()
