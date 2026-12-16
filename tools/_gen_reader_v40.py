# -*- coding: utf-8 -*-
"""
v40：正文改用 flex 平铺（诊断包 F4 真机验证全齐），彻底弃用 left 定位。
诊断结论：
  F4（12 个单字 flex 平铺）→ 12 字全齐
  P6/P7（left 绝对定位）    → 行尾字被容器裁掉
  P8（text 内嵌单字）       → 正常
"""
import io
import os

BASE = os.path.join(os.path.dirname(__file__), '..', 'entry', 'src', 'main',
                    'js', 'default', 'pages', 'reader')
HML = os.path.normpath(os.path.join(BASE, 'reader.hml'))
CSS = os.path.normpath(os.path.join(BASE, 'reader.css'))


def gen_lines():
    """8 行 × 12 列；每行一个 div.row，行内 12 个平铺 text，无 left 定位。"""
    out = []
    for r in range(8):
        out.append('        <div class="rowline">')
        cells = []
        for c in range(12):
            i = r * 12 + c
            cells.append('<text class="t">{{chars[%d]}}</text>' % i)
        out.append('          ' + ''.join(cells))
        out.append('        </div>')
    return '\n'.join(out)


HML_TEXT = '''<!-- 阅读器 v40 —— 正文改用 flex 平铺（诊断包 F4 真机验证全齐）
     ★★★ 决定性诊断结论（v39 诊断包）★★★
       F4 十二单字 flex 平铺（不用 left）→ 全齐
       P6/P7 left 绝对定位（含参考包 t1~t12 步长30宽33）→ 行尾字被裁
       故弃用参考包的 left 定位方案，改用 flex 平铺：
       每行 div.rowline{flex-direction:row}，12 个 text 用百分比宽度均分。
     JS 侧 chars 仍是 96 槽位（8×12），数据层零改动。
     书单保持 v34 已验证结构。-->
<div class="root">

  <!-- ======== 书单（v34 已验证） ======== -->
  <div class="listview" if="{{mode === 'list'}}">
    <div class="pan_top">
      <input class="text_head" type="button" value="返回" onclick="goHome" />
    </div>
    <list class="pan_list">
      <list-item class="item" for="{{item in books}}" onclick="openBook({{$idx}})">
        <text class="itm">{{item.show}}</text>
      </list-item>
    </list>
    <div class="pan_bottom">
      <input class="text_head" type="button" value="导入文本" onclick="goImport" />
    </div>
  </div>

  <!-- ======== 正文（v40：8行×12列 flex 平铺） ======== -->
  <div class="readview" if="{{mode === 'read'}}">
    <div class="rbar">
      <input class="rbar-btn" type="button" value="返回" onclick="backToList" />
      <input class="rbar-btn" type="button" value="{{page + 1}}/{{total}}" onclick="nextPage" />
    </div>

    <div class="body">
      <div class="pan_core">
__LINES__
      </div>
      <!-- 左右滑/点热区翻页 -->
      <stack class="mask">
        <div class="zone-prev" onclick="prevPage"></div>
        <div class="zone-next" onclick="nextPage"></div>
      </stack>
    </div>

    <div class="rfoot">
      <input class="up" type="button" value="上一页" onclick="prevPage" />
      <input class="down" type="button" value="下一页" onclick="nextPage" />
    </div>
  </div>

</div>
'''.replace('__LINES__', gen_lines())

with io.open(HML, 'w', encoding='utf-8', newline='\n') as f:
    f.write(HML_TEXT)

# CSS：把 .pan_line / .t / .t1~.t12 段替换为 flex 平铺段
css = io.open(CSS, encoding='utf-8').read()
start = css.index('/* ===== 正文：严格照抄参考包')
end = css.index('/* 翻页热区：盖在正文上 */')
new_block = '''/* ===== 正文 v40：flex 平铺（诊断包 F4 真机全齐）=====
   弃用参考包的 stack + left 定位：left 到 300/330 时字超出 90% 容器被裁，
   真机表现就是「每行后几个字」丢失。改为 div.rowline 行内 flex 均分。
   width 用 8%（12×8%%=96%%）留出余量，字号 26 与诊断页 F4 成功值一致。 */
.body {
  width: 100%;
  height: 76%;
}

.pan_core {
  height: 100%;
  width: 100%;
  flex-direction: column;
  justify-content: center;
  align-items: center;
}

.rowline {
  width: 100%%;
  height: 12%%;
  flex-direction: row;
  justify-content: center;
  align-items: center;
}

.t {
  width: 8%%;
  height: 100%%;
  text-align: center;
  font-size: 26;
  color: #eeeeee;
}

'''
css = css[:start] + new_block + css[end:]
# 修正误写的 %% 转义（本段不是 % 格式化字符串）
css = css.replace('8%%', '8%').replace('12%%', '12%').replace('96%%', '96%').replace('100%%', '100%')
with io.open(CSS, 'w', encoding='utf-8', newline='\n') as f:
    f.write(css)

print('reader.hml: 8 行 × 12 列 flex 平铺，text 节点数 =',
      HML_TEXT.count('<text class="t">'))
print('reader.css: 已移除 left 定位，rowline/t 段已写入')
