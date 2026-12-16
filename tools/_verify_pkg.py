# -*- coding: utf-8 -*-
"""检查当前 HAP 的 versionCode / 内层体积 / 签名，定位「一直安装中」。"""
import io
import json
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
            ents.append({'name': nm, 'path': pa,
                         'data': blob[p:p + sz], 'size': sz})
            p += sz
        except Exception:
            break
    return ents


d0 = open('fit2media-install.hap', 'rb').read()
print('HAP 外层体积: %.2f MB (%d B)' % (len(d0) / 1024.0 / 1024.0, len(d0)))
zz = zipfile.ZipFile(io.BytesIO(d0))
info = zz.infolist()[0]
inner = zz.read(info)
print('内层 .bin (解压后): %.2f MB (%d B)' % (len(inner) / 1024.0 / 1024.0, len(inner)))
print()

ents = parse_inner(inner)
print('内层条目 %d 个' % len(ents))
tot = sum(e['size'] for e in ents)
print('条目总字节 %.2f MB' % (tot / 1024.0 / 1024.0))
print()

# 按目录汇总
dirs = {}
for e in ents:
    k = e['path'] or '(root)'
    dirs[k] = dirs.get(k, 0) + e['size']
print('各目录占用（降序）:')
for k, v in sorted(dirs.items(), key=lambda kv: -kv[1])[:12]:
    print('  %-52s %8.2f MB' % (k, v / 1024.0 / 1024.0))
print()

# config.json 版本
for e in ents:
    if e['name'] == 'config.json':
        cfg = json.loads(e['data'].decode('utf-8', 'replace'))
        v = cfg.get('app', {}).get('version', {})
        print('config.json versionCode = %s' % v.get('code'))
        print('config.json versionName = %s' % v.get('name'))
        ab = (cfg.get('module', {}).get('abilities') or [{}])[0]
        print('iconId = 0x%x   labelId = 0x%x'
              % (ab.get('iconId') or 0, ab.get('labelId') or 0))
    if e['name'] == 'manifest.json':
        mf = json.loads(e['data'].decode('utf-8', 'replace'))
        print('manifest versionCode = %s  versionName = %s'
              % (mf.get('versionCode'), mf.get('versionName')))

# 签名块
add2 = inner[-8192:]
print()
print('签名块 magic = %r (应为 0200)' % add2[:2])
