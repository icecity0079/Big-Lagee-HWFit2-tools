# -*- coding: utf-8 -*-
"""crosscheck.py —— 校验 JS packer 与 Python protocol 产出的消息流逐条相同

两端各有一份协议实现：
    手表/手机侧 JS : entry/.../common/packer.js
    模拟/工具侧 PY : tools/protocol.py

两份实现一旦漂移，真机上就会出现「模拟能过、真机对不上」的鬼问题。
所以让 JS 先导出消息流到 _mock/_crosscheck.json，这里逐条比对。

用法：
    node tools/_selftest.mjs          # 先导出
    python tools/crosscheck.py        # 再比对
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from protocol import Sender, CHUNK_CHARS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, '_mock', '_crosscheck.json')


def main():
    if not os.path.exists(SRC):
        print('缺少 %s，请先运行：node tools/_selftest.mjs' % SRC)
        return 2

    with io.open(SRC, encoding='utf-8') as f:
        js = json.load(f)

    py = Sender(js['title'], js['text'])

    errs = []
    if py.dir_name != js['dir']:
        errs.append('书名目录不同：py=%s js=%s' % (py.dir_name, js['dir']))
    if py.seg_count != js['segCount']:
        errs.append('分片数不同：py=%d js=%d' % (py.seg_count, js['segCount']))

    jm = js['messages']
    pm = py.messages()
    if len(jm) != len(pm):
        errs.append('消息条数不同：py=%d js=%d' % (len(pm), len(jm)))

    for i, (a, b) in enumerate(zip(pm, jm)):
        if a != b:
            errs.append('第 %d 条不同：\n    py=%r\n    js=%r'
                        % (i, a[:80], b[:80]))
            if len(errs) > 5:
                errs.append('（差异过多，已截断）')
                break

    print('=' * 56)
    print('书名      : %s' % js['title'])
    print('正文长度  : %d 字' % len(js['text']))
    print('分片数    : %d 片 × %d 字上限' % (py.seg_count, CHUNK_CHARS))
    print('消息条数  : %d 条' % len(pm))
    print('目录名    : %s' % py.dir_name)

    if errs:
        print('\n发现 %d 处不一致：' % len(errs))
        for e in errs:
            print('  [X] ' + e)
        return 1

    print('\n两端消息流逐条一致 ✅')
    return 0


if __name__ == '__main__':
    sys.exit(main())
