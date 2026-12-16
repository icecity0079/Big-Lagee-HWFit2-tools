# -*- coding: utf-8 -*-
"""按本工程已验证的 TLV 格式解包任意 Lite HAP（含参考包）。

格式（与 _verify_pkg.py 完全一致，实测可用）：
    header : count(u32 LE) + nl(u8) + bundle(nl bytes)
    条目   : u32 BE nameLen + name
             u32 BE pathLen + path
             u64 BE size    + data
    尾部   : 签名块，以 02 00 开头

用法：
    python tools/ref_unpack.py <hap> <outdir>
"""
import io
import os
import struct
import sys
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
            if a == 0 or p + a > n or a > 4096:
                break
            nm = blob[p:p + a].decode('utf-8', 'replace')
            p += a
            b = struct.unpack('>I', blob[p:p + 4])[0]
            p += 4
            if p + b > n or b > 4096:
                break
            pa = blob[p:p + b].decode('utf-8', 'replace')
            p += b
            sz = struct.unpack('>Q', blob[p:p + 8])[0]
            p += 8
            if p + sz > n:
                break
            ents.append({'name': nm, 'path': pa, 'data': blob[p:p + sz]})
            p += sz
        except Exception as ex:
            print('  解析中断 @%d : %s' % (p, ex))
            break
    return ents, p, n


def main():
    hap, outdir = sys.argv[1], sys.argv[2]
    z = zipfile.ZipFile(hap)
    inner_name = z.infolist()[0].filename
    blob = z.read(inner_name)
    print('HAP     : %s' % hap)
    print('内层    : %s  %.2f MB' % (inner_name, len(blob) / 1048576.0))
    ents, used, total = parse_inner(blob)
    print('条目    : %d 个   TLV用掉 %d / 总长 %d' % (len(ents), used, total))
    tail = blob[used:used + 2]
    print('尾部前2 : %r' % tail)
    print('-' * 70)
    for e in ents:
        print('  %9d  %-40s %s' % (len(e['data']), e['name'], e['path']))
        dst = os.path.join(outdir, e['path'].lstrip('/'), e['name'])
        os.makedirs(os.path.dirname(dst) or outdir, exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(e['data'])
    print('-' * 70)
    print('已解出到: %s' % outdir)


if __name__ == '__main__':
    main()
