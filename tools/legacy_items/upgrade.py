"""Upgrade the 1.12 oracle world with the 26.3 server and extract every case.

usage: python upgrade.py LEGACY_WORLD MANIFEST.json OUT.nbt
"""
import json, os, shutil, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
sys.path[:0] = [ROOT, os.path.join(ROOT, 'tools')]
from mcserver import MinecraftServer
from mcworld import World, nbt

src, manifest_path, out = sys.argv[1:4]
man = json.load(open(manifest_path))
work = tempfile.mkdtemp(prefix='mcd_oracle_')
shutil.copytree(src, os.path.join(work, 'legacy'))
with MinecraftServer(work, level_name='legacy', extra_args=['--forceUpgrade']) as srv:
    pass
# Load the oracle area as live chunks so block entities are re-saved by the
# game's own serializers (the upgrade alone leaves stale legacy fields).
xs = [v[0] for k in ('items', 'spawners', 'block_entities', 'entities') for v in man[k].values()]
zs = [v[2] for k in ('items', 'spawners', 'block_entities', 'entities') for v in man[k].values()]
with MinecraftServer(work, level_name='legacy') as srv2:
    import time
    m = srv2.command('forceload add %d %d %d %d' % (min(xs), min(zs), max(xs), max(zs)),
                     expect=r'[Mm]arked \d+ chunks|Too many')
    print('forceload:', m.group(0))
    time.sleep(10)
srv.log.extend(srv2.log)
problems = [p for p in srv.problems() if not any(b in p for b in ('OFFLINE', 'online-mode', 'make no attempt', 'hackers', 'codename'))]

result = nbt.Compound({'items': nbt.Compound(), 'spawners': nbt.Compound(),
                       'block_entities': nbt.Compound(), 'missing': nbt.List(subtype=nbt.String)})
with World(os.path.join(work, 'legacy'), readonly=True) as w:
    chests = {}
    for cid, (x, y, z, slot) in man['items'].items():
        be = chests.get((x, y, z))
        if be is None:
            be = chests[(x, y, z)] = w.block_entity(x, y, z)
        found = [it for it in be.get('Items', []) if 'Slot' in it and int(it['Slot']) == slot] if be else []
        if found:
            item = found[0]
            del item['Slot']
            result['items'][cid] = item
        else:
            result['missing'].append(nbt.String(cid))
    for kind in ('spawners', 'block_entities'):
        for cid, (x, y, z) in man[kind].items():
            be = w.block_entity(x, y, z)
            if be is None:
                result['missing'].append(nbt.String(cid))
                continue
            for k in ('x', 'y', 'z'):
                be.pop(k, None)
            be['block'] = nbt.String(str(w.get_block(x, y, z)))
            result[kind][cid] = be
    result['entities'] = nbt.Compound()
    want = set(man.get('entities', {}))
    seen_chunks = {(x >> 4, z >> 4) for (x, y, z) in man.get('entities', {}).values()}
    for cx in range(min(c[0] for c in seen_chunks) - 1, max(c[0] for c in seen_chunks) + 2):
        for cz in range(min(c[1] for c in seen_chunks) - 1, max(c[1] for c in seen_chunks) + 2):
            for e in w.entities(cx, cz):
                for t in e.get('Tags', []):
                    if str(t).startswith('oracle:') and str(t)[7:] in want:
                        result['entities'][str(t)[7:]] = e
    for cid in want - set(result['entities']):
        result['missing'].append(nbt.String('entity:' + cid))
nbt.save(result, out)
print('items %d, spawners %d, block entities %d, missing %d, server warnings %d'
      % (len(result['items']), len(result['spawners']), len(result['block_entities']),
         len(result['missing']), len(problems)))
import re as _re
details = []
for i, line in enumerate(srv.log):
    if 'Serialization errors' in line or 'Failed to read field' in line:
        for nxt in srv.log[i + 1:i + 4]:
            if not _re.match(r'^\[\d', nxt):
                details.append(nxt.strip())
from collections import Counter
for d, n in Counter(_re.sub(r'-?\d+', 'N', d)[:230] for d in details).most_common(40):
    print(n, d)
shutil.rmtree(work)
