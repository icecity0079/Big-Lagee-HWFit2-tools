# -*- coding: utf-8 -*-
"""
按 v30 用户实测规律，把三页 CSS 里"灰色小字"改成可见。

v30 实测（首页）：
  出字   A/C/E/G + 圆内字 → color:#ffffff  font-size:20~24  height:30~46
  不出字 B/D/F/H/I        → color:灰        font-size:14~16  height:19~26

三个属性完全相关，一次上表分不出根因，故三项全部对齐到已验证出字的一组：
  白 / font-size>=20 / height>=30

逐行状态机处理，跳过 /* ... */ 注释块（注释里的花括号会干扰正则）。
只对"包含 font-size 声明"的规则块动手；进度条/热区等无文字块原样保留。
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ('reader', 'player', 'import')

MIN_FS = 20
MIN_H = 30
WHITE = '#ffffff'


def process(path):
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    out = []
    in_comment = False
    block = []          # 当前规则块的行（不含 { } 那两行本身也放进来）
    in_block = False

    def flush(buf):
        body = ''.join(buf)
        if 'font-size' not in body:
            return buf
        # font-size: 纯数字 → 抬到 20
        body = re.sub(r'font-size:\s*(\d+)',
                      lambda m: 'font-size: %d' % max(int(m.group(1)), MIN_FS), body)
        # height: 纯数字 → 抬到 30；百分比保留
        body = re.sub(r'(?m)^(\s*)height:\s*(\d+);',
                      lambda m: '%sheight: %d;' % (
                          m.group(1), max(int(m.group(2)), MIN_H)), body)
        # color: 一律白
        body = re.sub(r'color:\s*#[0-9a-fA-F]{6}', 'color: ' + WHITE, body)
        return [body]

    for line in lines:
        stripped = line.strip()

        # 注释块整体跳过
        if in_comment:
            out.append(line)
            if '*/' in line:
                in_comment = False
            continue
        if stripped.startswith('/*'):
            out.append(line)
            if '*/' not in line:
                in_comment = True
            continue
        if stripped.startswith('*'):
            out.append(line)
            continue

        if '{' in line:
            in_block = True
            block = [line]
            continue
        if in_block:
            block.append(line)
            if '}' in line:
                out.extend(flush(block))
                block = []
                in_block = False
            continue
        out.append(line)

    txt = ''.join(out)
    tag = '/* v32：按首页实测规律，文字统一 白 / font-size>=20 / height>=30 */\n'
    if tag not in txt:
        # 插到第一处 */ 之后（保留原有页头注释）
        idx = txt.find('*/')
        if idx >= 0:
            idx = txt.find('\n', idx) + 1
            txt = txt[:idx] + tag + txt[idx:]
        else:
            txt = tag + txt

    with open(path, 'w', encoding='utf-8') as f:
        f.write(txt)

    # 统计还有多少 <20 的字号或灰色
    rest_fs = re.findall(r'font-size:\s*(\d+)', ''.join(
        l for l in txt.splitlines(True) if not l.strip().startswith('*')))
    bad = [x for x in rest_fs if int(x) < MIN_FS]
    rest_gray = re.findall(r'color:\s*#(?!ffffff)([0-9a-fA-F]{6})', txt)
    print('%-11s 字号<20 剩 %s ; 非白色 %d 处' % (
        os.path.basename(path), bad or '无', len(rest_gray)))


for p in PAGES:
    process(os.path.join(ROOT, 'entry', 'src', 'main', 'js', 'default',
                         'pages', p, p + '.css'))
