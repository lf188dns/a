var UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36';

var spider = {
    ext: 'https://www.scjtsw.cn',
    init: function (ext) {
        if (ext && typeof ext == 'string' && ext.length > 0) {
            spider.ext = ext.replace(/\/+$/, '');
        }
    },
    home: function (filter) {
        return {
            class: [
                { type_id: '1', type_name: '电影' },
                { type_id: '2', type_name: '电视剧' },
                { type_id: '3', type_name: '综艺' },
                { type_id: '4', type_name: '动漫' },
                { type_id: '20', type_name: '短剧' },
                { type_id: '35', type_name: '动画片' }
            ],
            filters: {},
            list: []
        };
    },
    category: function (tid, pg, filter, extend) {
        var page = pg || 1;
        var url = spider.ext + '/vodshow/' + tid + '--------' + page + '---.html';
        var html = get(url);
        var list = parseList(html);
        return { page: page, pagecount: 9999, limit: 20, list: list };
    },
    detail: function (id) {
        var url = fixUrl(id);
        var html = get(url);
        var v = {};
        v.vod_id = url;
        v.vod_name = pick(html, /<h1 class="[^"]*">([^<]+)<\/h1>/);
        if (!v.vod_name) v.vod_name = pick(html, /<title>《?([^》<]+)/);
        v.vod_pic = pick(html, /data-original="([^"]+)"/);
        v.vod_remarks = pick(html, /<span class="pic-text text-right">([^<]*)<\/span>/);
        v.vod_year = pick(html, /<p class="data">[\s\S]*?(\d{4})/);
        var desc = pick(html, /<span class="detail-sketch">([\s\S]*?)<\/span>/);
        desc = desc.replace(/<[^>]+>/g, '').trim();
        v.vod_content = desc;
        v.type_name = '';

        var names = [];
        var reName = /<h3 class="title">([^<]+)<\/h3>/g, m;
        while ((m = reName.exec(html)) != null) {
            var t = m[1].trim();
            if (t && t != '剧情介绍' && names.indexOf(t) < 0) names.push(t);
        }
        var froms = [], playUrls = [];
        var reList = /<ul class="stui-content__playlist[^"]*">([\s\S]*?)<\/ul>/g, lm;
        var idx = 0;
        while ((lm = reList.exec(html)) != null) {
            var block = lm[1];
            var eps = [];
            var reEpi = /<a href="([^"]+)"[^>]*>([^<]*)<\/a>/g, em;
            while ((em = reEpi.exec(block)) != null) {
                var epName = (em[2] || '').replace(/\s+/g, ' ').trim() || ('第' + (eps.length + 1) + '集');
                eps.push(epName + '$' + em[1]);
            }
            if (eps.length == 0) continue;
            froms.push(names[idx] || ('线路' + (idx + 1)));
            playUrls.push(eps.join('#'));
            idx++;
        }
        v.vod_play_from = froms.join('$$$');
        v.vod_play_url = playUrls.join('$$$');
        return { list: [v] };
    },
    play: function (flag, id, flags) {
        var url = fixUrl(id);
        var html = get(url);
        var at = html.indexOf('player_aaaa=');
        var seg = at > 0 ? html.substring(at) : html;
        var m = /"url":"(.*?)"/.exec(seg);
        if (!m) m = /"url":"(.*?)"/.exec(html);
        var u = m ? m[1].replace(/\\\//g, '/').replace(/\\u0026/g, '&') : '';
        if (u && u.indexOf('http') != 0 && u.indexOf('www.') == 0) {
            var m2 = /https?:[^"']*?m3u8[^"']*/.exec(html);
            if (m2) u = m2[0].replace(/\\\//g, '/');
        }
        return { parse: 0, url: u, header: { 'User-Agent': UA, 'Referer': spider.ext + '/' } };
    },
    search: function (wd, quick) {
        var url = spider.ext + '/index.php/ajax/suggest.html?mid=1&wd=' + encodeURIComponent(wd);
        var body = get(url);
        var list = [];
        try {
            var d = JSON.parse(body);
            var arr = (d && d.list) || [];
            for (var i = 0; i < arr.length; i++) {
                var it = arr[i];
                list.push({
                    vod_id: '/voddetail/' + it.id + '.html',
                    vod_name: it.name,
                    vod_pic: it.pic || '',
                    vod_remarks: ''
                });
            }
        } catch (e) { }
        return { list: list };
    }
};

function fixUrl(id) {
    if (!id) return spider.ext + '/';
    if (id.indexOf('http') == 0) return id;
    if (id.charAt(0) == '/') return spider.ext + id;
    if (/^\d+$/.test(id)) return spider.ext + '/voddetail/' + id + '.html';
    return spider.ext + '/' + id;
}

function get(url) {
    var res = http(url, {
        async: false,
        headers: { 'User-Agent': UA, 'Referer': spider.ext + '/' }
    });
    if (!res) return '';
    if (typeof res == 'string') return res;
    return res.content || res.body || res.data || '';
}

function pick(s, re) {
    var m = re.exec(s);
    return m ? m[1] : '';
}

function parseList(html) {
    var list = [];
    var parts = html.split('<li');
    for (var i = 0; i < parts.length; i++) {
        var p = parts[i];
        var at = /<a class="stui-vodlist__thumb[^"]*"([^>]*)>/.exec(p);
        if (!at) continue;
        var attrs = at[1];
        var href = attr(attrs, 'href');
        var title = attr(attrs, 'title');
        var pic = attr(attrs, 'data-original');
        var remark = pick(p, /<span class="pic-text text-right">([^<]*)<\/span>/);
        if (!href) continue;
        list.push({
            vod_id: href,
            vod_name: title,
            vod_pic: pic,
            vod_remarks: remark
        });
    }
    return list;
}

function attr(s, name) {
    var m = new RegExp(name + '="([^"]*)"').exec(s);
    return m ? m[1] : '';
}

globalThis.__JS_SPIDER__ = spider;
