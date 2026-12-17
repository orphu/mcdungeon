"""Named Binary Tag (NBT) reading and writing for Minecraft Java Edition.

Tag values are subclasses of the matching Python types, so they behave like
ordinary ints, floats, strings, lists and dicts while remembering their exact
NBT type for writing::

    c = Compound()
    c['count'] = Int(3)
    c['id'] = String('minecraft:stone')
    c['count'] + 1          # -> 4 (a plain int)

Arrays (byte, int and long arrays) are big-endian numpy arrays.

Writing a plain Python int, float, str, list or dict raises TypeError: the
NBT type would otherwise be a guess (is 5 a byte, a short or an int?), and a
wrong guess produces data the game silently rejects or misreads.
"""

import gzip
import io
import re
import struct
import zlib

import numpy

__all__ = [
    'Tag', 'Byte', 'Short', 'Int', 'Long', 'Float', 'Double', 'String',
    'ByteArray', 'IntArray', 'LongArray', 'List', 'Compound',
    'NBTError', 'read', 'write', 'load', 'save', 'loads', 'dumps', 'to_snbt',
    'from_snbt', 'load_snbt', 'save_snbt',
]


class NBTError(ValueError):
    pass


# Tag ids, as used on disk.
TAG_END = 0
TAG_BYTE = 1
TAG_SHORT = 2
TAG_INT = 3
TAG_LONG = 4
TAG_FLOAT = 5
TAG_DOUBLE = 6
TAG_BYTE_ARRAY = 7
TAG_STRING = 8
TAG_LIST = 9
TAG_COMPOUND = 10
TAG_INT_ARRAY = 11
TAG_LONG_ARRAY = 12


class Tag:
    """Marker base class for all NBT tag types."""
    __slots__ = ()
    tag_id = None


# --- numeric tags ---

class _IntTag(Tag, int):
    __slots__ = ()
    bits = None

    def __new__(cls, value=0):
        v = int.__new__(cls, value)
        lo = -(1 << (cls.bits - 1))
        hi = (1 << (cls.bits - 1)) - 1
        if not lo <= v <= hi:
            raise OverflowError('%d out of range for %s' % (v, cls.__name__))
        return v

    def __repr__(self):
        return '%s(%d)' % (type(self).__name__, int(self))


class Byte(_IntTag):
    __slots__ = ()
    tag_id = TAG_BYTE
    bits = 8


class Short(_IntTag):
    __slots__ = ()
    tag_id = TAG_SHORT
    bits = 16


class Int(_IntTag):
    __slots__ = ()
    tag_id = TAG_INT
    bits = 32


class Long(_IntTag):
    __slots__ = ()
    tag_id = TAG_LONG
    bits = 64


class Float(Tag, float):
    __slots__ = ()
    tag_id = TAG_FLOAT

    def __repr__(self):
        return 'Float(%r)' % float(self)


class Double(Tag, float):
    __slots__ = ()
    tag_id = TAG_DOUBLE

    def __repr__(self):
        return 'Double(%r)' % float(self)


class String(Tag, str):
    __slots__ = ()
    tag_id = TAG_STRING

    def __repr__(self):
        return 'String(%s)' % str.__repr__(self)


# --- array tags ---

class _ArrayTag(Tag, numpy.ndarray):
    dtype_str = None

    def __new__(cls, data=()):
        return numpy.asarray(data, dtype=cls.dtype_str).view(cls)

    def __array_finalize__(self, obj):
        pass

    def __eq__(self, other):
        # Whole-array equality, so tags compare like other values.
        return (isinstance(other, numpy.ndarray) and self.shape == other.shape
                and bool(numpy.array_equal(self, other)))

    def __ne__(self, other):
        return not self.__eq__(other)

    __hash__ = None

    def __repr__(self):
        return '%s(len=%d)' % (type(self).__name__, self.size)


class ByteArray(_ArrayTag):
    tag_id = TAG_BYTE_ARRAY
    dtype_str = '>i1'


class IntArray(_ArrayTag):
    tag_id = TAG_INT_ARRAY
    dtype_str = '>i4'


class LongArray(_ArrayTag):
    tag_id = TAG_LONG_ARRAY
    dtype_str = '>i8'


# --- container tags ---

class List(Tag, list):
    """A list of tags that all share one type.

    ``subtype`` is the tag class of the elements. It is taken from the first
    element when not given, and is needed to write an empty list faithfully.
    """
    tag_id = TAG_LIST

    def __init__(self, items=(), subtype=None):
        list.__init__(self, items)
        if subtype is None and len(self):
            subtype = type(self[0])
        self.subtype = subtype

    def __repr__(self):
        name = self.subtype.__name__ if self.subtype else 'End'
        return 'List[%s](%s)' % (name, list.__repr__(self))


class Compound(Tag, dict):
    """A mapping of names to tags."""
    tag_id = TAG_COMPOUND

    def __repr__(self):
        return 'Compound(%s)' % dict.__repr__(self)


_CLASSES = {c.tag_id: c for c in (Byte, Short, Int, Long, Float, Double, String,
                                   ByteArray, IntArray, LongArray, List, Compound)}


# --- modified UTF-8 ---
#
# Java writes strings in "modified UTF-8": U+0000 is the two bytes C0 80, and
# characters outside the BMP are written as a UTF-16 surrogate pair, each
# half encoded separately (CESU-8). Plain UTF-8 is used whenever possible.

def _decode_mutf8(b):
    if b'\xc0\x80' not in b and b'\xed' not in b:
        return b.decode('utf-8')
    s = b.replace(b'\xc0\x80', b'\x00').decode('utf-8', 'surrogatepass')
    # Join surrogate pairs into real characters.
    return s.encode('utf-16-le', 'surrogatepass').decode('utf-16-le')


def _encode_mutf8(s):
    if '\x00' not in s and (not s or max(s) < '\U00010000'):
        return s.encode('utf-8')
    units = s.encode('utf-16-le', 'surrogatepass')
    halves = ''.join(chr(int.from_bytes(units[i:i + 2], 'little'))
                     for i in range(0, len(units), 2))
    return halves.encode('utf-8', 'surrogatepass').replace(b'\x00', b'\xc0\x80')


# --- reading ---

_S_BYTE = struct.Struct('>b')
_S_SHORT = struct.Struct('>h')
_S_USHORT = struct.Struct('>H')
_S_INT = struct.Struct('>i')
_S_LONG = struct.Struct('>q')
_S_FLOAT = struct.Struct('>f')
_S_DOUBLE = struct.Struct('>d')


class _Reader:
    __slots__ = ('buf', 'pos')

    def __init__(self, buf):
        self.buf = memoryview(buf)
        self.pos = 0

    def unpack(self, st):
        try:
            (v,) = st.unpack_from(self.buf, self.pos)
        except struct.error:
            raise NBTError('Unexpected end of NBT data at offset %d' % self.pos)
        self.pos += st.size
        return v

    def string(self):
        n = self.unpack(_S_USHORT)
        end = self.pos + n
        if end > len(self.buf):
            raise NBTError('Unexpected end of NBT data in string')
        s = _decode_mutf8(bytes(self.buf[self.pos:end]))
        self.pos = end
        return s

    def array(self, cls, itemsize):
        n = self.unpack(_S_INT)
        if n < 0:
            raise NBTError('Negative array length')
        end = self.pos + n * itemsize
        if end > len(self.buf):
            raise NBTError('Unexpected end of NBT data in array')
        a = numpy.frombuffer(self.buf[self.pos:end], dtype=cls.dtype_str).copy().view(cls)
        self.pos = end
        return a

    def payload(self, tag_id):
        if tag_id == TAG_COMPOUND:
            out = Compound()
            while True:
                t = self.unpack(_S_BYTE)
                if t == TAG_END:
                    return out
                name = self.string()
                out[name] = self.payload(t)
        if tag_id == TAG_STRING:
            return String(self.string())
        if tag_id == TAG_INT:
            return Int(self.unpack(_S_INT))
        if tag_id == TAG_BYTE:
            return Byte(self.unpack(_S_BYTE))
        if tag_id == TAG_LIST:
            sub = self.unpack(_S_BYTE)
            n = self.unpack(_S_INT)
            if sub == TAG_END:
                if n > 0:
                    raise NBTError('Non-empty list of TAG_End')
                return List(subtype=None)
            if sub not in _CLASSES:
                raise NBTError('Unknown tag type %d in list' % sub)
            return List([self.payload(sub) for _ in range(n)], subtype=_CLASSES[sub])
        if tag_id == TAG_LONG:
            return Long(self.unpack(_S_LONG))
        if tag_id == TAG_SHORT:
            return Short(self.unpack(_S_SHORT))
        if tag_id == TAG_FLOAT:
            return Float(self.unpack(_S_FLOAT))
        if tag_id == TAG_DOUBLE:
            return Double(self.unpack(_S_DOUBLE))
        if tag_id == TAG_LONG_ARRAY:
            return self.array(LongArray, 8)
        if tag_id == TAG_INT_ARRAY:
            return self.array(IntArray, 4)
        if tag_id == TAG_BYTE_ARRAY:
            return self.array(ByteArray, 1)
        raise NBTError('Unknown tag type %d' % tag_id)


def read(data):
    """Parse uncompressed NBT bytes. Returns ``(root_name, root_tag)``."""
    r = _Reader(data)
    t = r.unpack(_S_BYTE)
    if t != TAG_COMPOUND:
        raise NBTError('Root tag is not a compound (type %d)' % t)
    name = r.string()
    return name, r.payload(t)


def loads(data):
    """Parse NBT bytes that may be gzip- or zlib-compressed. Returns the root
    compound; the root name is available as its ``root_name`` attribute."""
    data = _decompress(data)
    name, root = read(data)
    root.root_name = name
    return root


def load(path):
    """Read an NBT file (gzip, zlib or uncompressed)."""
    with open(path, 'rb') as f:
        return loads(f.read())


def _decompress(data):
    if data[:2] == b'\x1f\x8b':
        return gzip.decompress(data)
    if data[:1] == b'\x78':
        try:
            return zlib.decompress(data)
        except zlib.error:
            pass
    return data


# --- writing ---

def _type_error(value, where):
    raise TypeError('%s: %r is a plain %s, not an NBT tag. Wrap it in the '
                    'intended type (Byte, Int, String, ...).'
                    % (where, value, type(value).__name__))


class _Writer:
    __slots__ = ('out',)

    def __init__(self):
        self.out = io.BytesIO()

    def string(self, s):
        b = _encode_mutf8(s)
        if len(b) > 0xFFFF:
            raise NBTError('String too long for NBT (%d bytes)' % len(b))
        self.out.write(_S_USHORT.pack(len(b)))
        self.out.write(b)

    def payload(self, tag, where):
        w = self.out.write
        tid = getattr(tag, 'tag_id', None)
        if tid is None:
            _type_error(tag, where)
        if tid == TAG_COMPOUND:
            for k, v in tag.items():
                vt = getattr(v, 'tag_id', None)
                if vt is None:
                    _type_error(v, '%s.%s' % (where, k))
                w(_S_BYTE.pack(vt))
                self.string(k)
                self.payload(v, '%s.%s' % (where, k))
            w(b'\x00')
        elif tid == TAG_STRING:
            self.string(tag)
        elif tid in (TAG_BYTE, TAG_SHORT, TAG_INT, TAG_LONG, TAG_FLOAT, TAG_DOUBLE):
            st = {TAG_BYTE: _S_BYTE, TAG_SHORT: _S_SHORT, TAG_INT: _S_INT,
                  TAG_LONG: _S_LONG, TAG_FLOAT: _S_FLOAT, TAG_DOUBLE: _S_DOUBLE}[tid]
            w(st.pack(tag))
        elif tid == TAG_LIST:
            sub = tag.subtype
            if sub is None and len(tag):
                sub = type(tag[0])
            if len(tag) == 0:
                w(_S_BYTE.pack(sub.tag_id if sub is not None else TAG_END))
                w(_S_INT.pack(0))
                return
            sid = getattr(sub, 'tag_id', None)
            if sid is None:
                _type_error(tag[0], where + '[0]')
            w(_S_BYTE.pack(sid))
            w(_S_INT.pack(len(tag)))
            for i, item in enumerate(tag):
                if getattr(item, 'tag_id', None) != sid:
                    raise TypeError('%s[%d]: %r does not match list type %s'
                                    % (where, i, item, sub.__name__))
                self.payload(item, '%s[%d]' % (where, i))
        elif tid in (TAG_BYTE_ARRAY, TAG_INT_ARRAY, TAG_LONG_ARRAY):
            a = numpy.ascontiguousarray(tag, dtype=type(tag).dtype_str).ravel()
            w(_S_INT.pack(a.size))
            w(a.tobytes())
        else:
            raise NBTError('Cannot write tag type %r' % tid)


def write(root, name=''):
    """Serialize a root compound to uncompressed NBT bytes."""
    if not isinstance(root, Compound):
        raise TypeError('Root tag must be a Compound')
    wr = _Writer()
    wr.out.write(_S_BYTE.pack(TAG_COMPOUND))
    wr.string(name)
    wr.payload(root, name or '<root>')
    return wr.out.getvalue()


def dumps(root, compression='gzip', name=None):
    """Serialize a root compound. ``compression`` is 'gzip', 'zlib' or None."""
    if name is None:
        name = getattr(root, 'root_name', '')
    data = write(root, name)
    if compression == 'gzip':
        return gzip.compress(data, mtime=0)
    if compression == 'zlib':
        return zlib.compress(data)
    if compression is None:
        return data
    raise ValueError('Unknown compression %r' % compression)


def save(root, path, compression='gzip'):
    """Write an NBT file atomically (write to a temp file, then rename)."""
    import os
    data = dumps(root, compression)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# --- SNBT (the text form used in commands) ---

_BARE = re.compile(r'^[A-Za-z0-9_\-.+]+$')
_SUFFIX = {Byte: 'b', Short: 's', Long: 'L', Float: 'f', Double: 'd'}
_ARRAY_PREFIX = {ByteArray: 'B', IntArray: 'I', LongArray: 'L'}


def _snbt_string(s):
    return '"%s"' % s.replace('\\', '\\\\').replace('"', '\\"')


def _snbt_key(k):
    # Keys that look like numbers are fine bare too, but quote anything the
    # parser could misread.
    return k if _BARE.match(k) else _snbt_string(k)


def _snbt_float(v):
    r = repr(float(v))
    if r in ('inf', '-inf', 'nan'):
        raise NBTError('SNBT cannot hold %s' % r)
    return r


def to_snbt(tag, indent=None, width=78):
    """The SNBT text of a tag, as commands (/summon, /fill, /data ...) take
    it: ``{id:"minecraft:arrow",pickup:2b,Motion:[0.0d,0.2d,1.0d]}``.

    With ``indent`` (a number of spaces), the text is laid out for people
    to read and edit: compounds and lists that don't fit on one line of
    ``width`` characters get one entry per line."""
    if indent is not None:
        return _pretty(tag, 0, indent, width)
    return _compact(tag)


def _compact(tag, sep=',', colon=':'):
    t = type(tag)
    if t in (Byte, Short, Int, Long):
        return '%d%s' % (int(tag), _SUFFIX.get(t, ''))
    if t in (Float, Double):
        return _snbt_float(tag) + _SUFFIX[t]
    if t is String:
        return _snbt_string(tag)
    if t in _ARRAY_PREFIX:
        return '[%s;%s%s]' % (_ARRAY_PREFIX[t], sep[1:], sep.join(
            '%d%s' % (int(v), {ByteArray: 'b', LongArray: 'L'}.get(t, '')) for v in tag))
    if t is List:
        return '[%s]' % sep.join(_compact(v, sep, colon) for v in tag)
    if t is Compound:
        return '{%s}' % sep.join('%s%s%s' % (_snbt_key(k), colon, _compact(v, sep, colon))
                                 for k, v in tag.items())
    _type_error(tag, '<snbt>')


def _pretty(tag, level, indent, width, lead=0):
    '''``lead`` is how much of the line comes before the tag (its key).'''
    flat = _compact(tag, ', ', ': ')
    if type(tag) not in (List, Compound) or not len(tag) or \
            level * indent + lead + len(flat) <= width:
        return flat
    pad = ' ' * (indent * (level + 1))
    if type(tag) is List:
        lines = [pad + _pretty(v, level + 1, indent, width) for v in tag]
        open_, close = '[', ']'
    else:
        lines = []
        for k, v in tag.items():
            key = '%s: ' % _snbt_key(k)
            lines.append(pad + key + _pretty(v, level + 1, indent, width, len(key)))
        open_, close = '{', '}'
    return '%s\n%s\n%s%s' % (open_, ',\n'.join(lines), ' ' * (indent * level), close)


# Reading SNBT. The grammar is the game's: compounds {key: value, ...},
# lists [a, b], typed arrays [B; ...] [I; ...] [L; ...], quoted strings
# ("..." or '...'), and bare words, which are numbers when they look like
# one (1b 2s 3 4L 5.0f 6.0 7d, true and false as bytes) and strings when not.

_INT_RE = re.compile(r'[-+]?[0-9]+([bBsSlLiI]?)\Z')
_FLOAT_RE = re.compile(r'[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?([fFdD]?)\Z')
_INT_TYPES = {'': Int, 'i': Int, 'b': Byte, 's': Short, 'l': Long}
_INT_RANGES = {Byte: 8, Short: 16, Int: 32, Long: 64}
_BARE_CHAR = re.compile(r'[A-Za-z0-9_\-.+]+')
_ESCAPES = {'\\': '\\', '"': '"', "'": "'", 'n': '\n', 't': '\t', 'r': '\r',
            'b': '\b', 'f': '\f', 's': ' '}
_ARRAY_TYPES = {'B': ByteArray, 'I': IntArray, 'L': LongArray}


class _SnbtReader:
    def __init__(self, text):
        self.text = text
        self.i = 0

    def error(self, msg):
        line = self.text.count('\n', 0, self.i) + 1
        col = self.i - (self.text.rfind('\n', 0, self.i) + 1) + 1
        raise NBTError('SNBT line %d, column %d: %s' % (line, col, msg))

    def ws(self):
        while self.i < len(self.text) and self.text[self.i].isspace():
            self.i += 1

    def peek(self):
        self.ws()
        return self.text[self.i] if self.i < len(self.text) else ''

    def expect(self, c):
        if self.peek() != c:
            self.error('expected %r, found %r' % (c, self.peek() or 'end of text'))
        self.i += 1

    def value(self):
        c = self.peek()
        if c == '{':
            return self.compound()
        if c == '[':
            return self.list()
        if c in ('"', "'"):
            return String(self.quoted())
        word = self.bare()
        if not word:
            self.error('expected a value, found %r' % (c or 'end of text'))
        return _bare_value(word, self)

    def bare(self):
        self.ws()
        m = _BARE_CHAR.match(self.text, self.i)
        if not m:
            return ''
        self.i = m.end()
        return m.group()

    def quoted(self):
        q = self.text[self.i]
        self.i += 1
        out = []
        while True:
            if self.i >= len(self.text):
                self.error('unterminated string')
            c = self.text[self.i]
            self.i += 1
            if c == q:
                return ''.join(out)
            if c != '\\':
                out.append(c)
                continue
            e = self.text[self.i:self.i + 1]
            self.i += 1
            if e in _ESCAPES:
                out.append(_ESCAPES[e])
            elif e in ('x', 'u', 'U'):
                n = {'x': 2, 'u': 4, 'U': 8}[e]
                digits = self.text[self.i:self.i + n]
                if len(digits) != n or not all(d in '0123456789abcdefABCDEF' for d in digits):
                    self.error('bad \\%s escape' % e)
                out.append(chr(int(digits, 16)))
                self.i += n
            else:
                self.error('unknown escape \\%s' % e)

    def key(self):
        if self.peek() in ('"', "'"):
            return self.quoted()
        word = self.bare()
        if not word:
            self.error('expected a key, found %r' % (self.peek() or 'end of text'))
        return word

    def compound(self):
        self.expect('{')
        out = Compound()
        while self.peek() != '}':
            k = self.key()
            if k in out:
                self.error('key %r given twice' % k)
            self.expect(':')
            out[k] = self.value()
            if self.peek() != ',':
                break
            self.i += 1
        self.expect('}')
        return out

    def list(self):
        self.expect('[')
        # A typed array: [B; ...], [I; ...] or [L; ...]
        m = re.compile(r'\s*([BIL])\s*;').match(self.text, self.i)
        if m:
            self.i = m.end()
            return self.array(_ARRAY_TYPES[m.group(1)])
        items = []
        while self.peek() != ']':
            items.append(self.value())
            if self.peek() != ',':
                break
            self.i += 1
        self.expect(']')
        if len({type(v) for v in items}) > 1:
            self.error('list mixes %s' % ' and '.join(sorted({type(v).__name__ for v in items})))
        return List(items, subtype=type(items[0]) if items else None)

    def array(self, cls):
        want = {ByteArray: Byte, IntArray: Int, LongArray: Long}[cls]
        values = []
        while self.peek() != ']':
            v = self.value()
            # Elements are the array's type, or plain ints that fit it.
            if type(v) not in (want, Int):
                self.error('%s holds %s values, not %s' % (cls.__name__, want.__name__,
                                                          type(v).__name__))
            bits = _INT_RANGES[want]
            if not -(1 << (bits - 1)) <= int(v) < 1 << (bits - 1):
                self.error('%d is out of range for %s' % (int(v), cls.__name__))
            values.append(int(v))
            if self.peek() != ',':
                break
            self.i += 1
        self.expect(']')
        return cls(values)


def _bare_value(word, reader):
    low = word.lower()
    if low in ('true', 'false'):
        return Byte(low == 'true')
    m = _INT_RE.match(word)
    if m:
        cls = _INT_TYPES[m.group(1).lower()]
        v = int(word[:len(word) - len(m.group(1))])
        bits = _INT_RANGES[cls]
        if not -(1 << (bits - 1)) <= v < 1 << (bits - 1):
            reader.error('%s is out of range for %s' % (word, cls.__name__))
        return cls(v)
    m = _FLOAT_RE.match(word)
    if m and (m.group(1) or '.' in word or 'e' in low):
        cls = Float if m.group(1).lower() == 'f' else Double
        return cls(float(word[:len(word) - len(m.group(1))]))
    return String(word)


def from_snbt(text):
    """The tag an SNBT text holds (the inverse of to_snbt)."""
    reader = _SnbtReader(text)
    tag = reader.value()
    if reader.peek():
        reader.error('unexpected %r after the value' % reader.peek())
    return tag


def load_snbt(path):
    """The tag in an SNBT text file."""
    with open(path, encoding='utf-8') as f:
        text = f.read()
    try:
        return from_snbt(text)
    except NBTError as e:
        raise NBTError('%s: %s' % (path, e)) from None


def save_snbt(tag, path, indent=2):
    """Write a tag to a text file as SNBT, laid out for editing."""
    with open(path, 'w', encoding='utf-8') as f:
        f.write(to_snbt(tag, indent=indent) + '\n')
