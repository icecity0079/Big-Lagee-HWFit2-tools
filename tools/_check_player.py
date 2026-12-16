import re
p = open('tools/_litebuild/build/pages/player/player.js', encoding='utf-8', errors='replace').read()
# 找到所有 _c( 调用（排除注释行）
for line in p.split('\n'):
    if line.strip().startswith('*') or '//' in line[:5]:
        continue
    if '_c(' in line:
        print('LINE:', line[:400])
