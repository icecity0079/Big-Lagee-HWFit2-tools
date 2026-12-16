# -*- coding: utf-8 -*-
"""重建 Lite bin 归档：允许改 config.json 的**长度**（不止等长替换）。

★ 与 patch_config.py 的分工
    patch_config.py  只做等长字节替换，风险最小，但改不了长度
    本工具           完整重建，能增删字段；靠「重解析自证」保证正确

★ 归档格式（逐字节验证自参考包与 Gradle 产出）
    header : u32 LE(固定 0xBE=190) + u8(bundle 长度) + bundle
              ★ 前 4 字节**不是条目数** —— 四个样本（3 个可安装参考包
                和我们的包）全都是 190，而实际条目都是 93 个。
                它更像格式版本标记，重建时原样保留。
    条目   : name_len(u32 BE) + name
             path_len(u32 BE) + path
             size(u64 BE) + data
      ★ size 是 u64 大端。

★ 自证：重建后再解析一遍，必须恰好用尽全部字节，且条目数、名字、顺序与
  原件一致，只有目标字段变化。
"""
import json
import struct
import sys


def parse(raw):
    """返回 (header_prefix, entries)，header_prefix = 5+bundlelen 字节。"""
    assert raw[:4] == b'\xbe\x00\x00\x00', '前 4 字节不是 0xBE'
    nl = raw[4]
    head = raw[:5 + nl]
    p = 5 + nl
    ents = []
    while p + 8 <= len(raw):
        nlen = struct.unpack_from('>I', raw, p)[0]
        if nlen == 0 or nlen > 4096 or p + 4 + nlen + 4 > len(raw):
            break
        name = raw[p + 4:p + 4 + nlen].decode('utf-8')
        q = p + 4 + nlen
        plen = struct.unpack_from('>I', raw, q)[0]
        if plen > 4096 or q + 4 + plen + 8 > len(raw):
            break
        path = raw[q + 4:q + 4 + plen].decode('utf-8')
        r = q + 4 + plen
        size = struct.unpack_from('>Q', raw, r)[0]
        off = r + 8
        if off + size > len(raw):
            break
        ents.append({'name': name, 'path': path,
                     'size': size, 'data': raw[off:off + size]})
        p = off + size
    if p != len(raw):
        raise ValueError('解析未用尽字节（%d/%d）' % (p, len(raw)))
    return head, ents


def build(head, ents):
    out = [head]
    for e in ents:
        nb = e['name'].encode('utf-8')
        pb = e['path'].encode('utf-8')
        out.append(struct.pack('>I', len(nb)))
        out.append(nb)
        out.append(struct.pack('>I', len(pb)))
        out.append(pb)
        out.append(struct.pack('>Q', len(e['data'])))
        out.append(e['data'])
    return b''.join(out)


def fix_config(raw, transform):
    """transform(cfg_dict) -> new_dict"""
    head, ents = parse(raw)
    hit = [e for e in ents if e['name'] == 'config.json']
    if len(hit) != 1:
        raise SystemExit('找不到唯一 config.json')
    e = hit[0]
    cfg = json.loads(e['data'].decode('utf-8'))
    new = transform(cfg)
    e['data'] = json.dumps(new, ensure_ascii=False, indent=4).encode('utf-8')
    rebuilt = build(head, ents)

    # 自证
    head2, ents2 = parse(rebuilt)
    assert head2 == head
    assert len(ents2) == len(ents)
    for a, b in zip(ents, ents2):
        assert a['name'] == b['name'] and a['path'] == b['path']
    return rebuilt


def main():
    src, dst = sys.argv[1], sys.argv[2]
    raw = open(src, 'rb').read()
    head, ents = parse(raw)
    cfg_e = [e for e in ents if e['name'] == 'config.json'][0]
    cfg = json.loads(cfg_e['data'].decode('utf-8'))

    print('原 config.json（%d 字节）：' % cfg_e['size'])
    print('  deviceConfig :', json.dumps(cfg.get('deviceConfig'),
                                       ensure_ascii=False))
    print('  module 键    :', sorted(cfg['module'].keys()))

    def tf(c):
        # 1) deviceConfig 只允许 keepAlive；debug 是 Gradle debug 构建残留
        c['deviceConfig'] = {}
        # 2) 补 distroFilter（三个可安装参考包都有）
        if 'distroFilter' not in c['module']:
            c['module']['distroFilter'] = {
                'screenShape': {'value': ['rect'], 'policy': 'include'},
                'screenWindow': {'value': ['336*480'], 'policy': 'include'},
            }
        return c

    out = fix_config(raw, tf)
    open(dst, 'wb').write(out)

    h2, e2 = parse(out)
    cfg2 = json.loads([e for e in e2 if e['name'] == 'config.json'][0]['data']
                      .decode('utf-8'))
    print()
    print('新 config.json：')
    print('  deviceConfig :', json.dumps(cfg2.get('deviceConfig'),
                                       ensure_ascii=False))
    print('  module 键    :', sorted(cfg2['module'].keys()))
    print('  distroFilter :', json.dumps(cfg2['module'].get('distroFilter'),
                                       ensure_ascii=False))
    print()
    print('重建 %d → %d 字节，条目 %d 个，重解析自证 ✓'
          % (len(raw), len(out), len(e2)))


if __name__ == '__main__':
    main()
