#!/usr/bin/env python3
import re

d = open('tools/_litebuild/build/pages/reader/reader.js', encoding='utf-8', errors='replace').read()
print('reader text 节点:', len(re.findall(r'_c\(\s*[\"\x27]text[\"\x27]', d)))
print('reader for 循环(_l) :', len(re.findall(r'_l\(', d)))
k = d.find('chars[0]')
print('chars[0] 绑定样例:', repr(d[k:k+30]))

p = open('tools/_litebuild/build/pages/player/player.js', encoding='utf-8', errors='replace').read()
m = re.search(r'src:"([^"]*)"', p)
print('player 静态 src:', m.group(1) if m else '(无)')
print('player 绑定 src:', 'src:function' in p or 'src: function' in p)
