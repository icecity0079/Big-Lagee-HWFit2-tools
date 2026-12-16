# -*- coding: utf-8 -*-
"""抓取 ai-passport 全部玩法数据（限速分页）"""
import json
import io
import time
import urllib.request
import urllib.parse
import os

BASE = 'https://ai-passport.folotoy.cn/api/plays'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'plays_all.json')


def get(params):
    url = BASE + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(1.5 * (attempt + 1))


def main():
    all_plays = []
    offset = 0
    limit = 50
    total = None
    while True:
        d = get({'limit': limit, 'offset': offset})
        plays = d.get('plays') or []
        if total is None:
            total = d.get('pagination', {}).get('total')
            print('total =', total, flush=True)
        all_plays.extend(plays)
        offset += limit
        print('  fetched %d / %s' % (len(all_plays), total), flush=True)
        if not plays or len(all_plays) >= (total or 0):
            break
        if not d.get('pagination', {}).get('hasMore', True):
            break
        time.sleep(0.25)

    with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(all_plays, f, ensure_ascii=False, indent=1)
    print('saved %d -> %s' % (len(all_plays), OUT))


if __name__ == '__main__':
    main()
