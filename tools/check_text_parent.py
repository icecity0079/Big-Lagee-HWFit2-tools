# -*- coding: utf-8 -*-
"""验证：包内每个 text 节点的**直接父容器**是否显式 flex-direction: row。

★ 2026-12-15 第七轮定案（诊断包实测）：
    父容器 column → 只渲染 ASCII，汉字宽度算成 0
    父容器 row    → 汉字正常
  诊断页 A/B/C/E/F（父 column 或未声明）只显示字母，
  D/G（父显式 row）汉字完整显示；player 的 .btn-t 祖父是 .ctrl(row)，也正常。
"""
import json
import re
import sys
import zipfile

sys.path.insert(0, 'tools')
from final_pack import parse, _strip_bin_signature  # noqa


def scan(s, i, op='{', cl='}'):
    d = 0
    q = None
    k = i
    while k < len(s):
        c = s[k]
        if q:
            if c == '\\':
                k += 2
                continue
            if c == q:
                q = None
        elif c in '"\'`':
            q = c
        elif c == op:
            d += 1
        elif c == cl:
            d -= 1
            if d == 0:
                return k
        k += 1
    return len(s) - 1


def styles(d):
    i = d.find('"classSelectors"')
    if i < 0:
        return {}
    b = d.find('{', i + 16)
    try:
        return json.loads(d[b:scan(d, b) + 1])
    except Exception:
        return {}


f = sys.argv[1] if len(sys.argv) > 1 else 'fit2media-install.hap'
z = zipfile.ZipFile(f)
raw = z.read(z.infolist()[0].filename)
s = _strip_bin_signature(raw)
if s:
    raw = s
h, ents = parse(raw)

ok = bad = 0
for e in ents:
    if not (e['name'].endswith('.js') and 'pages' in e['path']):
        continue
    d = e['data'].decode('utf8', 'replace')
    ss = styles(d)
    if not ss:
        continue
    rows = []
    for mm in re.finditer(r'_c\(\s*["\']text["\']', d):
        # 往前找直接父 _c(
        depth = 0
        q = None
        j = mm.start() - 1
        pcls = None
        while j > 0:
            c = d[j]
            if q:
                if c == q:
                    q = None
            elif c in '"\'`':
                q = c
            elif c == ')':
                depth += 1
            elif c == '(':
                if depth == 0:
                    seg = d[max(0, j - 400):j + 1]
                    k = seg.rfind('_c(')
                    if k >= 0:
                        cs = re.findall(
                            r"""staticClass['"]?\s*:\s*\[([^\]]*)\]""", seg[k:])
                        if cs:
                            pcls = re.findall(r'["\']([A-Za-z0-9_\-]+)["\']',
                                              cs[-1])
                    break
                depth -= 1
            j -= 1
        if pcls is None:
            rows.append(('(找不到父)', None))
            continue
        pdir = None
        for c in pcls:
            v = ss.get(c) or {}
            if 'flexDirection' in v:
                pdir = v['flexDirection']
        rows.append(('+'.join(pcls), pdir))

    print('%-14s text %2d' % (e['name'], len(rows)))
    for cn, pdir in rows:
        good = (pdir == 'row')
        if good:
            ok += 1
        else:
            bad += 1
        if not good:
            print('     ✗ %-24s 父方向=%s' % (cn, pdir or '(未声明)'))

print()
print('父容器显式 row: %d，非 row: %d' % (ok, bad))
print('结论：%s' % ('✓ 全部 text 父容器都是显式 row'
                 if bad == 0 else '✗ 还有 %d 个不是 row' % bad))
