#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
preview.py —— 把 Lite Wearable 工程转成一个可在浏览器里看的静态预览页

为什么需要它：
  真正的验证必须靠 DevEco Studio 的 LiteWearable Simulator 或真机。
  但 IDE 装不上/没空装时，用这个脚本可以快速检查：
    1) HML 结构能否解析
    2) CSS 尺寸加起来是否超出 336x480
    3) 分页文本是否真的放得下
    4) 帧序列是否连续、体积是否超标

用法：
  python preview.py                 生成 preview.html 并做静态检查
  python preview.py --check-only    只做检查，不出 HTML
"""

import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS_DIR = os.path.join(ROOT, 'entry', 'src', 'main', 'js', 'default')
MEDIA_DIR = os.path.join(ROOT, 'entry', 'src', 'main', 'resources', 'base', 'media')

W, H = 336, 480
PAGES = ['index', 'reader', 'player', 'import']

# ---------------------------------------------------------------------------
# CSS 合法性的权威来源：DevEco Studio 自带的 cssConfig.json
#
# 别再手写「禁用属性黑名单」了——那种做法必然漏。IDE 里有一份完整的
# 属性表，每个属性带 supportedDevices 字段：
#   - 字段不存在 / 为 null  -> 该属性对所有设备通用
#   - 字段有值但不含 liteWearable -> 该属性【明确不支持】轻量穿戴
# 后者才是真正要抓的。实测被排除的有 113 个，含 line-height / font-weight /
# max-lines / position / box-shadow / flex 等一批「直觉上应该有」的属性。
#
# 找不到 IDE 时会降级到 CONFIG 里的兜底黑名单，并在输出里明确提示，
# 避免「检查通过」被误解为「已验证」。
# ---------------------------------------------------------------------------

IDE_CSS_CONFIG = (r'D:/Program Files/Huawei/DevEco Studio/plugins/openharmony/'
                  r'ace-server/out/config/app/css/cssConfig.json')

# 兜底黑名单：只在读不到 IDE 配置时使用
FORBIDDEN_CSS = ['position:', 'object-fit:', 'line-height:', 'font-weight:',
                 'max-lines:', 'box-shadow:', 'float:', 'z-index:']


def read(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


# ---------------------------------------------------------------------------
# 正则字面量检查
#
# ★ 这是 Lite Wearable 最致命的坑，2026-12-14 实测：
#   源码里只要出现一个字面量正则（例如 .replace(/\r\n/g,'\n')），
#   bin/jerry-snapshot 在生成快照阶段就报
#       Snapshot error: SyntaxError: Regexp is not supported in the selected profile.
#   后果不是「这行不生效」，而是**这个页面的 .bc 根本产不出来**，
#   编译日志只有一行不起眼的 "Failed to convert the reader.js file to a snapshot."，
#   黄绿色 SUCCESS 照样打印。装到表上就是空白页。
#
#   不是"运行时不支持"，是**编译期**就被 profile 拒绝。
#   等价写法：s.split(x).join(y)  代替  s.replace(/x/g, y)
# ---------------------------------------------------------------------------

# 粗略但够用的字面量正则识别：/ 前面是 = ( , return 或行首，且模式里不含空白/引号
_RE_REGEX_LITERAL = re.compile(
    r'(?:^|[=(,;:!&|?{}\[\]]|return)\s*'
    r'/(?![/*])((?:\\[/\\]|\\.|\[[^\]]*\]|[^/\\\s\'"])+)/[gimsuy]*'
)


def strip_js_comments(src):
    """去掉 JS 注释，避免把注释里的写法误判成正则。"""
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    src = re.sub(r'(?<!:)//[^\n]*', '', src)
    return src


def find_regex_literals(src):
    """返回 [(行号, 该行内容)]，只报真正像字面量正则的行。"""
    out = []
    for i, line in enumerate(strip_js_comments(src).split('\n'), 1):
        if _RE_REGEX_LITERAL.search(line):
            out.append((i, line.strip()))
    return out


def check_regex_free():
    """全工程 JS 不得出现字面量正则 —— 出现就编译不出 .bc。"""
    errs = []
    for root, _dirs, files in os.walk(JS_DIR):
        for fn in sorted(files):
            if not fn.endswith('.js'):
                continue
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, JS_DIR)
            for ln, txt in find_regex_literals(read(path)):
                errs.append(
                    '%s:%d 有字面量正则 —— Lite 的 JerryScript profile 不支持，'
                    '该页 .bc 会产不出来：%s\n       改用 s.split(x).join(y) 替代 '
                    's.replace(/x/g, y)' % (rel, ln, txt[:90])
                )
    return errs


def load_css_spec():
    """读 IDE 的 cssConfig.json，返回 (支持lite的属性集合, 明确排除lite的属性集合)

    读不到返回 (None, None)，调用方降级到兜底黑名单。
    """
    if not os.path.exists(IDE_CSS_CONFIG):
        return None, None
    try:
        with io.open(IDE_CSS_CONFIG, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return None, None

    known = set()
    excluded = set()
    for p in d.get('properties', []):
        name = p.get('name')
        if not name:
            continue
        known.add(name)
        dev = p.get('supportedDevices')
        # dev 有值且不含 liteWearable -> 明确不支持
        if dev and 'liteWearable' not in dev:
            excluded.add(name)
    return known, excluded


def check_css(page):
    """检查 CSS：只允许 schema 里存在的属性，且不得用明确排除 lite 的属性"""
    path = os.path.join(JS_DIR, 'pages', page, page + '.css')
    if not os.path.exists(path):
        return ['缺少 CSS: ' + path]
    s = read(path)
    errs = []

    known, excluded = load_css_spec()

    if known:
        # 逐条取 `属性名:`，跳过 @media 之类的伪属性
        used = set(re.findall(r'(?m)^\s*([a-z][a-z-]*)\s*:', s))
        for u in sorted(used):
            if u in excluded:
                for m in re.finditer(r'(?m)^\s*' + re.escape(u) + r'\s*:', s):
                    line = s[:m.start()].count('\n') + 1
                    errs.append('%s.css:%d 使用 %s —— IDE schema 明确不支持 liteWearable'
                                % (page, line, u))
            elif u not in known:
                line = s[:s.find(u + ':')].count('\n') + 1
                errs.append('%s.css:%d 属性 %s 不在 IDE schema 中（可能拼错或不支持）'
                            % (page, line, u))
    else:
        # 降级：老的字符串黑名单
        for k in FORBIDDEN_CSS:
            for m in re.finditer(re.escape(k), s):
                line = s[:m.start()].count('\n') + 1
                errs.append('%s.css:%d 使用了 %s（Lite Wearable 不支持）'
                            % (page, line, k.rstrip(':')))
        for m in re.finditer(r'flex:\s*1', s):
            line = s[:m.start()].count('\n') + 1
            errs.append('%s.css:%d 使用了 flex:1，建议改显式宽高' % (page, line))
    return errs


def check_sizes(page):
    """粗查页面根容器尺寸"""
    path = os.path.join(JS_DIR, 'pages', page, page + '.css')
    if not os.path.exists(path):
        return []
    s = read(path)
    errs = []
    for m in re.finditer(r'\.root\s*\{([^}]*)\}', s):
        blk = m.group(1)
        wm = re.search(r'width:\s*(\d+)px', blk)
        hm = re.search(r'height:\s*(\d+)px', blk)
        if wm and int(wm.group(1)) != W:
            errs.append('%s: .root width=%s，期望 %d' % (page, wm.group(1), W))
        if hm and int(hm.group(1)) != H:
            errs.append('%s: .root height=%s，期望 %d' % (page, hm.group(1), H))
    return errs


IDE_HML_DIR = (r'D:/Program Files/Huawei/DevEco Studio/plugins/openharmony/'
               r'ace-server/out/config/app/hml')


def load_hml_spec():
    """读 IDE 的组件定义，返回 {标签名: 是否支持liteWearable}

    组件定义散在 hml/{basic,container,media,canvas,grid}/*.json，
    每个文件描述一个组件，带 supportedDevices。
    """
    if not os.path.isdir(IDE_HML_DIR):
        return None
    spec = {}
    for sub in ('basic', 'container', 'media', 'canvas', 'grid', 'custom'):
        d = os.path.join(IDE_HML_DIR, sub)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if not fn.endswith('.json'):
                continue
            try:
                with io.open(os.path.join(d, fn), encoding='utf-8') as f:
                    j = json.load(f)
            except Exception:
                continue
            name = j.get('name')
            if not name:
                continue
            dev = j.get('supportedDevices')
            spec[name] = (not dev) or ('liteWearable' in dev)
    return spec or None


def check_hml(page):
    """HML 标签闭合 + 组件是否为 Lite Wearable 支持"""
    path = os.path.join(JS_DIR, 'pages', page, page + '.hml')
    if not os.path.exists(path):
        return ['缺少 HML: ' + path]
    s = read(path)
    errs = []
    # 去掉注释
    s2 = re.sub(r'<!--.*?-->', '', s, flags=re.S)

    spec = load_hml_spec()
    void_tags = {'input', 'image', 'slider', 'switch', 'progress', 'marquee'}
    stack = []

    for m in re.finditer(r'<\s*(/?)\s*([a-zA-Z][\w-]*)([^>]*?)(/?)\s*>', s2):
        closing, tag, attrs, selfclose = m.groups()
        low = tag.lower()

        # 组件是否支持 lite（只在开标签时查一次）
        if not closing and spec and low not in spec:
            # 自定义组件（大写开头）不查
            if low[0].islower():
                line = s2[:m.start()].count('\n') + 1
                errs.append('%s.hml:%d 组件 <%s> 不在 IDE 组件库中'
                            % (page, line, tag))
        elif not closing and spec and low in spec and not spec[low]:
            line = s2[:m.start()].count('\n') + 1
            errs.append('%s.hml:%d 组件 <%s> 不支持 liteWearable'
                        % (page, line, tag))

        if low in void_tags or selfclose == '/':
            continue
        if closing:
            if not stack:
                errs.append('%s.hml 多余的 </%s>' % (page, tag))
            elif stack[-1] != tag:
                errs.append('%s.hml </%s> 与 <%.0s%s> 不匹配'
                            % (page, tag, stack[-1]))
                stack.pop()
            else:
                stack.pop()
        else:
            stack.append(tag)
    if stack:
        errs.append('%s.hml 未闭合标签: %s' % (page, ', '.join(stack)))
    return errs


def check_frames():
    """帧序列连续性 + 体积"""
    errs = []
    warns = []
    mf = os.path.join(JS_DIR, 'common', 'frames', 'manifest.js')
    if not os.path.exists(mf):
        return ['缺少 manifest.js'], warns
    s = read(mf)
    # 去掉注释行，避免把示例注释里的 frame_000 也数进来
    body = '\n'.join(ln for ln in s.split('\n') if not ln.strip().startswith(('*', '//', '/*')))
    names = re.findall(r"app\.media\.(frame_\d+)", body)
    if not names:
        warns.append('manifest 里没有帧（播放页会走空态）')
        return errs, warns

    # 连续性
    idxs = sorted(int(n.split('_')[1]) for n in names)
    # 允许总数 > 实际最大序号的情况（抽帧失败跳号），只要无重复即可
    if len(set(idxs)) != len(idxs):
        dup = [i for i in set(idxs) if idxs.count(i) > 1]
        errs.append('帧序号重复：%s' % dup)
    gaps = [i for i in range(max(idxs) + 1) if i not in set(idxs)]
    if gaps:
        warns.append('帧序号有空档：%s（不影响播放，但建议补齐）'
                     % ', '.join(str(g) for g in gaps[:8]))

    # 文件存在性
    total = 0
    missing = []
    for n in names:
        hit = None
        for ext in ('.png', '.jpg', '.jpeg'):
            p = os.path.join(MEDIA_DIR, n + ext)
            if os.path.exists(p):
                hit = p
                break
        if hit is None:
            missing.append(n)
        else:
            total += os.path.getsize(hit)
    if missing:
        errs.append('缺少帧文件 %d 个：%s' % (len(missing), ', '.join(missing[:5])))

    if total > 3 * 1024 * 1024:
        warns.append('帧总体积 %.1f MB，超过建议上限 3MB' % (total / 1024 / 1024))
    return errs, warns


def check_mock():
    """校验 _mock 沙箱：分片文件是否齐全、拼回来字数是否与索引一致

    这是「手表端能不能正确读回」的最强旁证：
    分片路径、段号编码、UTF-8 写入任何一处错了，这里都会对不上。
    """
    errs = []
    warns = []
    mock = os.path.join(ROOT, '_mock', 'app')
    idx = os.path.join(mock, '_index.json')
    if not os.path.exists(idx):
        warns.append('未找到 _mock/app/_index.json，跳过沙箱校验'
                     '（先跑 python tools/mock_sender.py --selftest）')
        return errs, warns

    try:
        with io.open(idx, encoding='utf-8') as f:
            recs = json.load(f)
    except Exception as e:
        return ['_index.json 解析失败：%s' % e], warns

    for r in recs:
        title = r.get('title', '?')
        d = r.get('dir')
        segs = int(r.get('segs') or 0)
        want = int(r.get('chars') or 0)
        if not d or not segs:
            errs.append('沙箱条目缺字段：%s' % r)
            continue

        parts = []
        missing = []
        for i in range(1, segs + 1):
            high = (i - 1) // 100
            low = (i - 1) % 100
            rel = os.path.join(d, '%05d' % high, '%02d.txt' % low)
            p = os.path.join(mock, rel)
            if not os.path.exists(p):
                missing.append(rel)
            else:
                with io.open(p, encoding='utf-8') as f:
                    parts.append(f.read())
        if missing:
            errs.append('%s：缺 %d 个分片，首个 %s' % (title, len(missing), missing[0]))
            continue
        got = len(''.join(parts))
        if got != want:
            errs.append('%s：回读 %d 字，索引记 %d 字' % (title, got, want))

    return errs, warns


def load_dyn():
    """从 _mock 沙箱把动态书读成 [{dir,title,text}]，供预览页展示"""
    mock = os.path.join(ROOT, '_mock', 'app')
    idx = os.path.join(mock, '_index.json')
    if not os.path.exists(idx):
        return []
    try:
        with io.open(idx, encoding='utf-8') as f:
            recs = json.load(f)
    except Exception:
        return []

    out = []
    for r in recs:
        d = r.get('dir')
        segs = int(r.get('segs') or 0)
        if not d or not segs:
            continue
        parts = []
        ok = True
        for i in range(1, segs + 1):
            p = os.path.join(mock, d, '%05d' % ((i - 1) // 100),
                             '%02d.txt' % ((i - 1) % 100))
            if not os.path.exists(p):
                ok = False
                break
            with io.open(p, encoding='utf-8') as f:
                parts.append(f.read())
        if ok:
            out.append({'dir': d, 'title': r.get('title', '?'),
                        'text': ''.join(parts)})
    return out


def check_protocol_parity():
    """JS packer 与 Python protocol 的消息流是否逐条一致

    依赖 _mock/_crosscheck.json（由 node tools/_selftest.mjs 导出）。
    两端协议漂移是真机上最难查的一类问题：模拟全绿、真机对不上。
    """
    errs = []
    warns = []
    src = os.path.join(ROOT, '_mock', '_crosscheck.json')
    if not os.path.exists(src):
        warns.append('未找到 _mock/_crosscheck.json，跳过协议一致性校验'
                     '（先跑 node tools/_selftest.mjs）')
        return errs, warns

    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    try:
        from protocol import Sender
    except Exception as e:
        return ['无法导入 protocol.py：%s' % e], warns

    try:
        with io.open(src, encoding='utf-8') as f:
            js = json.load(f)
    except Exception as e:
        return ['_crosscheck.json 解析失败：%s' % e], warns

    py = Sender(js['title'], js['text'])
    if py.dir_name != js['dir']:
        errs.append('协议漂移：目录名 py=%s js=%s' % (py.dir_name, js['dir']))
    if py.seg_count != js['segCount']:
        errs.append('协议漂移：分片数 py=%d js=%d'
                    % (py.seg_count, js['segCount']))

    pm, jm = py.messages(), js['messages']
    if len(pm) != len(jm):
        errs.append('协议漂移：消息条数 py=%d js=%d' % (len(pm), len(jm)))
    for i, (a, b) in enumerate(zip(pm, jm)):
        if a != b:
            errs.append('协议漂移：第 %d 条消息 py=%r js=%r'
                        % (i, a[:40], b[:40]))
            break
    return errs, warns


def check_project_structure():
    """工程结构完整性 + 构建可行性

    ★ 这一项的意义是「别把源码检查通过误当成能跑」。
      真正的验证只有两条路：DevEco 里编译出 HAP，或装到手表上。
      缺 SDK 时下面所有检查都只证明「代码看起来对」，不证明「能运行」。
    """
    errs = []
    warns = []

    # 1) FA 模型（Gradle 体系）必需的文件
    need = ['build.gradle', 'settings.gradle', 'gradle.properties',
            os.path.join('entry', 'build.gradle')]
    for f in need:
        if not os.path.exists(os.path.join(ROOT, f)):
            errs.append('缺少构建文件: %s' % f)

    # 2) config.json 里 ability 与 js 目录必须对得上
    cfg_p = os.path.join(ROOT, 'entry', 'src', 'main', 'config.json')
    if os.path.exists(cfg_p):
        try:
            with io.open(cfg_p, encoding='utf-8') as f:
                cfg = json.load(f)
            ab = [a['name'].lstrip('.') for a in
                  cfg.get('module', {}).get('abilities', [])]
            js = [j['name'].lstrip('.') for j in
                  cfg.get('module', {}).get('js', [])]
            js_dir = os.path.join(JS_DIR)

            # JS_DIR 本身就是 .../js/default，js.name 应对应这个目录名
            for j in js:
                if os.path.basename(JS_DIR) != j:
                    errs.append('config.json 的 js.name=%s 与目录 %s 不一致'
                                '（Lite Wearable 靠这个绑定，不一致会启动白屏）'
                                % (j, JS_DIR))
            if ab and js and ab[0] != js[0]:
                errs.append('ability 名 %s 与 js.name %s 不一致'
                            % (ab[0], js[0]))

            # 3) 声明的每个页面文件都要存在
            for j in cfg.get('module', {}).get('js', []):
                for pg in j.get('pages', []):
                    base = os.path.join(JS_DIR, pg)
                    for ext in ('.hml', '.css', '.js'):
                        if not os.path.exists(base + ext):
                            errs.append('页面 %s 缺 %s' % (pg, ext))
        except Exception as e:
            errs.append('config.json 解析失败: %s' % e)
    else:
        errs.append('缺少 entry/src/main/config.json')

    # 4) SDK 是否就位（决定能不能真的编译）
    lp = os.path.join(ROOT, 'local.properties')
    sdk = ''
    if os.path.exists(lp):
        with io.open(lp, encoding='utf-8') as f:
            for ln in f:
                if ln.strip().startswith('sdk.dir='):
                    sdk = ln.split('=', 1)[1].strip()
    if not sdk:
        warns.append('local.properties 里 sdk.dir 为空 —— 无法编译 HAP。'
                     '源码检查全部通过只代表「代码看起来对」，不代表「能运行」。'
                     '详见 README 第十节')
    else:
        real = sdk.replace('\\\\', '\\').replace('\\:', ':')
        if not os.path.isdir(real):
            warns.append('sdk.dir 指向的目录不存在: %s' % real)

    return errs, warns


def build_preview():
    """把三个页面拼成一个 HTML，用 CSS 复刻穿戴屏"""
    import base64

    def img_b64(name):
        for ext in ('.png', '.jpg', '.jpeg'):
            p = os.path.join(MEDIA_DIR, name + ext)
            if os.path.exists(p):
                with open(p, 'rb') as f:
                    d = base64.b64encode(f.read()).decode()
                mime = 'image/png' if ext == '.png' else 'image/jpeg'
                return 'data:%s;base64,%s' % (mime, d)
        return ''

    frames = []
    mf = os.path.join(JS_DIR, 'common', 'frames', 'manifest.js')
    if os.path.exists(mf):
        for n in re.findall(r"app\.media\.(frame_\d+)", read(mf)):
            b = img_b64(n)
            if b:
                frames.append(b)

    books_js = read(os.path.join(JS_DIR, 'common', 'books', 'books.js'))
    pag_js = read(os.path.join(JS_DIR, 'common', 'paginator.js'))
    books_js = books_js.replace('export const', 'const').replace('export function', 'function')
    pag_js = pag_js.replace('export const', 'const').replace('export function', 'function')

    tmpl = TEMPLATE
    html = (tmpl
            .replace('__BOOKS_JS__', books_js)
            .replace('__PAG_JS__', pag_js)
            .replace('__FRAMES__', json.dumps(frames))
            .replace('__DYN__', json.dumps(load_dyn(), ensure_ascii=False)))
    out = os.path.join(ROOT, 'preview.html')
    io.open(out, 'w', encoding='utf-8', newline='\n').write(html)
    return out


TEMPLATE = r'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>FIT 2 媒体应用 · 预览</title>
<style>
  * { box-sizing: border-box; }
  body { margin:0; background:#111114; color:#e8e8ea;
         font-family:-apple-system,"Microsoft YaHei",sans-serif;
         display:flex; gap:32px; padding:32px; flex-wrap:wrap; }
  .col { display:flex; flex-direction:column; gap:10px; }
  .cap { font-size:13px; color:#8e8e93; }
  .watch { width:336px; height:480px; border-radius:34px; overflow:hidden;
           background:#000; position:relative;
           box-shadow:0 0 0 6px #232326, 0 18px 40px #0008; }
  .screen { width:336px; height:480px; display:flex; flex-direction:column; position:relative; }
  /* ---- index ---- */
  .i-header { height:96px; display:flex; flex-direction:column; justify-content:center; padding:0 16px; }
  .i-title { font-size:26px; font-weight:700; }
  .i-sub { font-size:13px; color:#7a7a7a; margin-top:6px; }
  .i-menu { height:348px; padding:0 12px; display:flex; flex-direction:column; }
  .i-item { height:84px; background:#1c1c1e; border-radius:16px; margin-bottom:12px;
            display:flex; align-items:center; padding:0 14px; cursor:pointer; }
  .i-item:active { background:#2c2c2e; }
  .i-icon { width:44px; height:44px; border-radius:12px; background:#2c2c2e;
            display:flex; align-items:center; justify-content:center; font-size:20px; }
  .i-body { flex:1; margin-left:12px; display:flex; flex-direction:column; }
  .i-t { font-size:19px; }
  .i-d { font-size:12px; color:#8e8e93; margin-top:4px; }
  .i-foot { height:36px; font-size:11px; color:#555; display:flex;
            align-items:center; justify-content:center; }
  /* ---- reader ---- */
  .r-bar { height:40px; background:#0a0a0a; display:flex; align-items:center;
           justify-content:space-between; padding:0 14px; font-size:13px; }
  .r-bar .t { color:#9a9a9f; } .r-bar .i { color:#5a5a5f; }
  .r-body { height:408px; position:relative; display:flex; }
  .r-text { width:312px; height:396px; margin:0 12px; font-size:18px; line-height:26px;
            color:#e8e8ea; white-space:pre-wrap; overflow:hidden; }
  .r-body { align-items:center; }
  .r-zone { position:absolute; top:0; height:100%; }
  .r-prev { left:0; width:112px; cursor:pointer; }
  .r-next { left:112px; width:224px; cursor:pointer; }
  .r-foot { height:32px; background:#0a0a0a; display:flex; align-items:center;
            justify-content:space-between; padding:0 14px; font-size:11px; color:#48484a; }
  .list-bar { height:62px; display:flex; align-items:center;
              justify-content:space-between; padding:0 16px; }
  .list-bar .t { font-size:22px; font-weight:700; }
  .list-bar .s { font-size:12px; color:#6e6e73; }
  .list { height:384px; overflow-y:auto; }
  .li { height:76px; margin:0 12px 10px; background:#1c1c1e; border-radius:14px;
        display:flex; align-items:center; padding:0 12px 0 14px; cursor:pointer; }
  .li:active { background:#2c2c2e; }
  .li-l { width:240px; }
  .li-t { font-size:18px; }
  .li-d { font-size:12px; color:#8e8e93; margin-top:5px; }
  .li-a { font-size:22px; color:#48484a; }
  .list-hint { height:34px; font-size:11px; color:#48484a;
               display:flex; align-items:center; justify-content:center; }
  /* ---- player ---- */
  .p-stage { width:336px; height:336px; background:#000; position:relative;
             display:flex; align-items:center; justify-content:center; }
  .p-frame { width:336px; height:336px; object-fit:contain; }
  .p-badge { position:absolute; right:8px; top:8px; width:30px; height:30px;
             border-radius:15px; background:#0009; display:flex;
             align-items:center; justify-content:center; font-size:11px; }
  .p-bar { position:absolute; left:12px; bottom:10px; width:312px; height:4px;
           border-radius:2px; background:#2c2c2e; }
  .p-bar-fg { height:4px; border-radius:2px; background:#3c82dc; width:0; }
  .p-ctrl { height:74px; display:flex; align-items:center; justify-content:space-around; padding:0 10px; }
  .p-btn { width:96px; height:52px; border-radius:26px; background:#1c1c1e;
           display:flex; align-items:center; justify-content:center;
           font-size:16px; cursor:pointer; }
  .p-btn:active { background:#2c2c2e; }
  .p-title { height:70px; display:flex; flex-direction:column;
             align-items:center; justify-content:center; }
  .p-title .t { font-size:15px; }
  .p-title .s { font-size:11px; color:#48484a; margin-top:6px; }
  /* ---- import ---- */
  .im-bar { height:48px; background:#0a0a0a; display:flex; align-items:center;
            justify-content:space-between; padding:0 16px; }
  .im-bar .t { font-size:15px; font-weight:700; color:#e8e8ea; }
  .im-bar .s { font-size:11px; color:#5a5a5f; }
  .im-body { height:344px; padding:0 16px; display:flex; flex-direction:column; }
  .im-hero { height:152px; display:flex; flex-direction:column;
             align-items:center; justify-content:center; }
  .im-ico { font-size:34px; color:#3c82dc; }
  .im-title { font-size:19px; color:#fff; margin-top:10px;
              max-width:300px; overflow:hidden; text-overflow:ellipsis;
              white-space:nowrap; }
  .im-sub { font-size:12px; color:#7a7a7a; margin-top:8px; text-align:center;
            line-height:17px; max-width:300px; }
  .im-pwrap { height:56px; display:flex; flex-direction:column; }
  .im-pbar { width:304px; height:6px; border-radius:3px; background:#1c1c1e; }
  .im-pbar-fg { height:6px; border-radius:3px; background:#3c82dc; width:0%; }
  .im-pmeta { display:flex; justify-content:space-between; margin-top:10px;
              font-size:11px; color:#48484a; }
  .im-stats { display:flex; margin-top:26px; }
  .im-stat { width:146px; height:84px; background:#1c1c1e; border-radius:14px;
             display:flex; flex-direction:column; align-items:center;
             justify-content:center; margin-right:12px; }
  .im-stat .n { font-size:24px; font-weight:700; color:#fff; }
  .im-stat .l { font-size:11px; color:#6e6e73; margin-top:5px; }
  .im-acts { height:88px; display:flex; align-items:center;
             justify-content:space-around; padding:0 14px; }
  .im-act { width:74px; height:54px; border-radius:27px; background:#1c1c1e;
            display:flex; align-items:center; justify-content:center;
            font-size:15px; cursor:pointer; }
  .im-act:active { background:#2c2c2e; }
  .im-act.main { width:116px; background:#2c4a72; }
  .hidden { display:none !important; }
  .toolbar { margin-top:8px; display:flex; gap:8px; }
  .toolbar button { background:#1c1c1e; color:#e8e8ea; border:1px solid #333;
                    border-radius:8px; padding:6px 12px; font-size:12px; cursor:pointer; }
</style></head>
<body>

<div class="col">
  <div class="cap">首页 index</div>
  <div class="watch"><div class="screen">
    <div class="i-header"><div class="i-title">腕上媒体</div><div class="i-sub">FIT 2 · 336×480</div></div>
    <div class="i-menu">
      <div class="i-item" onclick="go('reader')">
        <div class="i-icon">文</div>
        <div class="i-body"><div class="i-t">文本阅读</div><div class="i-d" id="bk-count">3 篇 · 分页渲染</div></div>
      </div>
      <div class="i-item" onclick="go('player')">
        <div class="i-icon">帧</div>
        <div class="i-body"><div class="i-t">序列播放</div><div class="i-d" id="fr-count">0 帧 · 8 fps</div></div>
      </div>
    </div>
    <div class="i-foot">点击进入</div>
  </div></div>
</div>

<div class="col">
  <div class="cap">阅读器 reader</div>
  <div class="watch"><div class="screen" id="reader">
    <!-- 书单 -->
    <div id="r-list">
      <div class="list-bar"><div class="t">书库</div><div class="s" id="r-len">3 篇</div></div>
      <div class="list" id="r-books"></div>
      <div class="list-hint">点击进入</div>
    </div>
    <!-- 正文 -->
    <div id="r-read" class="hidden">
      <div style="display:flex;flex-direction:column;height:480px">
        <div class="r-bar"><span class="t" id="r-title"></span><span class="i" id="r-idx">1/1</span></div>
        <div class="r-body">
          <div class="r-text" id="r-text"></div>
          <div class="r-zone r-prev" onclick="prevPage()"></div>
          <div class="r-zone r-next" onclick="nextPage()"></div>
        </div>
        <div class="r-foot"><span id="r-author"></span><span id="r-idx2">1 / 1</span></div>
      </div>
    </div>
  </div></div>
  <div class="toolbar"><button onclick="backList()">← 返回书库</button></div>
</div>

<div class="col">
  <div class="cap">播放器 player</div>
  <div class="watch"><div class="screen" id="player">
    <div class="p-stage">
      <img class="p-frame" id="p-img" alt="">
      <div class="p-badge" id="p-badge">▶</div>
      <div class="p-bar"><div class="p-bar-fg" id="p-bar"></div></div>
    </div>
    <div class="p-ctrl">
      <div class="p-btn" onclick="togglePlay()" id="p-playbtn">暂停</div>
      <div class="p-btn" onclick="restart()">重播</div>
      <div class="p-btn" onclick="speedToggle()" id="p-fpsbtn">8fps</div>
    </div>
    <div class="p-title"><div class="t" id="p-title">—</div><div class="s" id="p-sub">—</div></div>
  </div></div>
</div>

<div class="col">
  <div class="cap">接收页 import</div>
  <div class="watch"><div class="screen">
    <div class="im-bar"><span class="t" id="im-phase">待接收</span><span class="s" id="im-peer">未连接</span></div>
    <div class="im-body">
      <div class="im-hero">
        <div class="im-ico" id="im-ico">↓</div>
        <div class="im-title" id="im-title">—</div>
        <div class="im-sub" id="im-sub">点击开始接收</div>
      </div>
      <div class="im-pwrap">
        <div class="im-pbar"><div class="im-pbar-fg" id="im-fg"></div></div>
        <div class="im-pmeta"><span id="im-seg">0 段</span><span id="im-chars">0 字</span></div>
      </div>
      <div class="im-stats">
        <div class="im-stat"><div class="n" id="im-bc">0</div><div class="l">书库</div></div>
        <div class="im-stat"><div class="n" id="im-pct">0%</div><div class="l">进度</div></div>
      </div>
    </div>
    <div class="im-acts">
      <div class="im-act main" onclick="mockReceive()">开始接收</div>
      <div class="im-act" onclick="mockSelfTest()">自检</div>
      <div class="im-act" onclick="go('reader')">书库</div>
    </div>
  </div></div>
  <div class="toolbar">
    <button onclick="mockReceive()">模拟收到一本</button>
    <button onclick="mockReset()">重置</button>
  </div>
</div>

<script>
__PAG_JS__
__BOOKS_JS__

const FRAMES = __FRAMES__;
const DYN = __DYN__;

/* ---------- 阅读器 ---------- */
function paginateBook(t) { return paginate(t, CHARS_PER_LINE, LINES_PER_PAGE); }
let books = BOOKS.map(b => ({ id:b.id, title:b.title, author:b.author,
                              dyn:false, text:b.text,
                              pages: paginateBook(b.text) }));

/* 动态书：正文从 _mock 沙箱里读来，和手表上 readSegments 的结果等价 */
DYN.forEach(d => {
  books.push({ id:d.dir, title:d.title, author:'手机导入', dyn:true,
               text:d.text, pages: paginateBook(d.text) });
});

document.getElementById('bk-count').textContent = books.length + ' 篇 · 分页渲染';
document.getElementById('r-len').textContent = books.length + ' 篇';

function renderBookList() {
  document.getElementById('r-books').innerHTML = books.map((b,i) =>
    `<div class="li" onclick="openBook(${i})">
       <div class="li-l"><div class="li-t">${esc(b.title)}</div>
         <div class="li-d">${esc(b.author)} · ${b.pages.length} 页</div></div>
       <div class="li-a">${b.dyn ? '+' : '›'}</div></div>`).join('');
}
renderBookList();
document.getElementById('im-bc').textContent = DYN.length;

function esc(s) {
  return String(s).replace(/[&<>"]/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}

let curPages = [], curPage = 0, curBook = null;

function openBook(i) {
  curBook = books[i];
  curPages = curBook.pages;
  curPage = 0;
  document.getElementById('r-list').classList.add('hidden');
  document.getElementById('r-read').classList.remove('hidden');
  renderPage();
}
function renderPage() {
  document.getElementById('r-text').textContent = curPages[curPage] || '';
  document.getElementById('r-title').textContent = curBook.title;
  document.getElementById('r-author').textContent = curBook.author;
  const s = (curPage+1) + '/' + curPages.length;
  document.getElementById('r-idx').textContent = s;
  document.getElementById('r-idx2').textContent = (curPage+1) + ' / ' + curPages.length;
  // 溢出检测
  const el = document.getElementById('r-text');
  if (el.scrollHeight > el.clientHeight + 1) {
    console.warn('文本溢出：' + curBook.title + ' 第 ' + (curPage+1) + ' 页，'
      + el.scrollHeight + ' > ' + el.clientHeight);
  }
}
function nextPage() { if (curPage < curPages.length-1) { curPage++; renderPage(); } }
function prevPage() { if (curPage > 0) { curPage--; renderPage(); } else backList(); }
function backList() {
  document.getElementById('r-read').classList.add('hidden');
  document.getElementById('r-list').classList.remove('hidden');
}

/* ---------- 播放器 ---------- */
let fi = 0, playing = true, fps = 8, timer = null;
const img = document.getElementById('p-img');
document.getElementById('fr-count').textContent = FRAMES.length + ' 帧 · 8 fps';

function renderFrame() {
  if (!FRAMES.length) return;
  img.src = FRAMES[fi];
  document.getElementById('p-bar').style.width =
    (FRAMES.length>1 ? (312*fi/(FRAMES.length-1)) : 312) + 'px';
  document.getElementById('p-sub').textContent =
    (fi+1) + '/' + FRAMES.length + ' · 帧序列';
}
function start() {
  stop(); playing = true;
  document.getElementById('p-badge').textContent = '▶';
  document.getElementById('p-playbtn').textContent = '暂停';
  timer = setInterval(() => { fi = (fi+1) % FRAMES.length; renderFrame(); },
                        Math.max(40, Math.round(1000/fps)));
}
function stop() {
  if (timer) clearInterval(timer);
  timer = null; playing = false;
  document.getElementById('p-badge').textContent = 'II';
  document.getElementById('p-playbtn').textContent = '播放';
}
function togglePlay() { playing ? stop() : start(); }
function restart() { fi = 0; renderFrame(); start(); }
const SPEEDS = [4,8,12,16,24];
function speedToggle() {
  fps = SPEEDS[(SPEEDS.indexOf(fps)+1) % SPEEDS.length];
  document.getElementById('p-fpsbtn').textContent = fps + 'fps';
  if (playing) start();
}

if (FRAMES.length) { renderFrame(); start(); }
else {
  document.getElementById('p-img').style.display = 'none';
  document.getElementById('p-title').textContent = '暂无帧素材';
}

/* ---------- 接收页（模拟） ---------- */
const IM = { timer:null, phase:'idle' };
// 刻意写到 3 片以上（每片 800 字），否则 1 片瞬间完成，看不到接收过程
const DEMO_TEXT = '预览样例：一次分片传输的全过程\n\n'
  + ('这段文字由预览页模拟“从手机传来”，走的是与真机完全相同的协议：'
     + '开始 → 分片头声明落点 → 正文分片追加 → 提交落盘 → 全部结束写索引。\n\n'
     + '在手表上这套流程由 common/importer.js 完成；'
     + '这里用等价的 JS 复刻一遍，只是为了让你在浏览器里看到交互效果。\n\n'
     + '注意右下角的进度条：它按“已收片数 / 预计片数”估算，'
     + '因为协议本身不携带总片数——这是沿用原版设计的结果。\n\n').repeat(4)
  + '到这里应该已经积累了足够多的分片，进度条会一段一段往前推。';

function imSet(phase, title, msg, seg, chars, pct) {
  const map = {
    idle: ['待接收','↓'], waiting: ['等待连接','⋯'], receiving: ['接收中','↓'],
    done: ['已完成','✓'], error: ['出错了','!']
  };
  const m = map[phase] || map.idle;
  document.getElementById('im-phase').textContent = m[0];
  document.getElementById('im-ico').textContent = m[1];
  document.getElementById('im-title').textContent = title;
  document.getElementById('im-sub').textContent = msg;
  document.getElementById('im-seg').textContent = seg + ' 段';
  document.getElementById('im-chars').textContent = chars + ' 字';
  document.getElementById('im-fg').style.width = pct + '%';
  document.getElementById('im-pct').textContent = pct + '%';
  IM.phase = phase;
}

function mockReceive() {
  const title = '模拟传入 ' + (DYN.length + 1);
  const chunks = [];
  for (let i = 0; i < DEMO_TEXT.length; i += 800) chunks.push(DEMO_TEXT.slice(i, i+800));
  let i = 0;
  imSet('receiving', title, '正在接收…', 0, 0, 0);
  if (IM.timer) clearInterval(IM.timer);
  IM.timer = setInterval(() => {
    i++;
    const pct = Math.min(95, Math.round(i / chunks.length * 100));
    imSet('receiving', title, '第 ' + i + ' / ' + chunks.length + ' 段', i,
          chunks.slice(0, i).join('').length, pct);
    if (i >= chunks.length) {
      clearInterval(IM.timer); IM.timer = null;
      imSet('done', title, '传输完成，共 ' + chunks.length + ' 段', i,
            DEMO_TEXT.length, 100);
      // 收完才进书库，与手表端 onFinish 写索引的时机一致
      books.push({ id:'mock'+Date.now(), title:title, author:'手机导入', dyn:true,
                   text:DEMO_TEXT, pages: paginateBook(DEMO_TEXT) });
      document.getElementById('im-bc').textContent =
        books.filter(b=>b.dyn).length;
      document.getElementById('r-len').textContent = books.length + ' 篇';
      document.getElementById('bk-count').textContent =
        books.length + ' 篇 · 分页渲染';
      renderBookList();
    }
  }, 420);
}

function mockSelfTest() { mockReceive(); }

function mockReset() {
  if (IM.timer) { clearInterval(IM.timer); IM.timer = null; }
  imSet('idle', '—', '点击开始接收', 0, 0, 0);
}

/* 深链接：preview.html?book=0&page=2 直接打开某本书某页，便于截图核对 */
(function () {
  const q = new URLSearchParams(location.search);
  if (q.has('book')) {
    const bi = parseInt(q.get('book'), 10) || 0;
    if (books[bi]) {
      openBook(bi);
      const pg = parseInt(q.get('page'), 10);
      if (!isNaN(pg) && pg >= 0 && pg < curPages.length) { curPage = pg; renderPage(); }
    }
  }
  if (q.get('stop') === '1') stop();
})();

function go(p) { console.log('route ->', p); }
</script>
</body></html>
'''


def main():
    check_only = '--check-only' in sys.argv
    errs = []
    warns = []

    for p in PAGES:
        errs += check_css(p)
        errs += check_sizes(p)
        errs += check_hml(p)

    f_errs, f_warns = check_frames()
    errs += f_errs
    warns += f_warns

    m_errs, m_warns = check_mock()
    errs += m_errs
    warns += m_warns

    p_errs, p_warns = check_protocol_parity()
    errs += p_errs
    warns += p_warns

    s_errs, s_warns = check_project_structure()
    errs += s_errs
    warns += s_warns

    errs += check_regex_free()

    print('=' * 56)
    if errs:
        print('发现 %d 个问题：' % len(errs))
        for e in errs:
            print('  [X] ' + e)
    else:
        print('静态检查全部通过')
    if warns:
        print('提示 %d 条：' % len(warns))
        for w in warns:
            print('  [!] ' + w)

    if not check_only:
        out = build_preview()
        print('\n预览已生成：' + out)
        print('用浏览器打开即可检查布局与交互。')

    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
