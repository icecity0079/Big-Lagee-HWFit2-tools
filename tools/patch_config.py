# -*- coding: utf-8 -*-
"""等长补丁：直接改 Lite bin 归档里 config.json 的字段值。

★ 为什么用「等长替换」而不是「解析-重建」
  1) 归档的 count 字段是 190，但实际只有 93 条 —— 含义不明（可能含目录项）。
     重建时若把 count 改成 93，设备很可能读不出来；保持 190 更安全。
  2) 等长替换不改变任何长度和偏移，除了被改的那几个字节，
     整个文件与原件逐字节相同。风险最小。

用法：
    python -X utf8 tools/patch_config.py --in X.bin --out Y.bin \
        --set 'app.apiVersion.target=6'

    # 只查看，不改
    python -X utf8 tools/patch_config.py --in X.bin --show

约束：
    新值的 JSON 字面量长度必须与旧值完全相同，否则拒绝执行（会破坏偏移）。
    例如 "target": 7 → "target": 6 可以（都是 1 字符）；
         "target": 7 → "target": 10 不行（长度变了）。
"""
import argparse
import json
import os
import struct
import sys

# ---- Lite bin 归档格式 ----
# header : count(u32 LE) + nl(u8) + bundle(nl 字节)
# 条目   : name_len(u32 BE) + name + path_len(u32 BE) + path
#          + size(u64 BE) + data
# ★ size 是 u64 大端，写成 u32 会得到「看起来合理」的错值


def parse(raw):
    """返回 (header, entries)。entries 里每项含 name/path/size/off。"""
    if len(raw) < 5:
        raise ValueError('文件太短')
    count = struct.unpack_from('<I', raw, 0)[0]
    nl = raw[4]
    header = raw[:5 + nl]
    p = 5 + nl
    entries = []
    while p + 8 <= len(raw):
        try:
            nlen = struct.unpack_from('>I', raw, p)[0]
            if nlen == 0 or nlen > 4096 or p + 4 + nlen + 4 > len(raw):
                break
            name = raw[p + 4:p + 4 + nlen].decode('utf-8', 'replace')
            p2 = p + 4 + nlen
            plen = struct.unpack_from('>I', raw, p2)[0]
            if plen > 4096 or p2 + 4 + plen + 8 > len(raw):
                break
            path = raw[p2 + 4:p2 + 4 + plen].decode('utf-8', 'replace')
            p3 = p2 + 4 + plen
            size = struct.unpack_from('>Q', raw, p3)[0]
            off = p3 + 8
            if off + size > len(raw):
                break
            entries.append({'name': name, 'path': path,
                            'size': size, 'off': off})
            p = off + size
        except Exception:
            break
    return (header, count, entries, p)


def get_path(obj, dotted):
    cur = obj
    for k in dotted.split('.'):
        if isinstance(cur, list):
            cur = cur[int(k)]
        else:
            cur = cur[k]
    return cur


def patch_bytes(raw, mapping):
    """对 config.json 做等长替换。mapping: {'app.apiVersion.target': 6}"""
    header, count, entries, end = parse(raw)
    if end != len(raw):
        raise SystemExit('解析未用尽全部字节（%d/%d），拒绝修改' % (end, len(raw)))

    cfg = [e for e in entries if e['name'] == 'config.json']
    if len(cfg) != 1:
        raise SystemExit('找不到唯一的 config.json')
    cfg = cfg[0]
    old = raw[cfg['off']:cfg['off'] + cfg['size']]
    text = old.decode('utf-8')

    changed = []
    for key, newval in mapping.items():
        cur = get_path(json.loads(text), key)
        old_lit = json.dumps(cur, ensure_ascii=False)
        new_lit = newval if isinstance(newval, str) and newval.startswith('@') \
            else json.dumps(newval, ensure_ascii=False)
        if isinstance(newval, str) and newval.startswith('@'):
            new_lit = newval[1:]          # @raw 形式，原样写入
        if len(old_lit) != len(new_lit):
            raise SystemExit(
                '长度不一致：%s 由 %s → %s（%d → %d 字符）\n'
                '  等长替换要求长度相同，否则会破坏归档内所有偏移。'
                % (key, old_lit, new_lit, len(old_lit), len(new_lit)))
        # 用带引号的 key 精确定位，避免误匹配同名的其它字段
        needle = '"%s": %s' % (key.split('.')[-1], old_lit)
        if text.count(needle) != 1:
            raise SystemExit('定位不到唯一的 "%s": %s（出现 %d 次）'
                             % (key.split('.')[-1], old_lit,
                                text.count(needle)))
        text = text.replace(needle, '"%s": %s'
                           % (key.split('.')[-1], new_lit))
        changed.append('%s: %s → %s' % (key, old_lit, new_lit))

    newbytes = text.encode('utf-8')
    if len(newbytes) != cfg['size']:
        raise SystemExit('替换后 config.json 长度变了（%d → %d），拒绝写入'
                         % (cfg['size'], len(newbytes)))
    out = bytearray(raw)
    out[cfg['off']:cfg['off'] + cfg['size']] = newbytes
    return bytes(out), changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--in', dest='src', required=True)
    ap.add_argument('--out', dest='dst')
    ap.add_argument('--set', dest='sets', action='append', default=[],
                    help='点号路径=新值，如 app.apiVersion.target=6')
    ap.add_argument('--show', action='store_true', help='只打印 config.json')
    a = ap.parse_args()

    raw = open(a.src, 'rb').read()
    header, count, entries, end = parse(raw)
    print('文件     : %s（%d 字节）' % (a.src, len(raw)))
    print('count    : %d   bundle=%s' % (count,
                                        header[5:].decode('utf-8', 'replace')))
    print('条目     : %d 个，解析用尽 %d 字节 %s'
          % (len(entries), end, '✓' if end == len(raw) else '✗'))

    if a.show or not a.sets:
        cfg = [e for e in entries if e['name'] == 'config.json'][0]
        print('\n--- config.json ---')
        print(raw[cfg['off']:cfg['off'] + cfg['size']].decode('utf-8'))
        if not a.sets:
            return

    mapping = {}
    for s in a.sets:
        k, v = s.split('=', 1)
        try:
            mapping[k.strip()] = json.loads(v)
        except Exception:
            mapping[k.strip()] = v
    newraw, changed = patch_bytes(raw, mapping)
    if not a.dst:
        raise SystemExit('要写入请给 --out')
    open(a.dst, 'wb').write(newraw)
    print('\n已修改：')
    for c in changed:
        print('  ' + c)
    print('输出     : %s（%d 字节，与原件等长）' % (a.dst, len(newraw)))
    # 自证：除被改的 config.json 区段外，其余字节必须完全一致
    cfg = [e for e in entries if e['name'] == 'config.json'][0]
    a1 = raw[:cfg['off']] + raw[cfg['off'] + cfg['size']:]
    a2 = newraw[:cfg['off']] + newraw[cfg['off'] + cfg['size']:]
    print('其余字节完全一致: %s' % (a1 == a2))


if __name__ == '__main__':
    main()
