# -*- coding: utf-8 -*-
"""精确核对内层 TLV 头部的 count 与实际条目数、以及尾部签名块位置。

★ 为什么单独写这个：
  「安装一直转圈不结束」除了体积过大，还有一个隐蔽原因 ——
  内层 TLV 头部声明的 count 与实际写入的条目数不一致。
  设备按 count 循环读取，读不够就一直等 → 永远「安装中」。
"""
import io
import struct
import sys
import zipfile

HAP = sys.argv[1] if len(sys.argv) > 1 else 'fit2media-install.hap'

z = zipfile.ZipFile(HAP)
inner = z.read(z.infolist()[0])
print('内层总长: %d B (%.2f MB)' % (len(inner), len(inner) / 1048576.0))

# ---- 头部 ----
p = 0
count = struct.unpack_from('<I', inner, p)[0]
p += 4
nl = inner[p]
p += 1
bundle = inner[p:p + nl].decode('utf-8', 'replace')
p += nl
print('头部 count(u32 LE) = %d' % count)
print('头部 bundle        = %r  (nl=%d)' % (bundle, nl))
print('头部结束偏移       = %d' % p)

# ---- 逐条扫描 ----
ents = []
n = len(inner)
while p + 4 <= n:
    a = struct.unpack('>I', inner[p:p + 4])[0]
    if a == 0 or a > 4096 or p + 4 + a > n:
        break
    q = p + 4
    name = inner[q:q + a].decode('utf-8', 'replace')
    q += a
    if q + 4 > n:
        break
    b = struct.unpack('>I', inner[q:q + 4])[0]
    q += 4
    if b > 4096 or q + b > n:
        break
    path = inner[q:q + b].decode('utf-8', 'replace')
    q += b
    if q + 8 > n:
        break
    sz = struct.unpack('>Q', inner[q:q + 8])[0]
    q += 8
    if q + sz > n:
        break
    ents.append((name, path, sz))
    p = q + sz

print('\n实际扫出条目 = %d' % len(ents))
print('count 与实际一致: %s' % ('✓' if count == len(ents) else '✗ 不一致！会导致安装卡死'))
print('TLV 结束偏移 = %d，剩余 %d B' % (p, n - p))

# ---- 尾部签名块 ----
tail = inner[p:]
print('\n尾部长度 = %d B' % len(tail))
print('尾部前 2 字节 = %r  (期望 b"\\x02\\x00")' % tail[:2])
print('尾部前 16 字节 hex = %s' % tail[:16].hex())

# ---- 重复检查 ----
seen = {}
dup = []
for name, path, sz in ents:
    k = (name, path)
    if k in seen:
        dup.append(k)
    seen[k] = 1
print('\n重复 name+path = %d 个 %s' % (len(dup), dup[:5] if dup else ''))

# ---- 空条目检查 ----
zeros = [(nm, pa) for nm, pa, s in ents if s == 0]
print('零字节条目 = %d 个 %s' % (len(zeros), zeros[:5] if zeros else ''))
