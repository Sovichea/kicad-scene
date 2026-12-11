"""Lazy, identity-pinned catalog readers for the Python engineering runtime."""
from __future__ import annotations

from collections import OrderedDict
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit, urljoin
from urllib.request import urlopen

from . import library

MAX_BYTES = 256 * 1024 * 1024
CATALOGS = {
    'library': ('https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/',
                '2775124082b4807012d6111788fac5283e4b1179f059afcdbffa5057322c3810',
                'f057384abc6dd7526a3b84edc27645fd60c4169f3021938c3ffa9619831f4208'),
    'reference': ('https://raw.githubusercontent.com/Sovichea/kicad-scene-reference/2d8bf94ee2e8ce9b8dffe72c4ff7414b171726e2/catalog/v1/expanded-2026-12-r2/',
                  'a8148e0a3e4d8df7d8370294bb1a0d0899eb8f4d09f3e0a329a7a052ac0b7264',
                  '365aa9c7ee0b57f2ee235469a60654970f07857cd73aa94334048407bf8bfa85'),
}


class CatalogError(ValueError):
    pass


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def _safe(rel):
    if not isinstance(rel, str) or not re.fullmatch(r'[A-Za-z0-9_.+/-]+', rel) or any(p in ('', '.', '..') for p in rel.split('/')):
        raise CatalogError('unsafe catalog path')
    return rel


def _read_bounded(file):
    raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise CatalogError('catalog payload exceeds size limit')
    return raw


def _local(root, rel):
    path = (root / _safe(rel)).resolve()
    if not path.is_relative_to(root.resolve()):
        raise CatalogError('catalog path escapes package')
    with path.open('rb') as f:
        return _read_bounded(f)


class _Source:
    def __init__(self, kind, source, package_id, cache=None):
        self.root = None
        if re.match(r'https?://', source, flags=re.I):
            url = urlsplit(source)
            if url.scheme != 'https' or not url.netloc or url.query or url.fragment or url.username or url.password:
                raise CatalogError('catalog requires an HTTPS package URL')
            self.url = source.removesuffix('manifest.json').rstrip('/') + '/'
            cache = Path(cache or os.environ.get('KICAD_SCENE_CATALOG_CACHE') or Path.cwd() / 'outputs/catalog-cache')
            self.cache = cache / kind / _sha((self.url + '|' + (package_id or '')).encode())
        else:
            root = Path(source).expanduser().resolve()
            if root.name in ('manifest.json', 'latest.json'):
                root = root.parent
            if not (root / 'manifest.json').is_file():
                if not (root / 'latest.json').is_file():
                    root = root / 'catalog'
                entry = json.loads(_local(root, 'latest.json'))
                if entry.get('schema') != f'kicad-scene-{kind}-latest/1':
                    raise CatalogError('unsupported latest catalog schema')
                rel = _safe(entry['catalog'])
                if not rel.endswith('/manifest.json'):
                    raise CatalogError('invalid latest manifest locator')
                manifest = json.loads(_local(root, rel))
                if any(entry.get(k) != manifest.get(k) for k in ('package_id', 'catalog_id')):
                    raise CatalogError('latest catalog identity mismatch')
                root = (root / rel).resolve().parent
            self.root = root

    def bytes(self, rel):
        rel = _safe(rel)
        if self.root is not None:
            return _local(self.root, rel)
        target = self.cache / _sha(rel.encode())
        if target.is_file():
            with target.open('rb') as f:
                return _read_bounded(f)
        with urlopen(urljoin(self.url, rel), timeout=30) as response:
            if urlsplit(response.geturl()).scheme != 'https':
                raise CatalogError('insecure catalog redirect')
            raw = _read_bounded(response)
        self.cache.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.cache, delete=False) as f:
            tmp = Path(f.name)
            f.write(raw)
        try:
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
        return raw


def _unpack(raw, expected):
    import brotli
    # Stream input and bound accumulated output. A corrupt record cannot be
    # accepted merely because it decompressed successfully.
    decoder = brotli.Decompressor()
    pieces, size = [], 0
    for offset in range(0, len(raw), 4096):
        try:
            chunk = decoder.process(raw[offset:offset+4096])
        except brotli.error as exc:
            raise CatalogError("invalid Brotli payload") from exc
        size += len(chunk)
        if size > expected:
            raise CatalogError('decompressed catalog exceeds declared size')
        pieces.append(chunk)
    if not decoder.is_finished():
        raise CatalogError('incomplete Brotli payload')
    return b''.join(pieces)


class _Catalog:
    def __init__(self, kind, source=None, *, package_id=None, catalog_id=None, cache=None):
        default, pinned_package, pinned_catalog = CATALOGS[kind]
        source = str(source or os.environ.get(f'KICAD_SCENE_{kind.upper()}_CATALOG') or default)
        if source == default:
            package_id = package_id or pinned_package
            catalog_id = catalog_id or pinned_catalog
        self.source = _Source(kind, source, package_id, cache)
        self.manifest = json.loads(self.source.bytes('manifest.json'))
        for k, v in (('package_id', package_id), ('catalog_id', catalog_id)):
            if v and self.manifest.get(k) != v:
                raise CatalogError(f'{k} identity mismatch')
        self._cache = OrderedDict()

    def _verify_identity(self, key, *, newline=False):
        manifest = {k: v for k, v in self.manifest.items() if k != key}
        if _sha(_canonical(manifest) + (b'\n' if newline else b'')) != self.manifest.get(key):
            raise CatalogError(f'{key} integrity mismatch')

    def _read(self, desc):
        path = _safe(desc['path'])
        cachekey = (path, desc.get('compressed_sha256', desc.get('sha256')))
        if cachekey in self._cache:
            self._cache.move_to_end(cachekey)
            return self._cache[cachekey]
        packed = 'compressed_bytes' in desc
        expected = desc['uncompressed_bytes'] if packed else desc['bytes']
        if not isinstance(expected, int) or isinstance(expected, bool) or not 0 <= expected <= MAX_BYTES:
            raise CatalogError('declared catalog payload exceeds size limit')
        raw = self.source.bytes(path)
        if packed:
            if len(raw) != desc['compressed_bytes'] or _sha(raw) != desc['compressed_sha256']:
                raise CatalogError(f'compressed hash/size mismatch: {path}')
            raw = _unpack(raw, expected)
        if len(raw) != expected or _sha(raw) != desc['uncompressed_sha256' if packed else 'sha256']:
            raise CatalogError(f'uncompressed hash/size mismatch: {path}')
        value = json.loads(raw)
        self._cache[cachekey] = value
        if len(self._cache) > 8:
            self._cache.popitem(last=False)
        return value


def _page(rows, limit, offset):
    if not isinstance(limit, int) or not 1 <= limit <= 200 or not isinstance(offset, int) or offset < 0:
        raise CatalogError('invalid pagination')
    return {'total': len(rows), 'offset': offset, 'limit': limit, 'results': rows[offset:offset+limit]}


def _tokens(value):
    return re.findall(r'[^\W_]+(?:[.+][^\W_]*)*|[.+]+', value.lower(), flags=re.UNICODE)


def _score(name, identifier, keywords, description, needle, tokens):
    if not needle:
        return 0
    if needle == identifier: return 100000
    if needle == name: return 90000
    if identifier.endswith(':' + needle): return 85000
    if name.startswith(needle): return 80000
    name_tokens = set(_tokens(name))
    if tokens and all(t in name_tokens or len(t) > 2 and t in name for t in tokens): score = 70000
    elif keywords.startswith(needle): score = 65000
    elif needle in keywords: score = 60000
    elif tokens and all(t in keywords for t in tokens): score = 50000
    elif description.startswith(needle): score = 45000
    elif needle in description: score = 40000
    elif tokens and all(t in description for t in tokens): score = 30000
    elif tokens and all(t in ' '.join((identifier, name, keywords, description)) for t in tokens): score = 10000
    else: score = 0
    parts = re.split(r'[_-]', name)
    numeric = [(i, p) for i, p in enumerate(parts) if re.fullmatch(r'\d{3,4}', p)]
    for t in tokens:
        if not re.fullmatch(r'\d{3,4}', t) or not numeric: continue
        if numeric[0][1] == t: score += 5000; continue
        index = next((i for i,p in enumerate(parts) if p == t or p.startswith(t+'metric')), None)
        if index is not None: score += 400 if index > numeric[0][0] else 1000
    return score


class Catalog(_Catalog):
    """Exact component objects and resolved native symbol definitions."""
    def __init__(self, source=None, **options):
        super().__init__('library', source, **options)
        schema = self.manifest.get('schema')
        self.packed = schema == 'kicad-scene-library-package/1'
        if self.packed:
            self._verify_identity('package_id')
        elif schema == library.SCHEMA and self.source.root is not None:
            self._verify_identity('catalog_id', newline=True)
        else:
            raise CatalogError('unsupported library catalog schema')
        self._locations = {}

    def _index(self, kind):
        if kind not in ('symbols', 'footprints'):
            raise CatalogError('invalid component kind')
        if kind in self._locations:
            return self._locations[kind]
        top = self._read(self.manifest['indexes'][kind])
        locations = {}
        if self.packed:
            if top.get('schema') != 'kicad-scene-library-package-index/1' or top.get('kind') != kind or top.get('catalog_id') != self.manifest['catalog_id']:
                raise CatalogError('invalid library index contract')
            for lib in top['libraries']:
                shards = {d['path']: d for d in lib.get('shards', [lib])}
                for identifier, path in lib['objects'].items():
                    if identifier in locations:
                        raise CatalogError('duplicate object identity')
                    locations[identifier] = shards[path]
        else:
            if top.get('schema') != library.INDEX or top.get('kind') != kind:
                raise CatalogError('invalid source index contract')
            for lib in top['libraries']:
                idx = self._read(lib)
                if idx.get('library') != lib['id'] or idx.get('kind') != kind or idx.get('schema') != library.INDEX:
                    raise CatalogError('invalid source library index')
                for rec in idx['items']:
                    if rec['id'] in locations:
                        raise CatalogError('duplicate object identity')
                    locations[rec['id']] = rec
        self._locations[kind] = locations
        return locations

    def object(self, kind, identifier):
        kind = {'symbol':'symbols','footprint':'footprints'}.get(kind, kind)
        if not isinstance(identifier, str) or ':' not in identifier:
            raise CatalogError('invalid canonical component ID')
        desc = self._index(kind).get(identifier)
        if desc is None:
            raise CatalogError(f'component not found: {identifier}')
        data = self._read(desc)
        if self.packed:
            if data.get('schema') != 'kicad-scene-library-package-library/1' or data.get('kind') != kind or data.get('library') != identifier.split(':',1)[0]:
                raise CatalogError('invalid library payload contract')
            matches = [o for o in data['objects'] if o['id'] == identifier]
            if len(matches) != 1:
                raise CatalogError('missing or duplicate component in shard')
            obj = matches[0]
        else:
            obj = data
        if obj.get('id') != identifier or obj.get('schema') != library.OBJECT or obj.get('kind') + 's' != kind or obj.get('library') != identifier.split(':',1)[0]:
            raise CatalogError('object identity mismatch')
        if _sha(obj['native']['text'].encode()) != obj['native']['sha256']:
            raise CatalogError(f'native definition hash mismatch: {identifier}')
        return copy.deepcopy(obj)

    def footprint(self, identifier):
        return self.object('footprints', identifier)

    def symbol(self, identifier):
        obj = self.object('symbols', identifier)
        chain, seen, item = [], set(), obj
        while item:
            if item['id'] in seen:
                raise CatalogError('symbol inheritance cycle')
            seen.add(item['id']); chain.insert(0, item)
            parent = item['metadata'].get('extends')
            item = self.object('symbols', parent) if parent else None
        attributes, properties, body = {}, {}, []
        geometry = {'symbol','pin','arc','circle','curve','polyline','rectangle','text','text_box','line','polygon','bezier'}
        for i, item in enumerate(chain):
            raw = item['native']['text']
            tree, spans = library.parse(raw)
            if tree[0] != 'symbol':
                raise CatalogError('invalid native symbol')
            new_attrs = {}
            for node, start, end in spans:
                tag = node[0]; text = raw[start:end]
                if tag == 'property': properties[node[1]] = text
                elif tag == 'extends': continue
                elif tag in geometry:
                    if i: raise CatalogError('derived geometry override is unsupported')
                    if tag == 'symbol':
                        suffix = re.search(r'_(\d+)_(\d+)$', node[1])
                        if not suffix: raise CatalogError('invalid unit name')
                        text = re.sub(r'^\(\s*symbol\s+("(?:\\.|[^"\\])*"|[^\s()]+)', lambda _: '(symbol '+json.dumps(obj['name']+suffix.group(), ensure_ascii=False), text, count=1)
                    body.append(text)
                else: new_attrs.setdefault(tag, []).append(text)
            attributes.update(new_attrs)
        nodes = [x for values in attributes.values() for x in values] + list(properties.values()) + body
        return {'object': obj, 'definition': '(symbol '+json.dumps(identifier, ensure_ascii=False)+' '+'\n'.join(nodes)+')',
                'chain':[{'id': x['id'], 'text': x['native']['text']} for x in chain]}

    def pair(self, symbol, footprint):
        s, f = self.symbol(symbol), self.footprint(footprint)
        pins = set(filter(None, s['object']['geometry']['pin_numbers']))
        pads = {p['number'] for p in f['geometry']['pads'] if p['number'] and any(l == '*.Cu' or l.endswith('.Cu') for l in p['layers'])}
        return {**s, 'footprint':f, 'parity':{'missing':sorted(pins-pads),'extra':sorted(pads-pins)}}

    def search(self, query, *, kind=None, library=None, limit=10, offset=0):
        if not self.packed:
            raise CatalogError('metadata search requires a compressed catalog')
        data = self._read(self.manifest['search'])
        if data.get('schema') != 'kicad-scene-library-package-search/1' or data.get('catalog_id') != self.manifest['catalog_id']:
            raise CatalogError('invalid search index contract')
        required = ('id','kind','name','description','keywords','pin_count','footprint','library','locator')
        if not set(required) <= set(data['fields']): raise CatalogError('missing search fields')
        needle = query.lower().strip(); tokens = _tokens(needle); rows = []
        for record in data['records']:
            if len(record) != len(data['fields']): raise CatalogError('invalid search record')
            item = dict(zip(data['fields'], record))
            if kind and item['kind'] != kind or library and item['library'].lower() != library.lower(): continue
            score = _score(*(str(item[k] or '').lower() for k in ('name','id','keywords','description')), needle, tokens)
            if not needle or score: rows.append({**{k:item[k] for k in required},'score':score})
        rows.sort(key=lambda r: (-r['score'],r['id'].lower()))
        return _page(rows,limit,offset)


class ReferenceCatalog(_Catalog):
    def __init__(self, source=None, **options):
        super().__init__('reference', source, **options)
        schema = self.manifest.get('schema')
        if schema not in ('kicad-scene-reference-package/1','kicad-scene-reference-catalog/1'):
            raise CatalogError('unsupported reference catalog schema')
        self._verify_identity('package_id' if schema.endswith('package/1') else 'catalog_id')

    def artifact(self, identifier, kind):
        if kind not in ('summary','patterns','placement','routing','metrics'):
            raise CatalogError('unsupported reference artifact')
        row = next((r for r in self.manifest['boards'] if r['id'] == identifier), None)
        if row is None or kind not in row['locators']:
            raise CatalogError(f'unknown reference board/artifact {identifier}/{kind}')
        return copy.deepcopy(self._read(self.manifest['files'][row['locators'][kind]]))

    def search(self, query, *, limit=10, offset=0):
        data = self._read(self.manifest['files']['search.json'])
        if data.get('schema') != 'kicad-scene-reference-search/1': raise CatalogError('invalid reference search schema')
        terms = re.findall(r'[a-z0-9_.+/#-]+', query.lower()); rows = []
        for record in data['records']:
            if len(record) != len(data['fields']): raise CatalogError('invalid reference search record')
            row = dict(zip(data['fields'],record)); text = ' '.join(map(str,row.values())).lower()
            score = sum(text.count(t) for t in terms)
            if not terms or score: rows.append((score,row))
        rows.sort(key=lambda r:(-r[0],r[1]['id']))
        return _page([r[1] for r in rows],limit,offset)

    def patterns(self, identifier, *, kind=None, limit=10, offset=0):
        rows = self.artifact(identifier,'patterns')['patterns']
        return _page([r for r in rows if not kind or r['kind']==kind],limit,offset)
