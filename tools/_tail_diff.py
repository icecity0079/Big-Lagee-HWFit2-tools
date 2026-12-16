# -*- coding: utf-8 -*-
"""对比参考包与本包的内层尾部签名块结构，找出「安装卡死」的结构性差异。

★ 已确认的关键差异：
    三个可安装参考包  尾部前 2 字节 = 01 00，长度 ~3538~3561 B
    本包              尾部前 2 字节 = 02 00，长度 6134 B
  02 00 很可能是「签名块版本 2 / 块数 2」，而设备只认 01 00 那种布局。
"""
import struct
import sys
import zipfile

FILES = [
    ('腕上阅读器', 'G:/工具/HW fit2/腕上阅读器.hap'),
    ('西窗烛',     'G:/工具/HW fit2/西窗烛.hap'),
    ('我要敲木鱼', 'G:/工具/HW fit2/我要敲木鱼.hap'),
    ('本包',       'fit2media-install.hap'),
]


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


def hx(b, n=48):
    return ' '.join('%02x' % c for c in b[:n])


for name, path in FILES:
    z = zipfile.ZipFile(path)
    b = z.read(z.infolist()[0])
    e = tlv_end(b)
    tail = b[e:]
    print('=' * 74)
    print('%s   内层 %d B   TLV 结束 %d   尾部 %d B' % (name, len(b), e, len(tail)))
    print('  尾部前 48 字节:')
    print('    ' + hx(tail, 48))
    print('  尾部后 48 字节:')
    print('    ' + hx(tail[-48:], 48))

    # 按 01 00 / 02 00 头解析：u16 count 后跟指向 TLV 内的偏移
    cnt = struct.unpack('<H', tail[:2])[0]
    print('  头 u16 = %d' % cnt)
    # 尝试按「若干条 (u16 tag, u32 off) 记录」解析
    for i in range(min(cnt, 6)):
        off = 2 + i * 6
        if off + 6 > len(tail):
            break
        tag, val = struct.unpack('>HI', tail[off:off + 6])
        print('    rec%d tag=0x%04x val=%d' % (i, tag, val))
    print()
