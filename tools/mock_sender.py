# -*- coding: utf-8 -*-
"""mock_sender.py —— 模拟手机端，把文本按协议分片"发送"并落盘

用途：在没有 Wear Engine、没有真机的情况下，验证
      1) 协议字段切分是否正确
      2) 落盘路径是否符合预期
      3) 分片再拼回是否与原文逐字节一致
      4) 阅读器能否按 storage 记录正确还原一本书

用法：
    # 用内置示例文本跑一遍自检
    python tools/mock_sender.py --selftest

    # 把一个 txt 文件分片写入模拟沙箱
    python tools/mock_sender.py --input 我的文本.txt --title "我的文本"

    # 指定输出目录（默认 ./_mock/app）
    python tools/mock_sender.py --input a.txt --out ./_mock/app

生成的目录结构可直接被 tools/preview.py 读取渲染。
"""
import argparse
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from protocol import Sender, write_plan_to_disk, rebuild, CHUNK_CHARS, seg_relpath


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(ROOT, '_mock', 'app')

SAMPLE = """腕上阅读·导入样例

屏幕只有 1.74 英寸，却足够放下一次呼吸的时间。

一页文字能写多少？按十八号字排，一行十六个字，一屏十四行，两百二十四个字。
不多。但两百二十四个字，恰好是一段话说清楚的量。

限制反而让阅读变干净。没有侧栏，没有推荐，没有下一个标签页。
你只有一页，翻过去，或者翻回来。

很多人以为小屏的价值在"随时可看"。其实不是。
它的价值在"只能看一点点"——这一点点，把注意力还给了你。

这一段故意写长一些，用来触发多段分片，验证跨段的拼接是否正确。
""" + ("这是一段用于填充的测试文字，重复出现以制造足够长的内容。" * 40)


def load_text(path):
    with io.open(path, encoding='utf-8') as f:
        return f.read()


def emit_index(out_dir, records):
    """写一份 index.json，供预览器/阅读器模拟端读取"""
    p = os.path.join(out_dir, '_index.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    return p


def run_one(title, text, out_dir, verbose=True):
    sender = Sender(title, text)
    written = write_plan_to_disk(out_dir, sender)
    back = rebuild(out_dir, sender.dir_name, sender.seg_count)

    ok = (back == text)
    if verbose:
        print('  标题      : %s' % title)
        print('  正文长度  : %d 字' % len(text))
        print('  分片数    : %d 片 × 上限 %d 字' % (sender.seg_count, CHUNK_CHARS))
        print('  书名目录  : %s' % sender.dir_name)
        print('  校验串    : %s' % sender.check)
        print('  落盘文件  : %d 个' % len(written))
        print('  首片路径  : %s' % seg_relpath(sender.dir_name, 1))
        if sender.seg_count > 1:
            print('  跨目录验证: 第 %d 片 -> %s'
                  % (sender.seg_count, seg_relpath(sender.dir_name, sender.seg_count)))
        print('  往返一致  : %s' % ('✅ 是' if ok else '❌ 否'))
        if not ok:
            print('    原文 %d 字 / 回读 %d 字' % (len(text), len(back)))
            for k in range(min(len(text), len(back))):
                if text[k] != back[k]:
                    print('    首个差异位置 %d: %r vs %r'
                          % (k, text[k:k + 20], back[k:k + 20]))
                    break
    return {
        'title': title,
        'dir': sender.dir_name,
        'segs': sender.seg_count,
        'check': sender.check,
        'chars': len(text),
        'ok': ok,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', help='要发送的 txt 文件')
    ap.add_argument('--title', default=None, help='书名，默认取文件名')
    ap.add_argument('--out', default=DEFAULT_OUT, help='模拟沙箱目录')
    ap.add_argument('--selftest', action='store_true', help='跑内置用例自检')
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)

    if args.selftest:
        print('=== 自检：单篇样例 ===')
        r1 = run_one('腕上阅读·导入样例', SAMPLE, args.out)

        print('\n=== 自检：空文本 ===')
        r2 = run_one('空文档', '', args.out)

        print('\n=== 自检：超长文本（跨 100 片目录） ===')
        big = '长文本测试。' * 22000          # 132000 字，远超 100×800
        r3 = run_one('超长文本', big, args.out, verbose=True)

        print('\n=== 自检：纯 ASCII（验证半角不截断） ===')
        en = ('The quick brown fox jumps over the lazy dog. ' * 200)
        r4 = run_one('English Sample', en, args.out)

        recs = [r1, r2, r3, r4]
        p = emit_index(args.out, recs)
        print('\n索引已写入: %s' % p)

        allok = all(r['ok'] for r in recs)
        print('\n总计 %d 篇，往返一致性: %s' % (len(recs), '✅ 全部通过' if allok else '❌ 有失败'))
        return 0 if allok else 1

    if not args.input:
        ap.print_help()
        return 2

    text = load_text(args.input)
    title = args.title or os.path.splitext(os.path.basename(args.input))[0]
    print('=== 发送: %s ===' % args.input)
    rec = run_one(title, text, args.out)

    # 追加到已有 index
    idx = os.path.join(args.out, '_index.json')
    recs = []
    if os.path.exists(idx):
        try:
            with io.open(idx, encoding='utf-8') as f:
                recs = json.load(f)
        except Exception:
            recs = []
    recs = [r for r in recs if r.get('title') != title] + [rec]
    emit_index(args.out, recs)
    print('\n沙箱目录: %s' % args.out)
    return 0 if rec['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
