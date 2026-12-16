# -*- coding: utf-8 -*-
"""验证：包内每个 <text> 节点用到的类，编译后是否都带 width / height。

★ Lite 上 text 没有显式尺寸会被折叠成 0 → 字画不出来（只剩父容器灰底）。
  这个检查是「文字能显示」的结构性守门员。
"""
import json
import re
import sys
import zipfile

sys.path.insert(0, 'tools')
from final_pack import parse, _strip_bin_signature  # noqa


def scan_json_obj(s, i):
    """从 s[i]=='{' 起返回配对 '}' 的下标（跳过字符串）。"""
    d = 0
    ins = None
    k = i
    while k < len(s):
        c = s[k]
        if ins:
            if c == '\\':
                k += 2
                continue
            if c == ins:
                ins = None
        elif c in '"\'`':
            ins = c
        elif c == '{':
            d += 1
        elif c == '}':
            d -= 1
            if d == 0:
                return k
        k += 1
    return len(s) - 1


def scan_paren(s, i):
    d = 0
    ins = None
    k = i
    while k < len(s):
        c = s[k]
        if ins:
            if c == '\\':
                k += 2
                continue
            if c == ins:
                ins = None
        elif c in '"\'`':
            ins = c
        elif c == '(':
            d += 1
        elif c == ')':
            d -= 1
            if d == 0:
                return k
        k += 1
    return len(s) - 1


f = sys.argv[1] if len(sys.argv) > 1 else 'fit2media-install.hap'
z = zipfile.ZipFile(f)
raw = z.read(z.infolist()[0].filename)
s = _strip_bin_signature(raw)
if s:
    raw = s
h, ents = parse(raw)

bad_total = 0
node_total = 0
for e in ents:
    if not (e['name'].endswith('.js') and 'pages' in e['path']):
        continue
    d = e['data'].decode('utf8', 'replace')
    i = d.find('"classSelectors"')
    if i < 0:
        continue
    # i 指向 key 本身，真正的对象从 key 后面那个 '{' 开始
    b = d.find('{', i + len('"classSelectors"'))
    end = scan_json_obj(d, b)
    seg = d[b:end + 1]
    # 包一层再解析：seg 是 { "root":{...}, ... } 本体，没有外层 key
    try:
        ss = json.loads(seg)
    except Exception as ex:
        print('%-24s 样式解析失败：%s' % (e['name'], ex))
        continue

    rows = []
    for mm in re.finditer(r'_c\(\s*["\']text["\']', d):
        p = d.find('(', mm.start())
        en = scan_paren(d, p)
        node = d[mm.start():en + 1]
        cls = []
        for m2 in re.finditer(r"""staticClass['"]?\s*:\s*\[([^\]]*)\]""", node):
            cls += re.findall(r'["\']([^"\']+)["\']', m2.group(1))
        merged = {}
        for c in cls:
            merged.update(ss.get(c) or {})
        hw = 'width' in merged or 'left' in merged
        hh = 'height' in merged or 'top' in merged
        rows.append(('+'.join(cls), hw, hh, merged.get('fontSize')))

    bad = [r for r in rows if not (r[1] and r[2])]
    node_total += len(rows)
    bad_total += len(bad)
    print('%-24s text 节点 %2d，缺尺寸 %d' % (e['name'], len(rows), len(bad)))
    for cn, hw, hh, fs in bad:
        print('     %-30s width=%-3s height=%-3s fontSize=%s'
              % (cn or '(无类)', 'Y' if hw else '缺', 'Y' if hh else '缺',
                 fs if fs is not None else '-'))

print()
print('text 节点共 %d，缺显式尺寸 %d' % (node_total, bad_total))
print('结论：%s' % ('✓ 全部 text 节点都有显式宽高'
                 if bad_total == 0 else '✗ 仍有 %d 个缺尺寸' % bad_total))
