# -*- coding: utf-8 -*-
"""剔除 HAP 内冗余帧图 —— 修「安装卡死 3 分钟以上」。

★ 症状（2026-12-15 实测）
    设备提示「开始安装」，转圈 3 分钟以上不结束、不报错。
    包 3.95 MB 但解压后内层 17.2 MB，其中 media 帧图占 15.9 MB（92.7%）。

★ 根因：三层叠加的膨胀
    源目录 / manifest               24 帧   JPG   约 440 KB
    tools/_litebuild/build/media   48 帧   RGBA  16.2 MB   ← 旧产物残留，编号 0..47
    HAP 内实际条目                 72 个   15.9 MB  ← 24 帧 × 3 份(.bin/.jpg/.jpg.bin)

    ① 帧数翻倍：build/media 是上一次 48 帧构建留下的**陈旧产物**，一直没清，
       而源码与 manifest 早已缩到 24 帧。打包链照单全收。
    ② 位图膨胀：Lite 打包把每张 288×288 JPG（约 18 KB）解码成
       **未压缩 RGBA**（8 + 288*288*4 = 331,784 B），单帧膨胀 18 倍。
    ③ 三位一体：同一帧同时存在 frame_NNN.bin、frame_NNN.jpg、frame_NNN.jpg.bin，
       三者内容同源（.bin 与 .jpg.bin MD5 相同），等于每个像素存了三遍。

    项目自己的 manifest.js 早就写了预算：
        单帧 ≤ 30KB、帧数 ≤ 150、**HAP 总体积 ≤ 3MB**，
        「超过这个量，安装会慢、播放会卡。」—— 我们超了 5 倍。

★ 修复策略
    以 manifest.FRAMES 的引用为唯一真源，只保留被引用的帧；
    每帧只保留一种形态（优先 .bin 位图，设备直接可用，无需运行时解码）；
    同时丢掉 .jpg 原图与 .jpg.bin 副本。

用法：
    python -X utf8 tools/slim_media.py              # 报告 + 产出瘦身 hap
    python -X utf8 tools/slim_media.py --report     # 只报告不产物
"""
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from pack_hap import _bin_entries, _strip_bin_signature     # noqa: E402
from rebuild_bin import build, parse                       # noqa: E402

MANIFEST = os.path.join(
    ROOT, 'entry', 'src', 'main', 'js', 'default', 'common', 'frames', 'manifest.js')
SRC_MEDIA = os.path.join(ROOT, 'entry', 'src', 'main', 'resources', 'base', 'media')
HAP = os.path.join(ROOT, 'fit2media-install.hap')
OUT = os.path.join(ROOT, 'fit2media-install-slim.hap')

# 每帧保留的形态优先级：位图 > 原图 > jpg.bin 副本
KEEP_PRIORITY = ('.bin',)


def manifest_frames():
    """从 manifest.js 抽出实际引用的帧名（app.media.frame_xxx）。"""
    txt = open(MANIFEST, encoding='utf-8').read()
    refs = re.findall(r'app\.media\.(frame_\d+)', txt)
    seen, order = set(), []
    for r in refs:
        if r not in seen:
            seen.add(r)
            order.append(r)
    return order


def classify(name):
    """把条目名归到 (基名, 形态)；非帧图返回 (None, None)。

    形态：
      .bin      frame_000.bin
      .jpg      frame_000.jpg
      .jpg.bin  frame_000.jpg.bin
    """
    m = re.match(r'^(frame_\d+)(\.jpg\.bin|\.bin|\.jpg)$', name)
    if not m:
        return None, None
    base, suffix = m.group(1), m.group(2)
    return base, {'.bin': '.bin', '.jpg': '.jpg', '.jpg.bin': '.jpg.bin'}[suffix]


def main():
    report_only = '--report' in sys.argv

    want = manifest_frames()
    print('manifest 引用帧 %d 个：%s ... %s'
          % (len(want), want[0], want[-1]))
    want_set = set(want)

    z = zipfile.ZipFile(HAP)
    ii = z.infolist()[0]
    body = z.read(ii.filename)
    signed_tail = body[len(_strip_bin_signature(body)):]   # 末尾签名块，原样保留
    plain = _strip_bin_signature(body)
    head, ents = parse(plain)
    print('原内层：%d 条目, %d B' % (len(ents), len(plain)))

    # ---- 分类 ----
    keep, drop_old, drop_dup = [], [], []
    seen_base = {}
    for e in ents:
        base, form = classify(e['name'])
        if base is None:
            keep.append(e)                     # 非帧图，保留
            continue
        if base not in want_set:
            drop_old.append(e)                 # 陈旧帧（编号超出现有 manifest）
            continue
        # 同一帧只留一份，按优先级
        if base in seen_base:
            prev = seen_base[base]
            if form == '.bin' and prev['name'].endswith('.bin') is False:
                # 当前是位图，替换掉之前留的原图/副本
                keep.remove(prev)
                keep.append(e)
                seen_base[base] = e
            else:
                drop_dup.append(e)
            continue
        keep.append(e)
        seen_base[base] = e

    # 二次清理：确保每帧只留一个条目
    final, checked = [], {}
    for e in keep:
        base, _ = classify(e['name'])
        if base is None:
            final.append(e)
        elif base not in checked:
            checked[base] = e
            final.append(e)

    drop_bytes = (sum(len(e['data']) for e in drop_old)
                  + sum(len(e['data']) for e in drop_dup))
    print('\n--- 裁剪明细 ---')
    print('  陈旧帧条目（编号 ≥ %d 或不在 manifest）: %d 个, %d B = %.2f MB'
          % (len(want), len(drop_old),
             sum(len(e['data']) for e in drop_old),
             sum(len(e['data']) for e in drop_old) / 2 ** 20))
    print('  同帧重复副本                          : %d 个, %d B = %.2f MB'
          % (len(drop_dup), sum(len(e['data']) for e in drop_dup),
             sum(len(e['data']) for e in drop_dup) / 2 ** 20))
    print('  合计剔除 %d 个条目, %d B = %.2f MB'
          % (len(drop_old) + len(drop_dup), drop_bytes, drop_bytes / 2 ** 20))
    print('  保留帧 %d 个（形态：%s）'
          % (len(checked), ','.join(sorted({classify(e['name'])[1]
                                            for e in checked.values()}))))

    if report_only:
        print('\n[--report] 未产出文件')
        return

    # ---- 重建归档（保持原条目顺序）----
    keepnames = {e['name'] for e in final}
    ordered = [e for e in ents if e['name'] in keepnames]
    rebuilt = build(head, ordered)
    h2, e2 = parse(rebuilt)
    assert h2 == head, '归档头变了'
    assert len(e2) == len(ordered), '条目数变了: %d != %d' % (len(e2), len(ordered))
    for a, b in zip(ordered, e2):
        assert a['name'] == b['name'], '顺序错位: %s' % a['name']

    print('\n重建：%d → %d 条目, %d → %d B (%.2f MB)'
          % (len(ents), len(e2), len(plain), len(rebuilt), len(rebuilt) / 2 ** 20))

    # ---- 原签名块原样拼回（内容变了签名会失效，这里只做体积验证）----
    print('\n★ 注意：内容已变，原签名块必然失效。')
    print('   体积验证完成后，用 tools/final_pack.py 重新签名（它会重跑全链路）。')

    # 只产出一个未签名的瘦身 bin，供体积核对
    slim_bin = os.path.join(ROOT, '_slim_plain.bin')
    open(slim_bin, 'wb').write(rebuilt)
    print('   已写出 %s  %d B = %.2f MB'
          % (slim_bin, len(rebuilt), len(rebuilt) / 2 ** 20))

    # 估算打 Deflate 后的 hap 体积
    if os.path.exists(OUT):
        os.remove(OUT)
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zo:
        zi = zipfile.ZipInfo(ii.filename, date_time=(2026, 12, 15, 9, 40, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o600 << 16
        zi.create_system = 0
        zo.writestr(zi, rebuilt)
    print('   体积估算 hap（未签名）: %d B = %.2f MB'
          % (os.path.getsize(OUT), os.path.getsize(OUT) / 2 ** 20))


if __name__ == '__main__':
    main()
