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

def probe(u, t=4):
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read(64)
        return b'#EXTM3U' in b
    except Exception:
        return False

def one(s):
    out = []
    rows = []
    for pg in (1, 2):
        d = get(s['api'].rstrip('/') + '/?ac=detail&pg=' + str(pg))
        try:
            rows.extend(json.loads(d).get('list') or [])
        except Exception:
            pass
    lst = rows
    for v in lst[:60]:
        nm = (v.get('vod_name') or '').strip()
        if len(nm) < 2:
            continue
        fg = (v.get('vod_play_from') or '').split('$$$')
        ug = (v.get('vod_play_url') or '').split('$$$')
        for i in range(min(len(fg), len(ug))):
            u = first_url(ug[i])
            if not u.startswith('http'):
                continue
            if '.m3u8' not in u and '.mp4' not in u:
                continue
            out.append({'n': s['name'], 'f': fg[i], 'u': u, 'name': nm, 's': s['name']})
    return out

def main():
    with ThreadPoolExecutor(12) as ex:
        rows = [r for rs in ex.map(one, SRC) for r in rs]
    uniq = {}
    for r in rows:
        uniq[(r['name'], r['u'])] = r
    rows = list(uniq.values())
    with ThreadPoolExecutor(20) as ex:
        ok = list(ex.map(lambda r: probe(r['u']), rows))
    idx = {}
    for r, o in zip(rows, ok):
        if not o:
            continue
        idx.setdefault(r['name'], []).append({'n': r['n'], 'u': r['u'], 's': r['s']})
    for k in idx:
        idx[k] = idx[k][:6]

    def base(item):
        k, v = item
        apis = {x['name']: x['api'] for x in SRC}
        api = apis.get(v[0].get('s'))
        if not api:
            return (k, None)
        d = get(api.rstrip('/') + '/?ac=detail&wd=' + urllib.parse.quote(k))
        try:
            l = json.loads(d).get('list') or []
        except Exception:
            l = []
        for x in l:
            if (x.get('vod_name') or '').strip() == k:
                return (k, {kk: x.get(kk) for kk in ['vod_name', 'vod_pic', 'vod_content', 'vod_year', 'vod_area', 'vod_actor', 'vod_director', 'vod_remarks', 'type_name']})
        return (k, None)

    with ThreadPoolExecutor(10) as ex:
        for k, b in ex.map(base, list(idx.items())):
            if b:
                idx[k] = {'b': b, 'l': idx[k]}
            else:
                idx.pop(k, None)
    json.dump({'t': int(time.time()), 'n': len(idx), 'd': idx}, open('idx.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('names', len(idx), 'lines', sum(len(v['l']) for v in idx.values()))

main()
