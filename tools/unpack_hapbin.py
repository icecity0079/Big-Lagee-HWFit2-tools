# -*- coding: utf-8 -*-
"""解包 Lite Wearable HAP 内的 .bin 归档（自适应两种条目头布局）。

实测发现两种条目头：
  A) 12 字节头：前 8 字节恒 0，后 4 字节为 size   → 用于 config.json / pack.info 等小文件
  B) 8  字节头：4 字节 0 + 4 字节 nextOffset      → 用于大文件
由于两种头无法从字节本身绝对区分，采用「按 A 解析，失败则回退 B」的试探式解码，
并在结束时校验消耗字节与总长是否吻合。
"""
import os
import struct
import sys
import zipfile


class Reader:
    def __init__(self, buf):
        self.b = buf
        self.off = 0

    def u32(self):
        v = struct.unpack_from('>I', self.b, self.off)[0]
        self.off += 4
        return v

    def u8(self):
        v = self.b[self.off]
        self.off += 1
        return v

    def take(self, n):
        if self.off + n > len(self.b):
            raise ValueError('越界: off=%d n=%d total=%d' % (self.off, n, len(self.b)))
        v = self.b[self.off:self.off + n]
        self.off += n
        return v


def parse(buf):
    r = Reader(buf)
    count = r.u32()
    nl = r.u8()
    bundle = r.take(nl).decode('utf-8', 'replace')

    entries = []
    for i in range(count):
        if r.off >= len(buf):
            entries.append(('<<EOF before entry %d>>' % i, b''))
            break
        name_len = r.u32()
        if name_len == 0 or name_len > 4096:
            entries.append(('<<bad name_len %d at off %d>>' % (name_len, r.off - 4), b''))
            break
        name = r.take(name_len).decode('utf-8', 'replace')

        # 尝试 A：12 字节头，size 在 +8
        saved = r.off
        ok = False
        try:
            head = buf[r.off:r.off + 12]
            if len(head) == 12 and head[:8] == b'\x00' * 8:
                size = struct.unpack_from('>I', head, 8)[0]
                if r.off + 12 + size <= len(buf):
                    r.off += 12
                    data = r.take(size)
                    entries.append((name, data))
                    ok = True
        except Exception:
            ok = False
        if ok:
            continue

        # 回退 B：8 字节头，+4 是下一偏移量
        r.off = saved
        head = buf[r.off:r.off + 8]
        nxt = struct.unpack_from('>I', head, 4)[0]
        r.off += 8
        if nxt <= r.off or nxt > len(buf):
            entries.append(('<<unparsed %s off=%d>>' % (name, saved), b''))
            break
        data = buf[r.off:nxt]
        r.off = nxt
        entries.append((name, data))

    return bundle, entries, r.off, len(buf)


def main():
    hap = sys.argv[1]
    outdir = sys.argv[2]
    z = zipfile.ZipFile(hap)
    bins = [n for n in z.namelist() if n.endswith('.bin')]
    print('HAP:', hap)
    print('内部 .bin:', bins)
    for bn in bins:
        raw = z.read(bn)
        bundle, entries, consumed, total = parse(raw)
        print('\n=== %s ===' % bn)
        print('bundle    :', bundle)
        print('条目数    :', len(entries))
        print('消耗/总长 : %d / %d   吻合=%s' % (consumed, total, consumed == total))
        print('-' * 64)
        dest = os.path.join(outdir, bn.replace('.bin', ''))
        for name, data in entries:
            print('  %9d  %s' % (len(data), name))
            if name.startswith('<<'):
                continue
            p = os.path.join(dest, name)
            os.makedirs(os.path.dirname(p) or dest, exist_ok=True)
            with open(p, 'wb') as f:
                f.write(data)
        print('-' * 64)
        print('已解出到:', dest)


if __name__ == '__main__':
    main()
