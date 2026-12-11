'''MCDungeon's HTML maps: one page per dungeon, which needs no other files.

Each level is drawn from above as squares in the colours the game uses
on its own maps. Looking down from the top of a level, the map shows the
first block that is not air, ceiling or hidden, so the walls and the
floors, and whatever stands on them, show through the ceiling. Blocks
further down are drawn darker. Blocks the game leaves off its maps
(torches, glass, rails ...) are drawn in their terminal map colour.

The page has a control to switch levels, zooms with the buttons or the
mouse wheel, and names the block under the pointer. Pointing at a chest
(or another container) or a spawner shows what is in it.

Blocks flagged blank (secret rooms and the works of secret doors) are
left empty, unless the page's "Show blank blocks" toggle is on. Hidden
blocks are always looked through.
'''

import html
import json

from mcdungeon import materials
from mcdungeon.utils import Vec

# How much darker each block down from the top of the level is drawn,
# and the darkest a block gets.
SHADE_STEP = 0.07
SHADE_MIN = 0.45


def color(mat):
    '''"#rrggbb" for a material on the map.'''
    if mat.rgb:
        return mat.rgb
    return materials.HTML_COLORS.get(mat.color_name, '#ffffff')


def level_cells(dungeon, level):
    '''The cells of a level, row by row from north to south: (material,
    depth below the top of the level, whether the block is blank), or None
    where there is no block.'''
    blocks = dungeon.blocks
    air = materials.get('minecraft:air')
    xs = dungeon.xsize * dungeon.room_size
    zs = dungeon.zsize * dungeon.room_size
    top = level * dungeon.room_height
    out = []
    for z in range(zs):
        row = []
        for x in range(xs):
            y = top
            while True:
                b = blocks.get(Vec(x, y, z))
                if b is None or not (b.hide or b.material in (air, materials._ceiling)):
                    break
                y += 1
            if b is None:
                row.append(None)
                continue
            mat = b.material
            if mat._meta:
                mat.update(x, y, z, xs, dungeon.levels * dungeon.room_height, zs)
            row.append((materials.get(mat.with_props(b.props)), y - top, bool(b.blank)))
        out.append(row)
    return out


def _short(name):
    return str(name).replace('minecraft:', '')


def _plain(text):
    '''The plain text of a text component (a string, a compound or a
    list of them).'''
    if isinstance(text, str):
        return str(text)
    if isinstance(text, list):
        return ''.join(_plain(t) for t in text)
    if isinstance(text, dict):
        return _plain(text.get('text', '')) + ''.join(_plain(t) for t in text.get('extra', []))
    return ''


def _levels(enchantments):
    # {id: level}, or {'levels': {id: level}} as some item files write it.
    if 'levels' in enchantments and isinstance(enchantments['levels'], dict):
        enchantments = enchantments['levels']
    return ', '.join('%s %d' % (_short(k), int(v)) for k, v in enchantments.items())


def item_text(item):
    '''A line describing an item stack: "3 × arrow", with its name,
    enchantments or potion.'''
    comps = item.get('components', {})
    line = '%d × %s' % (int(item.get('count', 1)), _short(item.get('id', '?')))
    name = comps.get('minecraft:custom_name')
    if name is not None and _plain(name):
        line += ' "%s"' % _plain(name)
    extra = []
    for key in ('minecraft:enchantments', 'minecraft:stored_enchantments'):
        if comps.get(key):
            extra.append(_levels(comps[key]))
    potion = comps.get('minecraft:potion_contents', {})
    if potion.get('potion'):
        extra.append(_short(potion['potion']))
    effects = [_short(e.get('id', '?')) for e in potion.get('custom_effects', [])]
    if effects:
        extra.append(', '.join(effects))
    if extra:
        line += ' (%s)' % '; '.join(extra)
    return line


def _mob(entity):
    line = _short(entity.get('id', '?'))
    name = entity.get('CustomName')
    if name is not None and _plain(name):
        line += ' "%s"' % _plain(name)
    return line


_TITLES = {'mob_spawner': 'Spawner'}


def _title(be_id):
    name = _short(be_id)
    return _TITLES.get(name, name.replace('_', ' ').capitalize())


def contents(tag):
    '''Lines describing what a block entity holds: the items in a
    container, the mobs a spawner spawns. None for other block entities.'''
    be_id = str(tag.get('id', ''))
    if 'spawner' in be_id:
        mobs = []
        entity = tag.get('SpawnData', {}).get('entity')
        if entity:
            mobs.append(_mob(entity))
        for p in tag.get('SpawnPotentials', []):
            entity = p.get('data', {}).get('entity')
            if entity and _mob(entity) not in mobs:
                mobs.append(_mob(entity))
        return [_title(be_id) + ':'] + (mobs or ['(nothing)'])
    if 'Items' in tag:
        items = sorted(tag['Items'], key=lambda i: int(i.get('Slot', 0)))
        title = _title(be_id)
        if tag.get('CustomName') is not None and _plain(tag['CustomName']):
            title += ' "%s"' % _plain(tag['CustomName'])
        return [title + ':'] + ([item_text(i) for i in items] or ['(empty)'])
    return None


def page(title, origin, levels, room_height=6, holds=()):
    '''The HTML page. ``origin`` is the world position of the dungeon's
    north-west top corner; ``levels`` a list of level_cells() results
    (cells may leave out the blank flag); ``holds``, for each level,
    {(x, z): lines} of what the block there holds (see contents()).

    Blank cells are drawn empty, and kept apart (in ``blank`` and
    ``blankContents``) for the page to show when asked.'''
    palette = []
    index = {}
    data = []
    blank = []
    width = len(levels[0][0]) if levels and levels[0] else 0
    height = len(levels[0]) if levels else 0
    for cells in levels:
        flat = []
        hidden = {}
        for row in cells:
            for cell in row:
                if cell is None:
                    flat.append(-1)
                    continue
                mat, depth = cell[:2]
                key = mat.state
                if key not in index:
                    index[key] = len(palette)
                    palette.append([color(mat), str(mat.state).replace('minecraft:', '')])
                value = index[key] * 64 + min(depth, 63)
                if len(cell) > 2 and cell[2]:
                    hidden[str(len(flat))] = value
                    value = -1
                flat.append(value)
        data.append(flat)
        blank.append(hidden)
    tips, blank_tips = [], []
    for level, held in enumerate(list(holds) or [{} for _ in levels]):
        shown, secret = {}, {}
        for (x, z), lines in sorted(held.items()):
            i = str(z * width + x)
            (secret if i in blank[level] else shown)[i] = lines
        tips.append(shown)
        blank_tips.append(secret)
    info = {'title': title, 'width': width, 'height': height, 'contents': tips,
            'blank': blank, 'blankContents': blank_tips,
            'origin': list(origin), 'palette': palette, 'levels': data,
            'roomHeight': room_height, 'shadeStep': SHADE_STEP, 'shadeMin': SHADE_MIN}
    # "</" can't appear inside the script element.
    blob = json.dumps(info, separators=(',', ':')).replace('</', '<\\/')
    return _PAGE.replace('__TITLE__', html.escape(title)).replace('__DATA__', blob)


def write(dungeon, filename):
    '''Write the map of a dungeon to ``filename``.'''
    pos = dungeon.position
    levels = [level_cells(dungeon, level) for level in range(dungeon.levels)]
    holds = []
    for level, cells in enumerate(levels):
        top = level * dungeon.room_height
        held = {}
        for z, row in enumerate(cells):
            for x, cell in enumerate(row):
                tag = cell and dungeon.tile_ents.get(Vec(x, top + cell[1], z))
                lines = tag and contents(tag)
                if lines:
                    held[(x, z)] = lines
        holds.append(held)
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(page(dungeon.dungeon_name, (pos.x, pos.y, pos.z), levels,
                     dungeon.room_height, holds))


_PAGE = '''<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>__TITLE__</title>
<style>
body { margin: 0; background: #222; color: #ddd; font: 14px sans-serif;
       display: flex; flex-direction: column; height: 100vh; }
#bar { padding: 6px 10px; background: #333; display: flex; gap: 10px;
       align-items: center; flex-wrap: wrap; }
#bar h1 { font-size: 16px; margin: 0 10px 0 0; }
#bar button, #bar select { font: inherit; }
#bar label { white-space: nowrap; }
#info { font-family: monospace; color: #bbb; }
#view { flex: 1; overflow: auto; }
canvas { display: block; image-rendering: pixelated; margin: 10px; }
#tip { position: fixed; display: none; pointer-events: none; z-index: 1;
       background: rgba(16, 0, 16, .94); border: 2px solid #2a0f5c; border-radius: 3px;
       padding: 5px 8px; font: 13px monospace; color: #eee; white-space: pre;
       max-width: 60vw; overflow: hidden; }
#tip b { color: #ffff55; font-weight: normal; }
</style></head><body>
<div id="bar">
 <h1>__TITLE__</h1>
 <label>Level <select id="level"></select></label>
 <button id="zoomout" title="Zoom out (-)">&minus;</button>
 <span id="zoom"></span>
 <button id="zoomin" title="Zoom in (+)">+</button>
 <label title="Secret rooms and the works of secret doors, which the map leaves empty (B)">
  <input type="checkbox" id="blank"> Show blank blocks</label>
 <span id="info"></span>
</div>
<div id="view"><canvas id="map"></canvas></div>
<div id="tip"></div>
<script>
const D = __DATA__;
const view = document.getElementById('view');
const canvas = document.getElementById('map');
const ctx = canvas.getContext('2d');
const levelSel = document.getElementById('level');
const info = document.getElementById('info');
const ZOOMS = [1, 2, 3, 4, 6, 8, 12, 16, 24, 32];
const blankBox = document.getElementById('blank');
let zoom = 4, level = 0, showBlank = false;

D.levels.forEach((_, i) => levelSel.add(new Option(i + 1, i)));

// The cell at index i of a level: palette index * 64 + depth, or -1.
function cell(l, i) {
  const b = D.blank[l][i];
  return showBlank && b !== undefined ? b : D.levels[l][i];
}

// Each level drawn once (for each setting of the toggle) at one pixel a
// block; zooming scales it.
const images = {};
function image(l) {
  const key = l + (showBlank ? 'b' : '');
  if (images[key]) return images[key];
  const img = new ImageData(D.width, D.height);
  for (let i = 0; i < D.width * D.height; i++) {
    const v = cell(l, i);
    if (v < 0) continue;
    const c = D.palette[v >> 6][0];
    const s = Math.max(D.shadeMin, 1 - D.shadeStep * (v & 63));
    img.data.set([parseInt(c.substr(1, 2), 16) * s, parseInt(c.substr(3, 2), 16) * s,
                  parseInt(c.substr(5, 2), 16) * s, 255], i * 4);
  }
  const off = document.createElement('canvas');
  off.width = D.width; off.height = D.height;
  off.getContext('2d').putImageData(img, 0, 0);
  return images[key] = off;
}

function draw() {
  canvas.width = D.width * zoom;
  canvas.height = D.height * zoom;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(image(level), 0, 0, canvas.width, canvas.height);
  if (zoom >= 8) {             // block grid, and room edges every 16
    ctx.lineWidth = 1;
    for (let i = 0; i <= Math.max(D.width, D.height); i++) {
      ctx.strokeStyle = i % 16 ? 'rgba(0,0,0,.25)' : 'rgba(255,255,255,.35)';
      ctx.beginPath();
      ctx.moveTo(i * zoom + .5, 0); ctx.lineTo(i * zoom + .5, canvas.height);
      ctx.moveTo(0, i * zoom + .5); ctx.lineTo(canvas.width, i * zoom + .5);
      ctx.stroke();
    }
  }
  document.getElementById('zoom').textContent = zoom + 'x';
}

// Zoom keeping the map point at (cx, cy) in the view where it was.
function setZoom(z, cx, cy) {
  z = Math.min(Math.max(z, ZOOMS[0]), ZOOMS[ZOOMS.length - 1]);
  if (z === zoom) return;
  if (cx === undefined) { cx = view.clientWidth / 2; cy = view.clientHeight / 2; }
  const mx = (view.scrollLeft + cx - canvas.offsetLeft) / zoom;
  const my = (view.scrollTop + cy - canvas.offsetTop) / zoom;
  zoom = z;
  draw();
  view.scrollLeft = mx * zoom + canvas.offsetLeft - cx;
  view.scrollTop = my * zoom + canvas.offsetTop - cy;
}
function step(dir, cx, cy) {
  const i = ZOOMS.indexOf(zoom) + dir;
  if (i >= 0 && i < ZOOMS.length) setZoom(ZOOMS[i], cx, cy);
}
function setLevel(l) {
  level = Math.min(Math.max(l, 0), D.levels.length - 1);
  levelSel.value = level;
  draw();
}

document.getElementById('zoomin').onclick = () => step(1);
document.getElementById('zoomout').onclick = () => step(-1);
levelSel.onchange = () => setLevel(+levelSel.value);
function setBlank(on) {
  showBlank = blankBox.checked = on;
  draw();
}
blankBox.onchange = () => setBlank(blankBox.checked);
view.addEventListener('wheel', e => {
  e.preventDefault();
  const r = view.getBoundingClientRect();
  step(e.deltaY < 0 ? 1 : -1, e.clientX - r.left, e.clientY - r.top);
}, {passive: false});
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'SELECT' || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === '+' || e.key === '=') step(1);
  else if (e.key === '-') step(-1);
  else if (e.key === 'PageUp') setLevel(level - 1);
  else if (e.key === 'PageDown') setLevel(level + 1);
  else if (e.key === 'b' || e.key === 'B') setBlank(!showBlank);
});

// Drag to pan.
let drag = null;
canvas.addEventListener('mousedown', e => {
  drag = [e.clientX, e.clientY, view.scrollLeft, view.scrollTop];
  e.preventDefault();
});
window.addEventListener('mouseup', () => drag = null);
window.addEventListener('mousemove', e => {
  if (drag) {
    view.scrollLeft = drag[2] - (e.clientX - drag[0]);
    view.scrollTop = drag[3] - (e.clientY - drag[1]);
  }
});

const tip = document.getElementById('tip');
function showTip(lines, e) {
  if (!lines || drag) { tip.style.display = 'none'; return; }
  tip.textContent = '';
  const head = document.createElement('b');
  head.textContent = lines[0];
  tip.append(head, '\\n' + lines.slice(1).join('\\n'));
  tip.style.display = 'block';
  // Beside the pointer, kept inside the window.
  const w = tip.offsetWidth, h = tip.offsetHeight;
  let x = e.clientX + 16, y = e.clientY + 16;
  if (x + w > window.innerWidth) x = Math.max(0, e.clientX - w - 16);
  if (y + h > window.innerHeight) y = Math.max(0, window.innerHeight - h);
  tip.style.left = x + 'px';
  tip.style.top = y + 'px';
}

canvas.addEventListener('mousemove', e => {
  const r = canvas.getBoundingClientRect();
  const x = Math.floor((e.clientX - r.left) / zoom);
  const z = Math.floor((e.clientY - r.top) / zoom);
  if (x < 0 || z < 0 || x >= D.width || z >= D.height) {
    info.textContent = ''; showTip(null); return;
  }
  const i = z * D.width + x;
  const v = cell(level, i);
  const secret = showBlank && D.blank[level][i] !== undefined;
  showTip((secret ? D.blankContents : D.contents)[level][i], e);
  const where = (D.origin[0] + x) + ' ' + (D.origin[2] + z);
  if (v < 0) { info.textContent = where; return; }
  const y = D.origin[1] - level * D.roomHeight - (v & 63);
  info.textContent = D.palette[v >> 6][1] + ' at ' + (D.origin[0] + x) + ' ' + y + ' ' +
                     (D.origin[2] + z);
});
canvas.addEventListener('mouseleave', () => { info.textContent = ''; showTip(null); });

// Start at the biggest zoom that fits the map in the window.
zoom = ZOOMS.filter(z => D.width * z + 20 <= view.clientWidth &&
                         D.height * z + 20 <= view.clientHeight).pop() || 1;
setLevel(0);
</script></body></html>
'''
