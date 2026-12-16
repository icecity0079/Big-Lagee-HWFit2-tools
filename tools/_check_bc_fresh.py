# -*- coding: utf-8 -*-
"""对比「包内 .bc/.js」与「刚编译出的 .bc/.js」是否一致。

★ 关键怀疑：final_pack.py 的 ③ 区块写的是
      if nm in have: continue        ← 已存在就跳过
   而源 HAP 里本来就有 4 个页面的 .bc，所以新编译的 .bc 可能**根本没进包**！
   ③b 的 .js 是覆盖逻辑，所以会出现「.js 是新的、.bc 是旧的」这种致命错位。
   设备加载的是 .bc（JerryScript 字节码），不是 .js。
"""
import hashlib
import io
import os
import struct
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAP = os.path.join(ROOT, 'fit2media-install.hap')
BC = os.path.join(ROOT, 'tools', '_litebuild', 'build')


def parse_inner(blob):
    p = 4
    nl = blob[p]
    p += 1 + nl
    ents = []
    n = len(blob)
    while p + 4 <= n:
        a = struct.unpack('>I', blob[p:p + 4])[0]
        p += 4
        if a == 0 or a > 4096 or p + a > n:
            break
        nm = blob[p:p + a].decode('utf-8', 'replace')
        p += a
        b = struct.unpack('>I', blob[p:p + 4])[0]
        p += 4
        if b > 4096 or p + b > n:
            break
        pa = blob[p:p + b].decode('utf-8', 'replace')
        p += b
        sz = struct.unpack('>Q', blob[p:p + 8])[0]
        p += 8
        if p + sz > n:
            break
        ents.append((nm, pa, blob[p:p + sz]))
        p += sz
    return ents


z = zipfile.ZipFile(HAP)
inner = z.read(z.infolist()[0])
ents = parse_inner(inner)
pkg = {(nm, pa): data for nm, pa, data in ents}

print('=' * 76)
print('%-26s %10s %10s  %s' % ('文件', '包内大小', '编译大小', '一致?'))
print('-' * 76)

bad = []
jobs = [('app.bc', 'app.bc', '/assets/js/default'),
        ('app.js', 'app.js', '/assets/js/default')]
for p in ['index', 'reader', 'player', 'import']:
    jobs.append(('%s.bc' % p, '%s.bc' % p, '/assets/js/default/pages/%s' % p))
    jobs.append(('%s.js' % p, '%s.js' % p, '/assets/js/default/pages/%s' % p))

for nm, localname, path in jobs:
    lp = os.path.join(BC, localname)
    if nm == 'app.bc' or nm == 'app.js':
        lp = os.path.join(BC, localname)
    else:
        # .bc/.js 在 build/pages/<p>/<p>.bc
        cand = os.path.join(BC, 'pages', nm.split('.')[0], localname)
        if os.path.exists(cand):
            lp = cand
    if not os.path.exists(lp):
        print('%-26s %10s %10s  编译产物不存在' % (nm, '-', '-'))
        continue
    local = open(lp, 'rb').read()
    packed = pkg.get((nm, path))
    if packed is None:
        print('%-26s %10s %10s  包内不存在' % (nm, '-', len(local)))
        bad.append(nm)
        continue
    same = packed == local
    print('%-26s %10d %10d  %s' % (nm, len(packed), len(local),
                                   '✓' if same else '✗ 不一致！'))
    if not same:
        bad.append(nm)

print('=' * 76)
if bad:
    print('✗ 不一致的文件: %s' % ', '.join(bad))
    print('  → 设备加载的是包内的旧 .bc，源码改动没有真正生效')
else:
    print('✓ 包内所有 .bc/.js 均为最新编译产物')
