# -*- coding: utf-8 -*-
"""解析本包尾部 02 00 块的内部结构，并与参考包 01 00 块逐段对照。

本包尾部前 16 字节：
    02 00 | 10 42 | 00 0c b7 12 | 00 00 00 00 | 00 0c c7 54 | 30 82 10 3e ...
     ^cnt^  ^len^  ^--- u32 ---^  ^-- u32 --^  ^--- u32 ---^  ^^ PKCS#7 DER

参考包尾部前 16 字节：
    01 00 | 05 ea | 00 14 93 99 | 00 00 00 00 | 00 14 99 83 | {"version-name":...
"""
import struct
import sys
import zipfile


def tlv_end(b):
    p = 4
    nl = b[p]
    p += 1 + nl
    n = len(b)
    while p + 4 <= n:
        a = struct.unpack('>I', b[p:p + 4])[0]
        if a == 0 or a > 4096 or p + 4 + a > n:
            break
        q = p + 4 + a
        bb = struct.unpack('>I', b[q:q + 4])[0]
        q += 4
        if bb > 4096 or q + bb > n:
            break
        q += bb
        sz = struct.unpack('>Q', b[q:q + 8])[0]
        q += 8
        if q + sz > n:
            break
        p = q + sz
    return p


def analyze(name, path):
    z = zipfile.ZipFile(path)
    b = z.read(z.infolist()[0])
    e = tlv_end(b)
    t = b[e:]
    print('=' * 76)
    print('%s  尾部 %d B' % (name, len(t)))
    cnt = struct.unpack('<H', t[:2])[0]
    print('  cnt(u16 LE) = %d' % cnt)
    # 每块: u16 len, u32 a, u32 b, u32 c
    p = 2
    for i in range(cnt):
        if p + 14 > len(t):
            break
        ln = struct.unpack('>H', t[p:p + 2])[0]
        a = struct.unpack('>I', t[p + 2:p + 6])[0]
        bb = struct.unpack('>I', t[p + 6:p + 10])[0]
        c = struct.unpack('>I', t[p + 10:p + 14])[0]
        print('  blk%d @%-5d len=%-6d a=%-8d b=%-3d c=%d'
              % (i, p, ln, a, bb, c))
        # 块内容起始处（跳过 14 字节头）看前 24 字节
        body = t[p + 14:p + 14 + 24]
        print('       body: %s' % ' '.join('%02x' % x for x in body))
        print('       ascii: %r' % body[:24].decode('latin-1'))
        p += 14 + ln
    # 结尾固定尾
    print('  结束偏移 %d / 总长 %d，剩余 %d B' % (p, len(t), len(t) - p))
    print('  最后 40 字节: %s' % ' '.join('%02x' % x for x in t[-40:]))


analyze('腕上阅读器', 'G:/工具/HW fit2/腕上阅读器.hap')
analyze('本包', 'fit2media-install.hap')
