# -*- coding: utf-8 -*-
"""解析 Lite Wearable HAP 内的 .bin 归档 —— 完全解开的版本（2026-12-15）。

★★ 这份文件解决了「解压失败」的根因定位 ★★

为什么需要它
   用 hmos_app_packing_tool.jar 手工打出来的是**标准 ZIP**
       PK\\x03\\x04 开头，169 个条目（assets/..., config.json ...）
   而华为官方 Gradle 链打出来的是**单文件 .bin 归档**
       1 个条目 entry-debug-unsigned.bin，里面是自定义二进制归档

   Lite Wearable 是 LiteOS，**没有 zip 解压能力**，它按自己的归档格式去读。
   拿到 ZIP 结构 → 解析头部就崩 → 调测助手报「解压失败」。
   这解释了为什么 unzip -t 全 OK、官方 unpacking_tool 也能解，但表就是装不上。

★ 归档格式（逐字节核实，2026-12-15，在 43 MB 官方包上 165 条全部跑通，
  消耗 45,052,666 / 45,052,666 完全吻合）
      count    : u32 小端
      nl       : u8
      bundle   : nl 字节 UTF-8
      条目 × count：
          name_len : u32 大端
          name     : name_len 字节 UTF-8
          path_len : u32 大端          ← 可能是 0（顶层文件如 config.json）
          path     : path_len 字节 UTF-8
          size     : u64 大端          ← ★ 只有 8 字节，没有额外 flag 字段
          data     : size 字节

  ★ 关键踩坑：size 是 **u64 大端、占 8 字节**。
    写成 u32 就会把 config.json 的 size 读成 0、把 frame 的读成 0x00010000=65536，
    两种错都「看起来像个合理的数」，于是彻底走偏。
    正确值：config.json=1244，frame_000.bin=451592（=336×336×4+8）。

用法：
    python -X utf8 tools/parse_hapbin2.py <hap路径>
    python -X utf8 tools/parse_hapbin2.py <hap路径> --dump <输出目录>
"""
import os
import struct
import sys
import zipfile


def parse(raw):
    total = len(raw)
    count = struct.unpack_from('<I', raw, 0)[0]
    nl = raw[4]
    bundle = raw[5:5 + nl].decode('utf-8', 'replace')
    p = 5 + nl

    entries = []
    for i in range(count):
        if p + 4 > total:
            entries.append(('<<EOF@%d>>' % i, '', 0, p))
            break
        name_len = struct.unpack_from('>I', raw, p)[0]
        if name_len == 0 or name_len > 4096 or p + 4 + name_len > total:
            entries.append(('<<bad name_len=%d@%d>>' % (name_len, p), '', 0, p))
            break
        name = raw[p + 4:p + 4 + name_len].decode('utf-8', 'replace')
        p += 4 + name_len

        # path（可能为空，此时 path_len == 0）
        path = ''
        if p + 4 <= total:
            path_len = struct.unpack_from('>I', raw, p)[0]
            if path_len > 4096 or p + 4 + path_len + 8 > total:
                entries.append(('<<bad path_len=%d@%d>>' % (path_len, p), '', 0, p))
                break
            if path_len:
                path = raw[p + 4:p + 4 + path_len].decode('utf-8', 'replace')
            p += 4 + path_len

        if p + 8 > total:
            entries.append((name, path, 0, p))
            break
        size = struct.unpack_from('>Q', raw, p)[0]       # ★ u64 大端，8 字节
        data_off = p + 8
        if data_off + size > total:
            entries.append((name, path, -1, p))
            break
        entries.append((name, path, size, data_off))
        p = data_off + size

    return bundle, count, entries, p, total


def main():
    hap = sys.argv[1]
    dump = None
    if '--dump' in sys.argv:
        dump = sys.argv[sys.argv.index('--dump') + 1]

    z = zipfile.ZipFile(hap)
    bins = [n for n in z.namelist() if n.endswith('.bin')]
    for bn in bins:
        raw = z.read(bn)
        bundle, count, entries, consumed, total = parse(raw)
        print('HAP     :', hap)
        print('bin     :', bn, '(%.2f MB)' % (total / 1048576.0))
        print('bundle  :', bundle)
        print('声明条目: %d' % count)
        print('实际解析: %d   消耗 %d / %d   吻合=%s'
              % (len(entries), consumed, total, consumed == total))
        print('-' * 92)
        print('%-30s %12s  %s' % ('name', 'size', 'path'))
        print('-' * 92)
        tot = 0
        bad = 0
        for name, path, size, off in entries:
            if size < 0:
                bad += 1
                print('%-30s %12s  %s' % (name[:30], '<?>', path))
                continue
            tot += size
            print('%-30s %12d  %s' % (name[:30], size, path))
            if dump:
                target = os.path.join(dump, name.lstrip('/'))
                os.makedirs(os.path.dirname(target) or dump, exist_ok=True)
                with open(target, 'wb') as f:
                    f.write(raw[off:off + size])
        print('-' * 92)
        print('条目总计 %.2f MB   异常 %d 条   归档总长 %.2f MB'
              % (tot / 1048576.0, bad, total / 1048576.0))
        if dump:
            print('已解出到:', dump)


if __name__ == '__main__':
    main()
