# -*- coding: utf-8 -*-
"""把 manifest.js 的 FRAMES 列表与 fps 同步到实际帧数。

48 帧 @8fps 抽成 24 帧后，为了让总播放时长不变（观感与原片一致），
fps 要除以抽帧倍数：8 / 2 = 4。这样每帧显示时间翻倍，总时长相同。
"""
import io
import re

P = r'entry/src/main/js/default/common/frames/manifest.js'
NEW_N = 24
NEW_FPS = 4

s = io.open(P, encoding='utf-8').read()
old_n = len(re.findall(r'app\.media\.frame_', s))
m = re.search(r'fps:\s*(\d+)', s)
old_fps = m.group(1) if m else '(未找到)'

# 1) 生成新的 FRAMES 数组内容
items = ',\n'.join("  $r('app.media.frame_%03d')" % i for i in range(NEW_N))
new_arr = 'export const FRAMES = [\n%s\n];' % items

s2 = re.sub(r'export const FRAMES = \[.*?\];', new_arr, s, flags=re.S)
if s2 == s:
    raise SystemExit('FRAMES 数组替换失败，检查文件结构')

# 2) 改 fps
s2, nfps = re.subn(r'fps:\s*\d+', 'fps: %d' % NEW_FPS, s2)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s2)

print('改前: %d 帧, fps=%s' % (old_n, old_fps))
print('改后: %d 帧, fps=%d  (替换 fps 字段 %d 处)' % (NEW_N, NEW_FPS, nfps))
