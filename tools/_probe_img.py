#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查参考包 image src 写法 + 包内图片实际路径的对应关系"""
import os, re, glob, zipfile, struct

BASE = 'C:/Users/wangq/AppData/Local/Temp/ref/read'

print('=== 参考包各 js 里的 image src ===')
for f in glob.glob(BASE + '/assets/js/default/pages/*/*.js') + \
         glob.glob(BASE + '/assets/js/default/*.js'):
    d = open(f, encoding='utf-8', errors='replace').read()
    srcs = re.findall(r'src:"([^"]*)"', d)
    if srcs:
        print('%-16s -> %s' % (os.path.basename(f), sorted(set(srcs))))

print()
print('=== 参考包内所有图片文件的路径 ===')
for root, dirs, files in os.walk(BASE):
    for fn in files:
        if fn.lower().endswith(('.png', '.jpg', '.jpeg')):
            full = os.path.join(root, fn)
            rel = '/' + os.path.relpath(full, BASE).replace('\\', '/')
            print(rel)

print()
print('=== 腕上阅读器 config 里 image 相关 ===')
for f in glob.glob(BASE + '/assets/js/default/pages/*/*.js'):
    d = open(f, encoding='utf-8', errors='replace').read()
    if 'image' in d and srcs:
        pass
