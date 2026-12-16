"""生成 Lite Wearable 需要的真 PNG 图标（无第三方依赖，纯 struct+zlib）。

用法:
    python -X utf8 tools/make_icon.py <输出路径> [尺寸]

为什么需要这个脚本：仓库 resources/base/media/ 里只有 frame_*.jpg（逐帧视频抽帧），
没有 icon.png；而 config.json 的 abilities[].icon 引用了 $media:icon。把 jpg 改名成
icon.png 不行——restool 会按扩展名当 PNG 解析，遇到 ffd8ffe0 直接报错。

★★★ 2026-12-15 图标问题演进（三轮）★★★
   第一轮：icon.png 整块不透明（#101830 深蓝）→ 桌面是实心靛蓝方块。
           参考包实测：西窗烛/腕上阅读器/我要敲木鱼 三个的四角 alpha 全是 0，
           全透明像素约 20%（= 圆形外切四角面积）。改成圆形主体 + 圆外透明。
   第二轮：还是「绿色圈 + 绿色方块」—— 图形本身是「圆环 + 中心方块」，
           虽然四角透明了，但那个形状确实难看。
   第三轮（现在）：改成 实心青绿渐变圆 + 白色播放三角。
           图形定义搬到 tools/icon_art.py 作唯一真源，
           make_bin_icon.py 调用同一个 render_rgba()，保证 .png 与 .bin
           是同一张图的两个编码（以前两边各画一套，观感不一致）。

   ★ 硬约束：icon.png / icon.bin / icon_small.png / icon_small.bin
     四个文件必须**同源同图**，只改尺寸。
"""
import os
import struct
import sys
import zlib

# ★ 图形真源（与本文件同目录）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from icon_art import render_rgba  # noqa: E402


def _chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack('>I', len(data)) + tag + data
            + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path: str, size: int = 114) -> None:
    """画应用图标并写成 PNG（图形定义见 tools/icon_art.py）。"""
    px = render_rgba(size)
    rows = []
    for y in range(size):
        row = bytearray(b'\x00')  # filter type 0
        for x in range(size):
            row += bytes(px[y * size + x])
        rows.append(bytes(row))
    raw = b''.join(rows)

    ihdr = struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)  # 8bit RGBA
    png = (b'\x89PNG\r\n\x1a\n'
           + _chunk(b'IHDR', ihdr)
           + _chunk(b'IDAT', zlib.compress(raw, 9))
           + _chunk(b'IEND', b''))

    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(os.path.abspath(path), 'wb') as f:
        f.write(png)

    # 自证：四角必须全透明，否则就是又画成方块了
    corner_alpha = px[0][3]
    n_trans = sum(1 for p in px if p[3] == 0)
    print('已写入 %s  (%d 字节, %dx%d RGBA, 四角 alpha=%d, 透明 %.1f%%)'
          % (os.path.abspath(path), len(png), size, size,
             corner_alpha, 100.0 * n_trans / len(px)))
    if corner_alpha != 0:
        raise SystemExit('✗ 图标四角不透明 —— 会显示成方块，拒绝继续')


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'icon.png'
    sz = int(sys.argv[2]) if len(sys.argv) > 2 else 114
    write_png(out, sz)
