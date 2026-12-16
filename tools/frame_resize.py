#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按比例或帧间隔缩放 / 抽帧，用来把 HAP 从 43 MB 压下来。

★ 为什么需要这个
  Lite Wearable 打包时会把 JPG 解码成**未压缩 RGBA**：
      336 × 336 × 4 + 8 = 451,592 B / 帧
  48 帧 = 20.67 MB 是硬成本，和 JPG 本身多小无关（源 JPG 才 0.90 MB）。
  所以想减体积只有两条路：**降分辨率**或**减帧数**。

★ 用法
  # 看一眼各方案的体积，不实际改文件
  python -X utf8 tools/frame_resize.py --plan

  # 缩到 252×252（观感损失可接受，体积降到 55%）
  python -X utf8 tools/frame_resize.py --size 252

  # 每 2 帧取 1 帧（48 → 24 帧，体积减半，动画变慢）
  python -X utf8 tools/frame_resize.py --every 2

  # 两者组合
  python -X utf8 tools/frame_resize.py --size 252 --every 2

  # 改回原始状态（从备份还原）
  python -X utf8 tools/frame_resize.py --restore

★ 备份放在 resources/base/media_orig/，只备份一次，--restore 从它还原。
★ 改完必须重新编译打包，HAP 才会变小。
"""

import glob
import io
import os
import shutil
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, 'entry', 'src', 'main', 'resources', 'base', 'media')
BACKUP = os.path.join(ROOT, 'entry', 'src', 'main', 'resources', 'base', 'media_orig')

# Lite 打包后的每帧字节数（RGBA + 8 字节头）
def frame_bytes(w):
    return w * w * 4 + 8


def frames():
    return sorted(glob.glob(os.path.join(MEDIA, 'frame_*.jpg')))


def jpeg_size(path):
    """从 JPEG 的 SOF 段读宽高（不依赖 PIL）。"""
    d = open(path, 'rb').read()
    i = 2
    while i < len(d) - 9:
        if d[i] != 0xFF:
            i += 1
            continue
        m = d[i + 1]
        if m in (0xC0, 0xC1, 0xC2, 0xC3):
            h, w = struct.unpack('>HH', d[i + 5:i + 9])
            return w, h
        if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        if i + 4 > len(d):
            break
        ln = struct.unpack('>H', d[i + 2:i + 4])[0]
        i += 2 + ln
    return None


def try_pil():
    try:
        from PIL import Image
        return Image
    except ImportError:
        return None


def show_plan():
    fs = frames()
    if not fs:
        print('没找到 frame_*.jpg，检查路径：' + MEDIA)
        return 1
    w, h = jpeg_size(fs[0]) or (0, 0)
    n = len(fs)
    cur = n * frame_bytes(w) / 1048576.0
    print('当前：%d 帧 × %d×%d  →  Lite 打包后约 %.1f MB' % (n, w, h, cur))
    print('（注意：Gradle 链会再多存一份同名 .jpg.bin，实际 HAP 约是此值的 2 倍）')
    print('')
    print('%-22s %-10s %-10s %s' % ('方案', '体积(MB)', '相对当前', '观感代价'))
    print('-' * 68)
    rows = [
        ('保持 %d×%d / %d 帧' % (w, h, n), n * frame_bytes(w) / 1048576.0, '基准', '无'),
        ('降帧 %d×%d / %d 帧' % (w, h, n // 2), (n // 2) * frame_bytes(w) / 1048576.0,
         '50%', '动画变慢'),
        ('降分辨率 252×252 / %d 帧' % n, n * frame_bytes(252) / 1048576.0,
         '56%', '轻微模糊'),
        ('252×252 / %d 帧' % (n // 2), (n // 2) * frame_bytes(252) / 1048576.0,
         '28%', '模糊+慢'),
        ('168×168 / %d 帧' % n, n * frame_bytes(168) / 1048576.0,
         '25%', '明显模糊'),
    ]
    for name, mb, rel, cost in rows:
        flag = ''
        if mb <= 20:
            flag = '  ✓上架达标'
        print('%-22s %-10.1f %-10s %s%s' % (name, mb, rel, cost, flag))
    print('')
    print('★ Fit 2 屏幕就是 336×336，降到 168 会明显发虚。')
    print('★ 自用侧载没有 20 MB 限制，43 MB 也能装，只是蓝牙传输慢。')
    return 0


def do_resize(size, every):
    Image = try_pil()
    if not Image:
        print('[X] 需要 Pillow。装：python -m pip install pillow')
        return 1
    fs = frames()
    if not fs:
        print('[X] 没找到 frame_*.jpg')
        return 1

    # 只在第一次操作前备份
    if not os.path.isdir(BACKUP):
        os.makedirs(BACKUP)
        for f in fs:
            shutil.copy2(f, BACKUP)
        print('已备份原始帧到 %s' % BACKUP)
    else:
        print('备份已存在，跳过备份')

    # 抽帧：保留 0, every, 2*every, ...
    keep = fs[::every] if every > 1 else fs

    # ★ 先读出所有图像到内存，再删源文件。
    #   原实现是「先 os.remove 全部，再循环 Image.open(src)」——
    #   删的正是待读的文件，第一次 --size 就必然 FileNotFoundError。
    loaded = []
    for src in keep:
        img = Image.open(src).convert('RGB')
        if size and size != img.width:
            img = img.resize((size, size), Image.LANCZOS)
        loaded.append(img)

    # 现在才清空 media 下的 frame_*.jpg
    for f in fs:
        os.remove(f)

    for idx, img in enumerate(loaded):
        out = os.path.join(MEDIA, 'frame_%03d.jpg' % idx)
        img.save(out, 'JPEG', quality=88, optimize=True)

    # manifest.js 里的帧数要同步改，否则会索引越界
    total = len(keep)
    print('')
    print('完成：%d 帧（原 %d 帧）' % (total, len(fs)))
    w = size or jpeg_size(keep[0])[0]
    print('预计 Lite 打包后：%.1f MB（Gradle 链约 %.1f MB）'
          % (total * frame_bytes(w) / 1048576.0,
             total * frame_bytes(w) * 2 / 1048576.0))
    print('')
    print('★ 下一步必须同步帧数：检查 entry/src/main/js/default/common/frames/manifest.js')
    print('  里的总数是否等于 %d，以及 player.js 里循环上限。' % total)
    print('★ 然后重新编译打包：Build Hap(s) 或 build.bat')
    return 0


def do_restore():
    if not os.path.isdir(BACKUP):
        print('[X] 没有备份，无法还原')
        return 1
    for f in frames():
        os.remove(f)
    bks = sorted(glob.glob(os.path.join(BACKUP, 'frame_*.jpg')))
    for f in bks:
        shutil.copy2(f, MEDIA)
    print('已从备份还原 %d 帧' % len(bks))
    return 0


def main():
    if '--plan' in sys.argv:
        return show_plan()
    if '--restore' in sys.argv:
        return do_restore()

    size = 0
    every = 1
    for i, a in enumerate(sys.argv):
        if a == '--size' and i + 1 < len(sys.argv):
            size = int(sys.argv[i + 1])
        if a == '--every' and i + 1 < len(sys.argv):
            every = int(sys.argv[i + 1])

    if not size and every <= 1:
        print(__doc__)
        return 0
    return do_resize(size, every)


if __name__ == '__main__':
    sys.exit(main())
