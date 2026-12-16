#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
video2frames.py —— 把视频/动图拆成 Lite Wearable 可用的帧序列，并生成 manifest.js

FIT 2 没有视频解码器，只能靠 image-animator 逐帧播图。
这个脚本负责「拆帧 + 压尺寸 + 命名 + 写清单」四件事。

用法：
  # 1) 从视频拆（需要 ffmpeg）
  python video2frames.py video.mp4 -o ../entry/src/main/resources/base/media \
      --fps 8 --width 336 --height 336 --max-frames 120 --title "我的动画"

  # 2) 从图片目录批量规整（不需要 ffmpeg）
  python video2frames.py ./imgs -o ../entry/src/main/resources/base/media \
      --width 336 --height 336 --title "手绘图"

  # 3) 生成演示帧（不需要任何素材，用来验证工程能跑通）
  python video2frames.py --demo -o ../entry/src/main/resources/base/media

参数说明：
  --fps          抽帧帧率，默认 8。手表上 8~12fps 观感最自然，再高会卡。
  --width/height 目标尺寸，默认 336x336（FIT 2 屏宽 336，方屏区最佳）
  --max-frames   帧数上限，默认 120。帧数 × 单帧体积 ≈ HAP 体积，别贪。
  --quality      JPG 质量（PNG 忽略），默认 80
  --png          输出 PNG（无损但体积大，纯线条图可考虑）
  --no-manifest  只出图，不改 manifest.js

产物：
  frame_000.png ... frame_NNN.png  落在 media 目录
  manifest.js                       自动更新 FRAMES 数组
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

IMG_EXTS = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
VIDEO_EXTS = ('.mp4', '.mov', '.mkv', '.avi', '.webm', '.m4v', '.gif')

MANIFEST_TPL_HEAD = """/**
 * 帧序列清单 —— 由 tools/video2frames.py 自动生成，也可手写。
 *
 * 用法：
 *   1) 把帧图放进 entry/src/main/resources/base/media/，命名 frame_000.png ...
 *   2) 下面 FRAMES 数组按顺序列出，用 $r('app.media.xxx') 引用（编译期展开）
 *   3) CLIP 里写标题与帧率
 *
 * 资源预算（FIT 2 实测建议）：
 *   单帧 168x240 ~ 336x480，PNG/JPG，单帧 <= 30KB
 *   帧数 <= 150，HAP 总体积 <= 3MB
 *   超过这个量，安装会慢、播放会卡。
 */

export const CLIP = {
  title: __TITLE__,
  fps: __FPS__,          // 默认播放帧率
  loop: true       // 是否循环
};

// 由 tools/video2frames.py 生成时会自动替换这一段。
// 手写时按 $r('app.media.frame_000') 的形式逐个列出。
export const FRAMES = [
__FRAMES__
];

/** 无素材时的兜底提示 */
export const EMPTY_HINT = '还没有帧素材。请把图片放到 resources/base/media/ 目录，然后在 common/frames/manifest.js 里登记，或用 tools/video2frames.py 从视频批量生成。';
"""



def log(msg):
    print(msg, flush=True)


def die(msg):
    print('[ERROR] ' + msg, file=sys.stderr)
    sys.exit(1)


# ---------------- ffmpeg 定位 ----------------
def find_ffmpeg():
    # 1) PATH
    p = shutil.which('ffmpeg')
    if p:
        return p
    # 2) 工作区自带
    for cand in (
        os.path.join(os.path.dirname(__file__), 'bin', 'ffmpeg.exe'),
        r'E:\VSCodeFile\WorkBuddy\2026-10-06-17-49-25\tools\bin\ffmpeg.exe',
    ):
        if os.path.isfile(cand):
            return cand
    # 3) imageio-ffmpeg
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    return None


# ---------------- 图像处理 ----------------
def load_pil():
    try:
        from PIL import Image
    except ImportError:
        die('缺少 Pillow。请执行：python -m pip install pillow')
    return Image


def fit_letterbox(im, tw, th):
    """等比缩放后居中贴到黑底画布，避免变形"""
    Image = load_pil()
    im = im.convert('RGB')
    sw, sh = im.size
    scale = min(tw / sw, th / sh)
    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    im2 = im.resize((nw, nh), getattr(Image, 'LANCZOS', Image.BICUBIC))
    canvas = Image.new('RGB', (tw, th), (0, 0, 0))
    canvas.paste(im2, ((tw - nw) // 2, (th - nh) // 2))
    return canvas


def save_frame(im, out_dir, idx, use_png, quality):
    if use_png:
        name = 'frame_%03d.png' % idx
        im.save(os.path.join(out_dir, name), 'PNG', optimize=True)
    else:
        name = 'frame_%03d.jpg' % idx
        im.save(os.path.join(out_dir, name), 'JPEG', quality=quality, optimize=True)
    return name


# ---------------- 三种输入源 ----------------
def extract_from_video(path, out_dir, fps, w, h, max_frames, use_png, quality):
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        die('找不到 ffmpeg。装一个：python -m pip install imageio-ffmpeg')
    log('使用 ffmpeg: ' + ffmpeg)

    tmp = tempfile.mkdtemp(prefix='f2v_')
    try:
        pattern = os.path.join(tmp, 'raw_%04d.png')
        # vf: 先按目标区域等比缩放并补黑边，再定帧率
        vf = ('scale=%d:%d:force_original_aspect_ratio=decrease,'
              'pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black,fps=%d'
              % (w, h, w, h, fps))
        cmd = [ffmpeg, '-y', '-loglevel', 'error', '-i', path,
               '-vf', vf, '-frames:v', str(max_frames), pattern]
        log('抽帧中 ...')
        subprocess.run(cmd, check=True)

        raws = sorted(f for f in os.listdir(tmp) if f.startswith('raw_'))
        if not raws:
            die('没有抽到任何帧，检查源文件是否可解码')

        log('抽到 %d 帧，正在压缩输出 ...' % len(raws))
        names = []
        Image = load_pil()
        for i, r in enumerate(raws):
            im = Image.open(os.path.join(tmp, r))
            names.append(save_frame(im, out_dir, i, use_png, quality))
        return names
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def convert_image_dir(src_dir, out_dir, w, h, max_frames, use_png, quality):
    Image = load_pil()
    files = sorted(
        f for f in os.listdir(src_dir)
        if os.path.splitext(f)[1].lower() in IMG_EXTS
    )
    if not files:
        die('目录里没有图片：' + src_dir)
    if len(files) > max_frames:
        log('图片 %d 张，超过上限 %d，只取前 %d 张' % (len(files), max_frames, max_frames))
        files = files[:max_frames]

    names = []
    for i, f in enumerate(files):
        im = Image.open(os.path.join(src_dir, f))
        im = fit_letterbox(im, w, h)
        names.append(save_frame(im, out_dir, i, use_png, quality))
    return names


def gen_demo(out_dir, w, h, use_png, quality):
    """生成一段不需要素材的演示动画：呼吸圆环 + 进度条 + 帧号"""
    Image = load_pil()
    from PIL import ImageDraw
    import math

    n = 48
    names = []
    for i in range(n):
        t = i / n
        im = Image.new('RGB', (w, h), (0, 0, 0))
        d = ImageDraw.Draw(im)
        cx, cy = w // 2, h // 2 - 20
        # 呼吸半径 30 ~ 78
        r = 30 + 48 * (0.5 - 0.5 * math.cos(2 * math.pi * t))
        for k in range(9):
            rr = int(r * (1 + k * 0.18))
            shade = max(0, 70 - k * 8)
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                      outline=(30 + shade, 90 + shade // 2, 160))
        d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=(220, 240, 255))
        # 帧号
        d.text((14, 14), 'FIT 2 / DEMO', fill=(90, 90, 96))
        d.text((14, h - 28), 'frame %02d / %02d' % (i + 1, n), fill=(70, 70, 76))
        # 进度条
        bw = w - 28
        d.rectangle([14, h - 12, 14 + bw, h - 8], fill=(30, 30, 34))
        d.rectangle([14, h - 12, 14 + int(bw * t), h - 8], fill=(60, 130, 220))
        names.append(save_frame(im, out_dir, i, use_png, quality))
    return names


# ---------------- 写 manifest ----------------
def write_manifest(project_root, names, title, fps):
    manifest = os.path.join(
        project_root, 'entry', 'src', 'main', 'js', 'default',
        'common', 'frames', 'manifest.js'
    )
    if not os.path.isdir(os.path.dirname(manifest)):
        log('[跳过] 找不到 manifest 目录：' + os.path.dirname(manifest))
        return

    lines = []
    for n in names:
        stem = os.path.splitext(n)[0]
        lines.append("  $r('app.media.%s')" % stem)
    body = ',\n'.join(lines)

    text = (MANIFEST_TPL_HEAD
            .replace('__TITLE__', "'%s'" % title.replace("'", ""))
            .replace('__FPS__', str(fps))
            .replace('__FRAMES__', body))
    with open(manifest, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    log('已更新 manifest.js（%d 帧）' % len(names))


def human(nbytes):
    for unit in ('B', 'KB', 'MB'):
        if nbytes < 1024:
            return '%.1f %s' % (nbytes, unit)
        nbytes /= 1024
    return '%.1f GB' % nbytes


def main():
    ap = argparse.ArgumentParser(description='视频/图片 -> Lite Wearable 帧序列')
    ap.add_argument('src', nargs='?', help='视频文件或图片目录')
    ap.add_argument('-o', '--out', required=True, help='输出目录（media 资源目录）')
    ap.add_argument('--fps', type=int, default=8, help='抽帧帧率，默认 8')
    ap.add_argument('--width', type=int, default=336)
    ap.add_argument('--height', type=int, default=336)
    ap.add_argument('--max-frames', type=int, default=120)
    ap.add_argument('--quality', type=int, default=80, help='JPG 质量，默认 80')
    ap.add_argument('--png', action='store_true', help='输出 PNG')
    ap.add_argument('--title', default='DEMO 演示')
    ap.add_argument('--demo', action='store_true', help='生成演示帧，不需要素材')
    ap.add_argument('--no-manifest', action='store_true')
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    project_root = os.path.abspath(os.path.join(out_dir, '..', '..', '..', '..', '..', '..'))

    # 清理旧帧，避免残留导致顺序错乱
    removed = 0
    for f in os.listdir(out_dir):
        if re.match(r'^frame_\d+\.(png|jpg|jpeg)$', f, re.I):
            os.remove(os.path.join(out_dir, f))
            removed += 1
    if removed:
        log('已清理旧帧 %d 张' % removed)

    if args.demo:
        names = gen_demo(out_dir, args.width, args.height, args.png, args.quality)
        title = args.title if args.title != 'DEMO 演示' else '呼吸演示'
    elif args.src and os.path.isdir(args.src):
        names = convert_image_dir(args.src, out_dir, args.width, args.height,
                                  args.max_frames, args.png, args.quality)
        title = args.title
    elif args.src and os.path.isfile(args.src):
        ext = os.path.splitext(args.src)[1].lower()
        if ext in VIDEO_EXTS:
            names = extract_from_video(args.src, out_dir, args.fps, args.width,
                                       args.height, args.max_frames,
                                       args.png, args.quality)
        elif ext in IMG_EXTS:
            names = convert_image_dir(os.path.dirname(os.path.abspath(args.src)),
                                      out_dir, args.width, args.height,
                                      args.max_frames, args.png, args.quality)
        else:
            die('不支持的输入类型：' + ext)
        title = args.title
    else:
        die('需要指定输入源，或用 --demo 生成演示帧')

    total = sum(os.path.getsize(os.path.join(out_dir, n)) for n in names)
    log('')
    log('完成：%d 帧，总体积 %s，单帧均值 %s'
        % (len(names), human(total), human(total // max(1, len(names)))))
    if total > 3 * 1024 * 1024:
        log('[警告] 超过 3MB，FIT 2 上安装与运行都会变慢，建议降帧数/降尺寸/降质量')
    log('输出目录：' + out_dir)

    if not args.no_manifest:
        write_manifest(project_root, names, title, args.fps)


if __name__ == '__main__':
    main()
