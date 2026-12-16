# -*- coding: utf-8 -*-
"""
v40：把帧序列改成「PNG + .bin 成对」，与参考包 image 资源形态一致。

诊断结论（v39 诊断包）：I9 静态 src / I10 动态 src 都无图像。
对照参考包 assets/js/default/common/res/img/ 发现每张被 HML 引用的 png
都成对配有 .bin，例如：
    home_ico_set.png   3790 B
    home_ico_set.bin   8472 B   ← 8B 头 + 46*46*4
Lite 设备渲染 image 时读的是 .bin 像素数据，我们只有 .jpg → 无图。

bin 格式（照抄 ace-loader/lib/lite/lite-image2bin.js）：
    uint32 LE = 256
    uint32 LE = (width) + (height << 16)
    每像素 4 字节，顺序 B,G,R,A，逐行扫描

★ 体积关键：288×288 每帧 324KB ×24 = 7.76MB → 卡安装（历史踩坑）。
  这里缩到 128×128 → 每帧 64KB ×24 = 1.57MB，加 PNG 约 0.2MB，安全。
"""
import io
import os
import struct
import glob
from PIL import Image

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), '..'))
MEDIA = os.path.join(ROOT, 'entry', 'src', 'main', 'resources', 'base', 'media')
MANIFEST = os.path.join(ROOT, 'entry', 'src', 'main', 'js', 'default',
                        'common', 'frames', 'manifest.js')
SIZE = (128, 128)


def make_bin(png_path, bin_path):
    im = Image.open(png_path).convert('RGBA')
    w, h = im.size
    px = im.load()
    out = bytearray()
    out += struct.pack('<II', 256, w + (h << 16))
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            out += bytes((b, g, r, a))
    with open(bin_path, 'wb') as f:
        f.write(bytes(out))
    return len(out)


def main():
    jpgs = sorted(glob.glob(os.path.join(MEDIA, 'frame_*.jpg')))
    if not jpgs:
        raise SystemExit('没有找到 frame_*.jpg，无法生成')
    total_png = total_bin = 0
    for f in jpgs:
        stem = os.path.splitext(os.path.basename(f))[0]
        png = os.path.join(MEDIA, stem + '.png')
        bn = os.path.join(MEDIA, stem + '.bin')
        im = Image.open(f).convert('RGB').resize(SIZE, Image.LANCZOS)
        im.save(png, 'PNG', optimize=True)
        total_png += os.path.getsize(png)
        total_bin += make_bin(png, bn)
    print('帧数:', len(jpgs))
    print('PNG 合计: %.2f MB | BIN 合计: %.2f MB | 总计: %.2f MB'
          % (total_png / 1048576, total_bin / 1048576,
             (total_png + total_bin) / 1048576))

    # manifest 的 FRAMES 路径 .jpg → .png
    s = io.open(MANIFEST, encoding='utf-8').read()
    s = s.replace('/common/frames/frame_', '/common/frames/frame_').replace(
        '.jpg\'', '.png\'')
    # 注释里的用法说明同步
    s = s.replace('frame_000.jpg ...', 'frame_000.png ...')
    s = s.replace('/common/frames/frame_NNN.jpg', '/common/frames/frame_NNN.png')
    s = s.replace('build/media/frame_NNN.jpg', 'build/media/frame_NNN.png')
    io.open(MANIFEST, 'w', encoding='utf-8', newline='\n').write(s)
    print('manifest FRAMES → png:', s.count("'/common/frames/frame_"),
          '| 残留 .jpg 路径:', s.count("'/common/frames/frame_") and
          s.count('.jpg\''))


if __name__ == '__main__':
    main()
