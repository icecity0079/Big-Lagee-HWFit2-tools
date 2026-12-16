# -*- coding: utf-8 -*-
"""检查 v24 包内 index 页的模板与 CSS 是否正常。"""
import io
import re
import struct
import zipfile


def parse_inner(blob):
    p = 4
    nl = blob[p]
    p += 1 + nl
    ents = []
    n = len(blob)
    while p + 4 <= n:
        try:
            a = struct.unpack('>I', blob[p:p + 4])[0]
            p += 4
            if a == 0 or p + a > n:
                break
            nm = blob[p:p + a].decode('utf-8', 'replace')
            p += a
            b = struct.unpack('>I', blob[p:p + 4])[0]
            p += 4
            pa = blob[p:p + b].decode('utf-8', 'replace')
            p += b
            sz = struct.unpack('>Q', blob[p:p + 8])[0]
            p += 8
            ents.append({'name': nm, 'path': pa, 'data': blob[p:p + sz]})
            p += sz
        except Exception:
            break
    return ents


d0 = open('fit2media-install.hap', 'rb').read()
zz = zipfile.ZipFile(io.BytesIO(d0))
ents = parse_inner(zz.read(zz.infolist()[0]))

for e in ents:
    if e['name'] != 'index.js':
        continue
    d = e['data'].decode('utf-8', 'replace')
    print('index.js %d B' % len(e['data']))
    print('空模板:', bool(re.search(r'return\s*\{\}\s*\}', d)))

    # 组件统计
    comps = {}
    for m in re.finditer(r'_c\(\s*["\']([a-zA-Z\-]+)["\']', d):
        comps[m.group(1)] = comps.get(m.group(1), 0) + 1
    print('组件:', comps)

    # 打印渲染模板原文
    i = d.find('_c(')
    print('\n--- 模板原文（前 1600 字）---')
    print(d[i:i + 1600])

    # 打印 CSS
    m = re.search(r'module\.exports\s*=\s*\{"classSelectors"', d)
    if m:
        print('\n--- CSS ---')
        print(d[m.start():m.start() + 1400])
