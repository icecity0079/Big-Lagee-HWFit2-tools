# -*- coding: utf-8 -*-
"""生成 Lite Wearable 的 .bin 位图（ace-loader 的转换产物格式）。

★ 格式（从 3 个可安装参考包逐字节确认）
    offset 0 : 00 01 00 00        magic
    offset 4 : u16 LE  宽
    offset 6 : u16 LE  高
    offset 8 : 像素数据 RGBA8888（行优先，无 padding）
    总长 = 8 + w*h*4

用法：
    python -X utf8 tools/make_bin_icon.py out.bin 80

★★★ 与 make_icon.write_png 同源（硬约束）★★★
   以前这里画「圆角方块」、make_icon 画「整块不透明方形」，
   同一个图标在包里有两个版本：
       icon.bin  四角透明（正确）
       icon.png  整块不透明（错）  ← 桌面图标读的是它 → 靛蓝方块
   现在两边都调用 tools/icon_art.render_rgba()，图形定义只有一份，
   逐像素必然一致。改图标只需改 icon_art.py。
"""
import os
import struct
import sys

# ★ 图形真源（与本文件同目录）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from icon_art import render_rgba  # noqa: E402

MAGIC = b'\x00\x01\x00\x00'


def make_bin_icon(path, size=80, bg=None, fg=None):
    """圆形图标，RGBA8888。bg/fg 参数保留兼容，实际图形见 icon_art.py。"""
    px = render_rgba(size)
    body = b''.join(bytes(p) for p in px)
    data = MAGIC + struct.pack('<H', size) + struct.pack('<H', size) + body
    with open(path, 'wb') as f:
        f.write(data)
    assert len(data) == 8 + size * size * 4, '大小不符'
    # 自证：四角必须透明
    if px[0][3] != 0:
        raise SystemExit('✗ .bin 四角不透明 —— 会显示成方块，拒绝继续')
    n_trans = sum(1 for p in px if p[3] == 0)
    print('已写入 %s  (%d 字节, %dx%d RGBA, 透明 %.1f%%)'
          % (path, len(data), size, size, 100.0 * n_trans / len(px)))
    return data


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'icon.bin'
    sz = int(sys.argv[2]) if len(sys.argv) > 2 else 80
    make_bin_icon(out, sz)
