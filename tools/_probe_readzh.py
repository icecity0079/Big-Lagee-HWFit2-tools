#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提取参考包 readzh 正文 text 节点的确切结构与样式"""
import re

p = 'C:/Users/wangq/AppData/Local/Temp/ref/read/assets/js/default/pages/readzh/readzh.js'
d = open(p, encoding='utf-8', errors='replace').read()

# classSelectors 全段
i = d.find('classSelectors')
print('=== classSelectors 段（前 3000 字）===')
print(d[i:i+3000])

print()
print('=== 所有 _c("text") 节点（前 12 个）===')
for m in list(re.finditer(r'_c\("text",', d))[:12]:
    print(repr(d[m.start():m.start()+150]))
    print()

print('=== text 节点总数 ===', len(re.findall(r'_c\("text",', d)))

# 是否有 for 循环生成 text
print('=== _l 循环数 ===', len(re.findall(r'_l\(', d)))
