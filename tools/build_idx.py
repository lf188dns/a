"""每天增量往线路池里补新 m3u8（不重建、不删除已有条目）。

读取仓库现有 idx.json -> 抓各站最新两页 -> 只保留实测可播的 m3u8 -> 按片名合并（新数据优先，每片最多 6 条）
-> 写回 idx.json。同时可选：从 d9 分片重算 posters.json / titles2.json（CLEAN=1 时执行）。
"""
import json, re, os, time, urllib.request, io, tarfile
from concurrent.futures import ThreadPoolExecutor

UA = {'User-Agent': 'okhttp/3.12.11'}
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = json.load(open(os.path.join(HERE, 'src.json')))['sites']
D9_TAR = 'https://codeload.github.com/lf188dns/d9/tar.gz/main'
MAXL = 6
PAGES = (1, 2)


def get(u, t=10):
    try:
        return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read().decode('utf-8', 'ignore')
    except Exception:
        return ''


def fix(u):
    if '/play/' in u and '.m3u8' not in u and not u.endswith('.html'):
        return u + '/index.m3u8'
    return u


def first_url(pu):
    return fix(pu.split('#')[0].split('$')[-1].strip())


def probe(u, depth=0, t=5):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=dict(UA, **{'Range': 'bytes=0-4095'})), timeout=t)
        if r.getcode() not in (200, 206):
            return ''
        ct = (r.headers.get('Content-Type') or '').lower()
        b = r.read(4096)
        if len(b) >= 8 and b[4:8] == b'ftyp':
            return 'mp4'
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


def one(s):
    out = []
    for pg in PAGES:
        d = get(s['api'].rstrip('/') + '/?ac=detail&pg=' + str(pg))
        try:
            rows = json.loads(d).get('list') or []
        except Exception:
            rows = []
        for v in rows[:200]:
            nm = (v.get('vod_name') or '').strip()
            if len(nm) < 2:
                continue
            fg = (v.get('vod_play_from') or '').split('$$$')
            ug = (v.get('vod_play_url') or '').split('$$$')
            for i in range(min(len(fg), len(ug))):
                u = first_url(ug[i])
                if not u.startswith('http'):
                    continue
                out.append({'n': s['name'], 'u': u, 'name': nm, 's': s['name'],
                            'ty': (v.get('type_name') or '').strip(), 'yr': (v.get('vod_year') or '').strip(),
                            'b': {k: v.get(k) for k in ['vod_name', 'vod_pic', 'vod_content', 'vod_year',
                                                        'vod_area', 'vod_actor', 'vod_director',
                                                        'vod_remarks', 'type_name']}})
    return out


def main():
    outdir = os.environ.get('OUT', '.')
    path = os.path.join(outdir, 'idx.json')
    try:
        old = json.load(open(path))
        d = dict(old.get('d') or {})
    except Exception:
        d = {}
    with ThreadPoolExecutor(12) as ex:
        rows = [r for rs in ex.map(one, SRC) for r in rs]
    uniq = {}
    for r in rows:
        uniq[(r['name'], r['ty'], r['yr'], r['u'])] = r
    rows = list(uniq.values())
    with ThreadPoolExecutor(24) as ex:
        ok = list(ex.map(lambda r: probe(r['u']), rows))
    fresh = {}
    for r, o in zip(rows, ok):
        if not o:
            continue
        ky = r['name'] + '|' + r['ty'] + '|' + r['yr']
        fresh.setdefault(ky, []).append(r)
    added = 0
    for ky, rs in fresh.items():
        rs.sort(key=lambda x: 0 if '.m3u8' in x['u'] else 1)
        cur = d.get(ky)
        if cur:
            seen = {x['u'] for x in cur['l']}
            lines = list(cur['l'])
            for r in rs:
                if r['u'] not in seen:
                    lines.append({'n': r['n'], 'u': r['u'], 's': r['s']})
                    seen.add(r['u'])
                    added += 1
            cur['l'] = lines[:MAXL]
            d[ky] = cur
        else:
            d[ky] = {'b': rs[0]['b'], 'l': [{'n': r['n'], 'u': r['u'], 's': r['s']} for r in rs[:MAXL]]}
            added += 1
    t = int(time.time())
    json.dump({'t': t, 'v': t, 'n': len(d), 'b': 32, 'd': d},
              open(path, 'w'), ensure_ascii=False, separators=(',', ':'))
    os.makedirs(os.path.join(outdir, 's'), exist_ok=True)
    print('titles', len(d), 'new-lines', added)


def from_d9(outdir):
    try:
        raw = urllib.request.urlopen(urllib.request.Request(D9_TAR, headers=UA), timeout=240).read()
    except Exception as e:
        print('d9 tar fail', e)
        return
    posters, titles = {}, {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tf:
        for m in tf.getmembers():
            if '/det/' not in m.name or not m.name.endswith('.json'):
                continue
            try:
                x = json.load(tf.extractfile(m))
            except Exception:
                continue
            nm = x.get('n')
            if not nm:
                continue
            p = (x.get('p') or '').strip()
            if p.startswith('http'):
                posters[nm] = p
            u = x.get('u') or ''
            cnt = 0
            if u:
                for seg in u.split('$$$'):
                    if 'http' in seg:
                        cnt += 1
            titles[nm] = [int(x.get('h') or 0) or 0, cnt]
    json.dump(posters, open(os.path.join(outdir, 'posters.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(titles, open(os.path.join(outdir, 'titles2.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('posters', len(posters), 'titles', len(titles))


if __name__ == '__main__':
    out = os.environ.get('OUT', '.')
    main()
    if os.environ.get('CLEAN') == '1':
        from_d9(out)
