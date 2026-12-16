#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 v37 阅读页正文：严格照抄参考包 readzh.js（真机验证正常）。
   参考包权威事实：
     · 8 个 stack.pan_line（height:37, width:79.5%），每行 12 个静态 text
     · 96 个槽位（8×12），每个 text 只放 1 个字符
     · t{height:100%,width:33,text-align:center} + t1~t12{left:0..330 step30}
     · 零 for 循环，全部静态写死；不足补空字符串 ""
"""
import io, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = os.path.join(ROOT, 'entry', 'src', 'main', 'js', 'default', 'pages')

ROWS, COLS = 8, 12
TOTAL = ROWS * COLS   # 96

def build():
    L = []
    a = L.append
    a('<!-- 阅读器 v37 —— 正文严格照抄参考包 readzh.js（真机验证正常）')
    a('     权威事实：8 个 stack.pan_line(height:37)，每行 12 个静态 text，共 96 槽位。')
    a('     t{width:33} + t1~t12{left:0..330}定位，零 for 循环，每个 text 只放一个字。')
    a('     不足补空字符串 ""（参考包 loadTxt 的做法）。')
    a('     书单保持 v34 已验证结构（list-item 带背景 + 单层 text）。-->')
    a('<div class="root">')
    a('')
    a('  <!-- ======== 书单（v34 已验证） ======== -->')
    a('  <div class="listview" if="{{mode === \'list\'}}">')
    a('    <div class="pan_top">')
    a('      <input class="text_head" type="button" value="返回" onclick="goImport" />')
    a('    </div>')
    a('    <list class="pan_list">')
    a('      <list-item class="item" for="{{item in books}}" onclick="openBook({{$idx}})">')
    a('        <text class="itm">{{item.show}}</text>')
    a('      </list-item>')
    a('    </list>')
    a('    <div class="pan_bottom">')
    a('      <input class="text_head" type="button" value="导入文本" onclick="goImport" />')
    a('    </div>')
    a('  </div>')
    a('')
    a('  <!-- ======== 正文（v37：96 静态单字 text，零循环，照抄参考包） ======== -->')
    a('  <div class="readview" if="{{mode === \'read\'}}">')
    a('    <div class="rbar">')
    a('      <input class="rbar-btn" type="button" value="返回" onclick="backToList" />')
    a('      <input class="rbar-btn" type="button" value="{{page + 1}}/{{total}}" onclick="nextPage" />')
    a('    </div>')
    a('')
    a('    <div class="body">')
    a('      <div class="pan_core">')
    idx = 0
    for r in range(ROWS):
        a('        <stack class="pan_line">')
        cells = []
        for c in range(COLS):
            cells.append('<text class="t t%d">{{chars[%d]}}</text>' % (c + 1, idx))
            idx += 1
        a('          ' + ''.join(cells))
        a('        </stack>')
    a('      </div>')
    a('      <!-- 左右滑/点热区翻页：盖在正文上参考包用 swipe -->')
    a('      <stack class="mask">')
    a('        <div class="zone-prev" onclick="prevPage"></div>')
    a('        <div class="zone-next" onclick="nextPage"></div>')
    a('      </stack>')
    a('    </div>')
    a('')
    a('    <div class="rfoot">')
    a('      <div class="up" onclick="prevPage">上一页</div>')
    a('      <div class="down" onclick="nextPage">下一页</div>')
    a('    </div>')
    a('  </div>')
    a('')
    a('</div>')
    return '\n'.join(L) + '\n'

out = os.path.join(PAGES, 'reader', 'reader.hml')
with io.open(out, 'w', encoding='utf-8') as f:
    f.write(build())
print('written', out, '| static text nodes =', TOTAL)
