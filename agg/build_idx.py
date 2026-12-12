import json, re, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

SRC = json.load(open('src.json'))['sites']
UA = {'User-Agent': 'okhttp/3.12.11'}

def get(u, t=8):
    try:
        return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read().decode('utf-8', 'ignore')
    except Exception:
        return ''

def fix(u):
    if '/play/' in u and '.m3u8' not in u and not u.endswith('.html'):
        return u + '/index.m3u8'
    return u

def first_url(pu):
    e = pu.split('#')[0]
    return fix(e.split('$')[-1].strip())

def probe(u, depth=0, t=4):
    """返回 m3u8/mp4/mkv/flv，判不出来返回空串；html 里再捞一次 m3u8"""
    try:
        req = urllib.request.Request(u, headers=dict(UA, **{'Range': 'bytes=0-4095'}))
        r = urllib.request.urlopen(req, timeout=t)
        if r.getcode() not in (200, 206):
            return ''
        ct = (r.headers.get('Content-Type') or '').lower()
        b = r.read(4096)
        if len(b) >= 8 and b[4:8] == b'ftyp':
            return 'mp4'
        if b[:4] == b'\x1aE\xdf\xa3':
            return 'mkv'
        if b[:3] == b'FLV':
            return 'flv'
        txt = b.decode('utf-8', 'ignore')
        if '#EXTM3U' in txt:
            return 'm3u8' if ('#EXTINF' in txt or '#EXT-X-STREAM-INF' in txt) else ''
        if 'html' in ct or txt.lstrip().startswith('<'):
            if depth < 1:
                m = re.search(r'https?://[^"\'<> ]+?\.m3u8[^"\'<> ]*', txt.replace('\\/', '/'))
                if m:
                    return probe(m.group(0), depth + 1, t)
        return ''
    except Exception:
        return ''

def kindof(u):
    if not u:
        return ''
    l = u.lower()
    if '.m3u8' in l:
        return 'm3u8'
    if '.mp4' in l:
        return 'mp4'
    return probe(u)


def jhash(s):
    h = 0
    for ch in s:
        h = (31 * h + ord(ch)) & 0xFFFFFFFF
    if h >= 0x80000000:
        h -= 0x100000000
    return abs(h)

def one(s):
    out = []
    rows = []
    for pg in (1, 2, 3, 4):
        d = get(s['api'].rstrip('/') + '/?ac=detail&pg=' + str(pg))
        try:
            rows.extend(json.loads(d).get('list') or [])
        except Exception:
            pass
    lst = rows
    for v in lst[:200]:
        nm = (v.get('vod_name') or '').strip()
        if len(nm) < 2:
            continue
        fg = (v.get('vod_play_from') or '').split('$$$')
        ug = (v.get('vod_play_url') or '').split('$$$')
        for i in range(min(len(fg), len(ug))):
            u = first_url(ug[i])
            if not u.startswith('http'):
                continue
            if kindof(u) == '':
                continue
            out.append({'n': s['name'], 'f': fg[i], 'u': u, 'name': nm, 's': s['name'],
                    'ty': (v.get('type_name') or '').strip(), 'yr': (v.get('vod_year') or '').strip()})
    return out

def main():
    with ThreadPoolExecutor(12) as ex:
        rows = [r for rs in ex.map(one, SRC) for r in rs]
    uniq = {}
    for r in rows:
        uniq[(r['name'], r['ty'], r['yr'], r['u'])] = r
    rows = list(uniq.values())
    with ThreadPoolExecutor(20) as ex:
        ok = list(ex.map(lambda r: probe(r['u']), rows))
    idx = {}
    for r, o in zip(rows, ok):
        if not o:
            continue
        ky = r['name'] + '|' + r['ty'] + '|' + r['yr']
        idx.setdefault(ky, []).append({'n': r['n'], 'u': r['u'], 's': r['s']})
    for k in idx:
        v = idx[k]
        v.sort(key=lambda x: 0 if '.m3u8' in x['u'] else 1)
        idx[k] = v[:5]

    def kind(ty):
        t = ty or ''
        if '动漫' in t or '动画' in t:
            return 'a'
        if '剧' in t or '电视' in t:
            return 'd'
        return ''

    def base(item):
        k, v = item
        nm, ty, yr = (k.split('|') + ['', '', ''])[:3]
        apis = {x['name']: x['api'] for x in SRC}
        api = apis.get(v[0].get('s'))
        if not api:
            return (k, None)
        d = get(api.rstrip('/') + '/?ac=detail&wd=' + urllib.parse.quote(nm))
        try:
            l = json.loads(d).get('list') or []
        except Exception:
            l = []
        kd = kind(ty)
        for x in l:
            if (x.get('vod_name') or '').strip() != nm:
                continue
            if kd and kind((x.get('type_name') or '')) not in ('', kd):
                continue
            y2 = (x.get('vod_year') or '').strip()
            if yr and y2 and y2 != yr:
                continue
            return (k, {kk: x.get(kk) for kk in ['vod_name', 'vod_pic', 'vod_content', 'vod_year', 'vod_area', 'vod_actor', 'vod_director', 'vod_remarks', 'type_name']})
        return (k, None)

    with ThreadPoolExecutor(10) as ex:
        for k, b in ex.map(base, list(idx.items())):
            if b:
                idx[k] = {'b': b, 'l': idx[k]}
            else:
                idx.pop(k, None)
    json.dump({'t': int(time.time()), 'v': int(time.time()), 'n': len(idx), 'b': 32, 'd': idx}, open('idx.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    import os
    os.makedirs('s', exist_ok=True)
    buckets = {}
    for k, v in idx.items():
        b = jhash(k.split('|')[0]) % 32
        buckets.setdefault(b, {})[k] = v
    for b in range(32):
        d = buckets.get(b, {})
        json.dump({'b': b, 'n': len(d), 'd': d}, open('s/%d.json' % b, 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump({'v': int(time.time()), 'b': 32, 'n': len(idx)}, open('s/ver.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('names', len(idx), 'lines', sum(len(v['l']) for v in idx.values()))

main()
