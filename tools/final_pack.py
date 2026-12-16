# -*- coding: utf-8 -*-
"""Lite Wearable 定稿打包 v2 —— 补齐「40.配置文件格式错误」的全部缺项。

★ 演进史（每一版都被真机打回）
   v1 (11.17) STORED + 单层签名            → 报 10.内部错误
   v2 (11.18) 两阶段签名 + 外层 Sig Block  → 报 40
   v3 (11.19) 改 target=6                  → 仍报 40
   v4 (本版)  逐条目对齐 3 个可安装参考包  → 见 README 11.21
   ★ v4 修的两个「真·缺项」，都是 v1~v3 从未进过包的：
      ① icon_small.png / icon_small.bin —— 三个可安装包都有，我们一直没有
      ② pack.info                       —— 名字就是「包配置文件」
      ③ *.bc 字节码                      —— 已编译但 Gradle 链没打进去
      ④ image_convert_result.txt

用法：
    python -X utf8 tools/final_pack.py
"""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from rebuild_bin import build, parse                      # noqa: E402
from pack_hap import _strip_bin_signature                 # noqa: E402
from make_bin_icon import make_bin_icon                   # noqa: E402
from make_icon import write_png                           # noqa: E402

SIGN = r'E:/harmonyos-fit2sdk/toolchains/lib/hapsigntoolv2.jar'
P12 = os.path.join(ROOT, 'signing', 'huaweifit2-legacy.p12')
WQ = r'E:/WQWork/个人资料/小程序 吉伊工具箱'
CER_RAW = os.path.join(WQ, 'wangqi0079-test.cer')   # 原始链序：Root → 中间 → 叶子（错的）
CER = os.path.join(ROOT, 'signing', 'chain-ordered.cer')  # 重排后：叶子 → 中间 → Root
P7B = os.path.join(WQ, 'huawei.fit2.Big_LageeDebug.p7b')
ALIAS = 'huaweifit2big-lagee'
PW = bytes.fromhex('57616e6771693030373940').decode('utf-8')

SOURCE_HAP = os.path.join(ROOT, 'entry', 'build', 'outputs', 'hap', 'debug',
                          'entry-debug-lite-unsigned.hap')
BC_BUILD = os.path.join(ROOT, 'tools', '_litebuild', 'build')
OUT = os.path.join(ROOT, 'fit2media-install.hap')
TARGET_API = 6
SCREEN = '466*466'
QUANT_LEVELS = 32        # 帧图像素量化级数；256 = 不量化。详见 quantize_frame()
BUNDLE = 'huawei.fit2.Big_Lagee'
PAGES = ['index', 'reader', 'player', 'import', 'diag']
ICON_SMALL = 80
ICON_MAIN = 114         # ★ 参考包实测：114x114（西窗烛/腕上阅读器）
                        #   或 216x216（敲木鱼）。我们原来是 256x256，
                        #   超出显示上限 → 系统画不出 → 桌面橘黄占位方块。
_ICON_ENTS = []         # ⑤a 阶段填充，供终检核对图标透明度/同源
RESTOOL = 'E:/harmonyos-fit2sdk/java/3.0.0.5/build-tools/restool.exe'
SRC_RES = os.path.join(ROOT, 'entry', 'src', 'main', 'resources')

# 内层归档里「资源类」条目的统一 path 前缀（参考包口径）
P_RES = '/assets/entry/resources/base/media'


def reorder_cert(src, dst):
    """把 .cer 重排成「叶子 → 中间」，**剔除自签根**，供 -certpath 使用。

    ★ 2026-12-15 实测装表报「31.签名验证失败」的两层真因：

      ① 证书链多了自签根（这一层是主因）
         AGC 下发的 wangqi0079-test.cer 含 3 张：Root CA G2 / DevRel CA G2 / 王琪 Development。
         但三个可安装参考包的 PKCS#7 里都只有 **2 张、不含自签根**：
             我要敲木鱼 / 西窗烛 / 腕上阅读器
               [0] HOS AppGallery Application Release
               [1] Huawei CBG Software Signing Service CA
         hapsigntoolv2 收到含根的链时，会**把自签根排到第 1 位**（不是按传入顺序！），
         于是 signerInfo 的 sid 指向第 2 张 → 设备按「第 1 张 = 签名者」解析时对不上 → 31。
         实测对照（asn1parse 取证书 serial 与 sid）：
             传 3 张含根 → 证书 [Root, Leaf, DevRel]，sid → 第 2 张  ✗
             传 2 张去根 → 证书 [Leaf, DevRel]      ，sid → 第 1 张  ✓
         注意：「按传入顺序原样写入」这个早期判断是错的，工具自己会重排，
         所以**改文件顺序没用**，必须去根。这就是 chain-ordered.cer 无效的原因。

      ② 早期误判记录（保留以免重犯）
         曾以为是 `.cer` 里 Root 在前的顺序问题，写了 chain-ordered.cer 重排成叶子在前，
         结果装表仍报 31 —— 因为工具会重排，根还在就还是被顶到第一位。
    """
    d = open(src, 'rb').read()
    blocks = re.findall(rb'-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----',
                        d, re.S)
    if not blocks:
        raise SystemExit('证书文件里没解析出 PEM 证书块: %s' % src)

    tmp = os.path.join(ROOT, '_certone.pem')
    items = []
    for b in blocks:
        open(tmp, 'wb').write(b)
        r = subprocess.run(['openssl', 'x509', '-in', tmp, '-noout',
                            '-subject', '-issuer'],
                           capture_output=True, text=True, errors='replace')
        subj = issuer = ''
        for ln in r.stdout.splitlines():
            if ln.startswith('subject='):
                subj = ln[8:].strip()
            elif ln.startswith('issuer='):
                issuer = ln[7:].strip()
        items.append({'pem': b, 'subj': subj, 'issuer': issuer,
                      'root': subj == issuer})
    if os.path.exists(tmp):
        os.remove(tmp)

    # 叶子 = 非自签名，且没有别的证书以它为 issuer
    leaf = None
    for it in items:
        if it['root']:
            continue
        if not [x for x in items if x['issuer'] == it['subj']]:
            leaf = it
            break
    if leaf is None:
        leaf = next((x for x in items if 'Development' in x['subj']), items[-1])

    chain, cur, guard = [leaf], leaf, 0
    while guard < 10:
        guard += 1
        nxt = next((x for x in items if x['subj'] == cur['issuer']), None)
        if not nxt or nxt in chain:
            break
        chain.append(nxt)
        cur = nxt

    dropped = [it for it in chain if it['root']]      # ★ 剔除自签根
    chain = [it for it in chain if not it['root']]
    if not chain:
        raise SystemExit('去根后链为空，检查证书文件')

    out = b'\n'.join(it['pem'].strip() for it in chain) + b'\n'
    open(dst, 'wb').write(out)
    print('   证书链 → %d 张（已剔除自签根 %d 张）: %s'
          % (len(chain), len(dropped),
             ' → '.join(it['subj'].split(',')[-1].strip() for it in chain)))
    return dst


def verify_cert_block(bin_signed, bin_plain):
    """签名后断言：PKCS#7 里证书不含自签根，且 signerInfo 的 sid 指向第 1 张。

    ★ 这一步是 31 的守门员。改了签名参数却没断言，很容易又退回含根形态。
    """
    raw = open(bin_plain, 'rb').read()
    sd = open(bin_signed, 'rb').read()
    blk = sd[len(raw):]
    jsonLen = struct.unpack_from('>H', blk, 2)[0]
    o = 16 + jsonLen
    tot = 4 + ((blk[o + 2] << 8) | blk[o + 3])
    p7 = blk[o:o + tot]
    tmp = os.path.join(ROOT, '_v.p7')
    open(tmp, 'wb').write(p7)
    r = subprocess.run(['openssl', 'pkcs7', '-inform', 'DER', '-in', tmp,
                        '-print_certs'], capture_output=True, text=True,
                       errors='replace')
    pems = re.findall(rb'-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----',
                      r.stdout.encode('utf-8', 'replace'), re.S)
    subjects = []
    for pem in pems:
        open('_v.pem', 'wb').write(pem)
        rr = subprocess.run(['openssl', 'x509', '-in', '_v.pem', '-noout',
                             '-subject', '-issuer'], capture_output=True,
                            text=True, errors='replace')
        s = i2 = ''
        for ln in rr.stdout.splitlines():
            if ln.startswith('subject='):
                s = ln[8:].strip()
            elif ln.startswith('issuer='):
                i2 = ln[7:].strip()
        subjects.append((s, s == i2))
    if os.path.exists('_v.pem'):
        os.remove('_v.pem')

    # signerInfo 的 sid 是否指向第 1 张
    rr = subprocess.run(['openssl', 'asn1parse', '-inform', 'DER', '-in', tmp, '-i'],
                        capture_output=True, text=True, errors='replace')
    os.remove(tmp)
    lines = rr.stdout.splitlines()
    cert_start = signer_start = None
    for ln in lines:
        s = ln.strip()
        off = int(s.split(':')[0])
        if 'd=3' in s and 'cont [ 0 ]' in s:
            cert_start = off
        if 'd=3' in s and ' SET' in s and 'cons' in s:
            signer_start = off
    certs, cur = [], None
    for ln in lines:
        s = ln.strip()
        off = int(s.split(':')[0])
        if cert_start is None or signer_start is None:
            break
        if 'd=4' in s and 'SEQUENCE' in s and 'cons' in s and cert_start < off < signer_start:
            cur = off
        elif cur is not None and off < signer_start and 'd=6' in s and 'INTEGER' in s:
            certs.append(s.split(':')[-1].strip())
            cur = None
    sid = None
    for ln in lines:
        s = ln.strip()
        off = int(s.split(':')[0])
        if signer_start is not None and off >= signer_start and 'INTEGER' in s and 'prim' in s:
            v = s.split(':')[-1].strip()
            if v.upper() in ('01', '1'):
                continue
            sid = v
            break
    first_ok = bool(certs and sid and
                    certs[0].lstrip('0').upper() == sid.lstrip('0').upper())
    no_root = not any(root for _, root in subjects)
    print('   签名块校验   → 证书 %d 张，含自签根=%s，sid 指向第 1 张=%s'
          % (len(subjects), not no_root, first_ok))
    if not no_root or not first_ok:
        raise SystemExit('⑥ 签名块不合格：含自签根 或 sid 不在第 1 张 → 会报 31')
    return True


def p7b_to_profile_json(p7b, dst):
    d = open(p7b, 'rb').read()
    i = d.find(b'{"version-name')
    if i < 0:
        raise SystemExit('p7b 里找不到 {"version-name')
    depth, end = 0, None
    for k in range(i, len(d)):
        c = d[k:k + 1]
        if c == b'{':
            depth += 1
        elif c == b'}':
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    open(dst, 'wb').write(d[i:end])
    return dst


def make_pack_info(ents):
    """生成 pack.info —— 文件名直译就是「包配置文件」。

    ★ 三个可安装参考包都有它，位置在内层归档最前（config.json 前后均可）。
    ★ 内容 = config.json 的摘要投影，不是全文。
    """
    cfg = json.loads([e for e in ents if e['name'] == 'config.json'][0]
                     ['data'].decode('utf-8'))
    abil = cfg['module'].get('abilities') or [{}]
    info = {
        'summary': {
            'app': {
                'bundleName': cfg['app']['bundleName'],
                'version': {
                    'code': cfg['app']['version']['code'],
                    'name': cfg['app']['version']['name'],
                },
            },
            'modules': [{
                'deviceType': cfg['module']['deviceType'],
                'abilities': [{
                    'name': abil[0].get('name', 'default'),
                    'label': abil[0].get('label', '$string:app_name'),
                }],
                'distro': cfg['module']['distro'],
                'apiVersion': cfg['app']['apiVersion'],
            }],
        },
        'packages': [{
            'deviceType': cfg['module']['deviceType'],
            'moduleType': 'entry',
            'deliveryWithInstall': True,
            'name': 'entry-release-lite',
        }],
    }
    return json.dumps(info, ensure_ascii=False, indent=4).encode('utf-8')


def rebuild_resources_index(cfg, workdir):
    """用 restool 重新生成 resources.index。

    ★ 为什么必须重跑：resources.index 是资源 ID 表，restool 在构建时按当时
      的 resources/ 生成。后补的图标不进索引 → 设备按索引查不到 → 报
      「40.配置文件格式错误」。

    ★★★ 2026-12-15 第三轮（修「一直安装中没有结果」）★★★
      这里**必须只放图标，不放帧图**。原因有两个，都很硬：
        ① 体积：帧图 24 张 × 288×288 RGBA = 8 MB 未压缩位图。
           同时放 resources 体系和 JS 体系 = 两份 = 16 MB 内层。
           手表要先解压整个内层才能校验安装 → 16 MB 直接卡死。
        ② 资源 ID 错位：restool 把 frame_*.jpg 也登记进 media，
           于是 MEDIA_FRAME_000 拿到 0x1000003 ... icon 被挤到 0x100001b。
           而 config.json 的 labelId=0x1000002 正好落在 frame 上。
      参考包实测（三个都一样）：resources/base/media 只有 **4 个**条目
      —— icon.png / icon.bin / icon_small.png / icon_small.bin，
      全部帧图都在 /assets/js/default/common/ 下，走路径访问。
      所以 stage 阶段就把 frame_*.jpg 剔掉，只留图标。
    """
    stage = os.path.join(workdir, '_resstage')
    out = os.path.join(workdir, '_resout')
    for d in (stage, out):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)
    shutil.copytree(SRC_RES, os.path.join(stage, 'resources'))
    # ★ 关键：restool 只看图标，帧图一律不参与资源表
    med = os.path.join(stage, 'resources', 'base', 'media')
    dropped_frames = 0
    if os.path.isdir(med):
        for f in os.listdir(med):
            # v40：帧图含 png + bin，restool 一律不许登记（含 .bin）
            if re.match(r'^frame_\d+\.(jpg|png|bin)$', f):
                os.remove(os.path.join(med, f))
                dropped_frames += 1
    # config.json 用 restool 需要的形态
    cj = os.path.join(stage, 'config.json')
    io_open = open(cj, 'w', encoding='utf-8', newline='\n')
    io_open.write(json.dumps(cfg, ensure_ascii=False, indent=4))
    io_open.close()

    cmd = [RESTOOL, 'package', '-i', stage, '-o', out,
           '-p', BUNDLE, '-j', cj,
           '-r', os.path.join(out, 'ResourceTable.h'), '-f']
    r = subprocess.run(cmd, cwd=stage, capture_output=True, text=True,
                       errors='replace')
    blob = (r.stdout or '') + (r.stderr or '')
    if 'compile success' not in blob:
        print(blob[-1200:])
        raise SystemExit('restool 失败')
    idx = os.path.join(out, 'resources.index')
    if not os.path.exists(idx):
        raise SystemExit('restool 没产出 resources.index')
    data = open(idx, 'rb').read()
    if b'icon_small' not in data:
        raise SystemExit('新 index 里仍无 icon_small，拒绝继续')
    # 自证：帧图不许再进资源表
    if b'frame_' in data:
        raise SystemExit('index 里仍有 frame_ —— 资源表被帧图污染，拒绝继续')
    n_media = data.count(b'resources/base/media/')
    print('   ①c restool     → index %d B，media %d 个（剔除帧图 %d 张）'
          % (len(data), n_media, dropped_frames))
    if n_media > 6:
        raise SystemExit('index 声明了 %d 个 media（应 <=4），拒绝继续' % n_media)
    return data, os.path.join(out, 'resources')


def _icon_corner_alpha(name):
    """读包内 icon.png / icon_small.png 四角 alpha（最小值为准）。

    ★ 为什么查四角：FIT 2 是圆屏。参考包三个图标的四角 alpha 都是 0
      （约 20% 像素透明），系统按圆形裁切后只显示主体。我们曾经画成
      「整块不透明深蓝」→ 桌面就是一个实心靛蓝方块。
    """
    hit = [e for e in _ICON_ENTS if e['name'] == name]
    if not hit:
        return -1
    d = hit[0]['data']
    if d[:8] != b'\x89PNG\r\n\x1a\n':
        return -1
    w, h = struct.unpack('>II', d[16:24])
    # 直接解 IDAT 拿原始像素太麻烦；这里用最小合法 PNG 反推：
    # 四角像素在 raw 里的位置随 filter 变化，稳妥做法是交给 PIL（若可用）。
    try:
        import io as _io
        from PIL import Image
        im = Image.open(_io.BytesIO(d)).convert('RGBA')
        pts = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
        return min(im.getpixel(p)[3] for p in pts)
    except Exception:
        return -1


def _iconbin_corner_alpha(name):
    """读包内 icon.bin 四角 alpha。格式：8 字节头 + RGBA8888。"""
    hit = [e for e in _ICON_ENTS if e['name'] == name]
    if not hit:
        return -1
    d = hit[0]['data']
    if len(d) < 16:
        return -1
    w, h = struct.unpack('<HH', d[4:8])
    if len(d) != 8 + w * h * 4:
        return -1
    px = d[8:]

    def a(x, y):
        return px[(y * w + x) * 4 + 3]
    return min(a(0, 0), a(w - 1, 0), a(0, h - 1), a(w - 1, h - 1))


def _icon_same_source():
    """icon.bin 与 icon.png 是否同一张图（逐像素比）。

    ★ 曾经 .png 与 .bin 各用一个绘制函数：.bin 四角透明（对），
      .png 整块不透明（错），桌面取 .png → 靛蓝方块。
    """
    png = [e for e in _ICON_ENTS if e['name'] == 'icon.png']
    bin_ = [e for e in _ICON_ENTS if e['name'] == 'icon.bin']
    if not png or not bin_:
        return False
    d = bin_[0]['data']
    w, h = struct.unpack('<HH', d[4:8])
    px = d[8:]
    try:
        import io as _io
        from PIL import Image
        im = Image.open(_io.BytesIO(png[0]['data'])).convert('RGBA')
        if im.size != (w, h):
            return False
        # 抽样比（全量比 12996 像素也很快，但抽样足够且更稳）
        step = max(1, w // 24)
        for y in range(0, h, step):
            for x in range(0, w, step):
                o = (y * w + x) * 4
                if tuple(px[o:o + 4]) != im.getpixel((x, y)):
                    return False
        return True
    except Exception:
        return False


def manifest_frame_count():
    """manifest.js 实际引用的帧数（裁剪与终检的唯一真源）。

    ★ 兼容两种引用写法：
        旧: $r('app.media.frame_000')   —— 本项目 ace-loader 缺 loader 不展开，已弃用
        新: '/common/frames/frame_000.jpg' —— 参考包口径的路径字符串
    只认 FRAMES 数组里的条目，注释里出现的示例不算。
    """
    mf = os.path.join(ROOT, 'entry', 'src', 'main', 'js', 'default',
                      'common', 'frames', 'manifest.js')
    txt = open(mf, encoding='utf-8').read()
    # 先掐掉块注释，避免把注释里的示例当成真引用
    txt = re.sub(r'/\*.*?\*/', '', txt, flags=re.S)
    txt = re.sub(r'//[^\n]*', '', txt)
    hits = set(re.findall(r'frame_(\d+)', txt))
    return len(hits)


def quantize_frame(data, levels):
    """把 Lite 位图（00 01 00 00 + w + h + RGBA）按通道量化到 levels 级。

    ★ 为什么需要（2026-12-15 实测，装表卡 3 分钟）
        素材是「黑底 + 同心圆环 + 中心白点」的线框图，却有 3259~4524 种唯一色，
        全部来自**抗锯齿边缘的中间色**。Deflate 对「大量近似但不相等」的像素值
        效率极低（288x288 一帧只压 3.2~9.4x），而参考包是扁平 UI 图标能压 18~22x。
        量化后相同字节大量重复，压缩率立刻上去：

            256 级 → frame_012 唯一色 4175, HAP 1.80 MB
             64 级 →              1042, HAP 1.13 MB
             32 级 →               343, HAP 0.75 MB   ← 默认，肉眼几乎无差
             16 级 →               113, HAP 0.44 MB

    ★ 只改像素值，**不改位图格式**（仍是 00 01 00 00 + w + h + RGBA），
      设备端解码路径完全不变，不会有兼容风险。
    """
    if levels >= 256 or data[:4] != b'\x00\x01\x00\x00':
        return data
    step = 256 // levels
    lut = bytearray(256)
    for i in range(256):
        lut[i] = min(255, (i // step) * step + step // 2)
    px = bytearray(data[8:])
    for i in range(0, len(px), 4):
        px[i] = lut[px[i]]
        px[i + 1] = lut[px[i + 1]]
        px[i + 2] = lut[px[i + 2]]
    return data[:8] + bytes(px)


def cert_has_root(hap):
    """终检用：最终 .hap 的签名块里是否混入自签根（有则必报 31）。"""
    z = zipfile.ZipFile(hap)
    body = z.read(z.infolist()[0].filename)
    pos = body.rfind(b'hw signed app')
    add_len = struct.unpack_from('>I', body, pos + 20)[0]
    blk = body[len(body) - add_len:]
    jsonLen = struct.unpack_from('>H', blk, 2)[0]
    o = 16 + jsonLen
    tot = 4 + ((blk[o + 2] << 8) | blk[o + 3])
    tmp = os.path.join(ROOT, '_r.p7')
    open(tmp, 'wb').write(blk[o:o + tot])
    r = subprocess.run(['openssl', 'pkcs7', '-inform', 'DER', '-in', tmp,
                        '-print_certs'], capture_output=True, text=True,
                       errors='replace')
    pems = re.findall(rb'-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----',
                      r.stdout.encode('utf-8', 'replace'), re.S)
    os.remove(tmp)
    found = False
    for pem in pems:
        open('_r.pem', 'wb').write(pem)
        rr = subprocess.run(['openssl', 'x509', '-in', '_r.pem', '-noout',
                             '-subject', '-issuer'], capture_output=True,
                            text=True, errors='replace')
        s = i2 = ''
        for ln in rr.stdout.splitlines():
            if ln.startswith('subject='):
                s = ln[8:].strip()
            elif ln.startswith('issuer='):
                i2 = ln[7:].strip()
        if s == i2:
            found = True
    if os.path.exists('_r.pem'):
        os.remove('_r.pem')
    return found


def main():
    # ---------- 取出原始内层 bin ----------
    z = zipfile.ZipFile(SOURCE_HAP)
    if len(z.infolist()) != 1:
        raise SystemExit('源包不是单条目形态')
    i0 = z.infolist()[0]
    raw = z.read(i0.filename)
    st = _strip_bin_signature(raw)
    if st is not None:
        raw = st
    print('原始内层 bin : %d B, comp=%d' % (len(raw), i0.compress_type))

    head, ents = parse(raw)
    have = {e['name'] for e in ents}
    print('原始条目     : %d' % len(ents))

    # ---------- ① 修 / 补 config.json ----------
    ce = [x for x in ents if x['name'] == 'config.json'][0]
    cfg = json.loads(ce['data'].decode('utf-8'))
    cfg['deviceConfig'] = {}
    cfg['app']['apiVersion']['target'] = TARGET_API
    cfg['module']['distroFilter'] = {
        'screenShape': {'value': ['circle', 'rect'], 'policy': 'include'},
        'screenWindow': {'value': [SCREEN], 'policy': 'include'},
    }
    # ---------- ①v 版本号每次打包自动递增 ----------
    # ★★★ 2026-12-15 第三轮定案（修「一直安装中，没有执行结果」）★★★
    #   v6 / v7 / v8 的 versionCode 全是 1、versionName 全是 1.0.0。
    #   华为调测助手对「同版本号 + 同签名」的覆盖安装不会真的装 ——
    #   它会一直停在「安装中」，既不报错也不结束。用户看到的就是卡死。
    #   任何一次改动都必须让 versionCode 变大，否则等于白装。
    #   计数落在 tools/.build_version，首次运行从 1 起、本次写成 2。
    _vfile = os.path.join(ROOT, 'tools', '.build_version')
    try:
        _cur = int(open(_vfile).read().strip())
    except Exception:
        _cur = 1
    _new = max(_cur + 1, cfg['app']['version']['code'] + 1)
    try:
        open(_vfile, 'w').write(str(_new))
    except Exception as _ex:
        print('①v 版本计数写入失败（%s），继续' % _ex)
    old_code = cfg['app']['version']['code']
    old_name = cfg['app']['version']['name']
    cfg['app']['version']['code'] = _new
    cfg['app']['version']['name'] = '1.0.%d' % (_new - 1)
    print('   ①v version    → code %d → %d，name %s → %s（不递增会卡「安装中」）'
          % (old_code, _new, old_name, cfg['app']['version']['name']))

    # ★★★ pages 以 PAGES 常量（或源码 config.json）为唯一真源 ★★★
    #   源 HAP 是 gradle 按**历史** config.json 打的，里面的 pages 可能写着
    #   后来已经删掉的页面。不重写就会：
    #     ① config 登记了不存在的页面 → 设备尝试加载即失败 → 黑屏；
    #     ② manifest.json（③d）跟着一起错 → 入口解析失败 → 黑屏。
    #   两个可安装参考包实测 manifest 与 config 的 pages 完全一致。
    want_pages = ['pages/%s/%s' % (p, p) for p in PAGES]
    old_pages_cfg = cfg['module']['js'][0]['pages']
    cfg['module']['js'][0]['pages'] = want_pages
    ce['data'] = json.dumps(cfg, ensure_ascii=False, indent=4).encode('utf-8')
    print('\n① config.json  → deviceConfig={} target=%d distroFilter✓'
          % TARGET_API)
    print('   ①a pages      → %d → %d 个（以 PAGES 为准）%s'
          % (len(old_pages_cfg), len(want_pages),
             '' if old_pages_cfg == want_pages else '  ★原表含已删页面'))

    # ---------- ①b 确保源码 resources 里有 icon_small.png ----------
    # ★ 关键：resources.index 由 restool 在构建时生成。若加图标时漏了源码目录，
    #   图标即使塞进包，索引里也没有注册 → 设备按索引找不到资源 → 报「配置文件格式错误」。
    src_icon_small = os.path.join(SRC_RES, 'base', 'media', 'icon_small.png')
    need_restool = False
    if not os.path.exists(src_icon_small):
        write_png(src_icon_small, ICON_SMALL)
        need_restool = True
        print('①b 源码补 icon_small.png → %s' % src_icon_small)

    # ---------- ①c 重跑 restool → 含 icon_small 的新 resources.index ----------
    work = os.path.join(ROOT, '_pkwork')
    if not os.path.isdir(work):
        os.makedirs(work)
    new_idx, new_resdir = rebuild_resources_index(cfg, work)
    old_idx_len = len([e for e in ents if e['name'] == 'resources.index'][0]['data'])
    for e in ents:
        if e['name'] == 'resources.index':
            e['data'] = new_idx
    print('①c resources.index → %d → %d B（已注册 icon_small）'
          % (old_idx_len, len(new_idx)))

    # ---------- ①d 按新 R.txt 重写 iconId / labelId ----------
    # ★★★ 2026-12-15 第四轮（图标仍是方块的最后一个根因）★★★
    #   源 HAP 是 gradle 带着 24 张帧图跑 restool 的，那时 ID 分配是：
    #       MEDIA_FRAME_000 = 0x1000003 ... MEDIA_ICON = 0x100001b
    #   config.json 里 abilities[0].iconId 被**写死**成 0x100001b。
    #   现在帧图已从 resources 体系剔除，icon 回到 0x1000003，
    #   而 iconId 还指着 0x100001b —— 那个 ID 在新 index 里根本不存在。
    #   桌面按 iconId 取图标 → 取不到 → 画出占位方块（用户看到的靛蓝/橘黄块）。
    #
    #   参考包规律（实测三个都符合）：
    #       我要敲木鱼  iconId=0x1000001 labelId=0x1000000   index 3 项
    #       腕上阅读器  iconId=0x100000c labelId=0x1000000   index 14 项
    #   即 iconId 必须是 index 里**真实存在的 media ID**，labelId 必须是
    #   真实存在的 string ID。过期 ID 一律视为坏包。
    rtxt = os.path.join(work, '_resout', 'R.txt')
    if not os.path.exists(rtxt):
        raise SystemExit('①d 找不到 R.txt，无法校正 iconId')
    idmap = {}
    for line in open(rtxt, encoding='utf-8', errors='replace'):
        parts = line.split()
        if len(parts) == 3:
            idmap['%s %s' % (parts[0], parts[1])] = int(parts[2], 16)
    icon_id = idmap.get('media icon')
    small_id = idmap.get('media icon_small')
    label_id = idmap.get('string app_name')
    if icon_id is None or label_id is None:
        raise SystemExit('①d R.txt 里没有 media icon / string app_name，拒绝继续')
    ab = (cfg['module'].get('abilities') or [{}])[0]
    old_icon_id = ab.get('iconId')
    old_label_id = ab.get('labelId')
    ab['iconId'] = icon_id
    ab['labelId'] = label_id
    cfg['module']['abilities'][0] = ab
    ce['data'] = json.dumps(cfg, ensure_ascii=False, indent=4).encode('utf-8')
    print('①d iconId     → %s → %s（按 R.txt 校正，旧值已不存在）'
          % (('0x%x' % old_icon_id) if old_icon_id else '无', '0x%x' % icon_id))
    print('   labelId    → %s → %s'
          % (('0x%x' % old_label_id) if old_label_id else '无', '0x%x' % label_id))
    if small_id is not None:
        print('   icon_small → 0x%x' % small_id)

    # ---------- ② 补 icon_small.png / .bin ----------
    added = []
    if 'icon_small.png' not in have:
        tmp = os.path.join(ROOT, '_icon_small.png')
        write_png(tmp, ICON_SMALL)
        ents.append({'name': 'icon_small.png', 'path': P_RES,
                     'data': open(tmp, 'rb').read()})
        added.append('icon_small.png')
    if 'icon_small.bin' not in have:
        tmp = os.path.join(ROOT, '_icon_small.bin')
        make_bin_icon(tmp, ICON_SMALL)
        ents.append({'name': 'icon_small.bin', 'path': P_RES,
                     'data': open(tmp, 'rb').read()})
        added.append('icon_small.bin')
    print('② icon_small   → %s' % (', '.join(added) or '已存在'))

    # ---------- ③ 补 *.bc 字节码（已编译但没进包）----------
    # ★★★ 2026-12-15 第十轮踩过的坑（务必保留这段检查）★★★
    #   这里只是**拷贝现成的 .bc**，不会重新编译。如果改完源码直接跑
    #   final_pack.py，包里装的还是上一次编译的旧字节码 ——
    #   现象是「改了 CSS/HML 但装上去毫无变化」，极难排查。
    #   所以先比对源码与 .bc 的 mtime，源码更新就拒绝继续。
    newer = []
    for _p in PAGES:
        _bc = os.path.join(BC_BUILD, 'pages', _p, '%s.bc' % _p)
        if not os.path.exists(_bc):
            continue
        _bcm = os.path.getmtime(_bc)
        _srcdir = os.path.join(ROOT, 'entry', 'src', 'main', 'js', 'default',
                               'pages', _p)
        if not os.path.isdir(_srcdir):
            continue
        for _f in os.listdir(_srcdir):
            if _f.split('.')[-1] not in ('hml', 'css', 'js'):
                continue
            if os.path.getmtime(os.path.join(_srcdir, _f)) > _bcm:
                newer.append('%s/%s' % (_p, _f))
    if newer:
        raise SystemExit(
            '③ 源码比字节码新，必须先重新编译！\n'
            '   已改动但未编译：%s\n'
            '   请先执行：python -X utf8 tools/build_lite.py\n'
            '   （否则包里装的是旧字节码，改了也看不到效果）'
            % ', '.join(newer))

    bc_added = []
    bc_jobs = [(os.path.join(BC_BUILD, 'app.bc'), 'app.bc', '/assets/js/default')]
    for p in PAGES:
        src = os.path.join(BC_BUILD, 'pages', p, '%s.bc' % p)
        bc_jobs.append((src, '%s.bc' % p, '/assets/js/default/pages/%s' % p))
    for src, nm, pth in bc_jobs:
        if nm in have:
            continue
        if not os.path.exists(src):
            print('   ⚠ 缺 %s（跳过）' % src)
            continue
        ents.append({'name': nm, 'path': pth, 'data': open(src, 'rb').read()})
        bc_added.append(nm)
    print('③ 字节码       → %s' % (', '.join(bc_added) or '已存在'))

    # ---------- ③b 用最新构建产物覆盖包内旧 .js ----------
    # ★★★ 2026-12-15 黑屏的最后一个坑 ★★★
    #   源 HAP 是 gradle assembleDebug 产出的，里面的 pages/index/index.js 等
    #   是**当时那版源码**的产物。后来我改了 common/frames/manifest.js（把
    #   $r('app.media.xxx') 换成 '/common/frames/xxx.jpg'），但 gradle 没重跑，
    #   于是包里的 index.js 仍是旧版 —— 里面内嵌着 24 次 $r('app.media.frame_xxx')。
    #   ★ 这些字面量不在 .bc 里（.bc 已干净），而在 .js 里，所以之前的
    #     "$r = 0" 校验只查 .bc 时看不出来，一查整包就冒出 50 次。
    #   修法：把 tools/_litebuild/build 下的 .js 按同名覆盖进包。
    #   参考包本身也保留了 .js（阅读器 80 条目里有 app.js / 各页面 .js），
    #   所以不是删而是**换成最新**。
    js_refreshed = []
    js_jobs = [(os.path.join(BC_BUILD, 'app.js'), 'app.js', '/assets/js/default')]
    for p in PAGES:
        js_jobs.append((os.path.join(BC_BUILD, 'pages', p, '%s.js' % p),
                        '%s.js' % p, '/assets/js/default/pages/%s' % p))
    for src, nm, pth in js_jobs:
        if not os.path.exists(src):
            continue
        data = open(src, 'rb').read()
        tgt = [e for e in ents if e['name'] == nm and e['path'] == pth]
        if tgt:
            if tgt[0]['data'] != data:
                tgt[0]['data'] = data
                js_refreshed.append(nm + '(覆盖)')
        else:
            ents.append({'name': nm, 'path': pth, 'data': data})
            js_refreshed.append(nm + '(新增)')
    print('③b JS 刷新      → %s' % (', '.join(js_refreshed) or '无变化'))

    # ---------- ③c 剔除 config.json 里已不存在的页面残留 ----------
    # ★ 源 HAP 是 gradle 按当时的 config.json 打的，里面带着所有页面的
    #   旧 .js/.bc。若某些页面已从 PAGES 去掉（如诊断包只留 index），
    #   这些残留会原样留在包内：既不被加载，又带着旧源码的未展开资源宏
    #   字面量，让终检误报，还白占体积。
    keep_pages = set(PAGES)
    dropped_pages = []
    kept = []
    for e in ents:
        m = re.match(r'^/assets/js/default/pages/([^/]+)/?$', e['path'])
        if m and m.group(1) not in keep_pages:
            dropped_pages.append('%s/%s' % (m.group(1), e['name']))
            continue
        kept.append(e)
    ents = kept
    if dropped_pages:
        print('③c 页面残留     → 剔除 %d 个' % len(dropped_pages))

    # ---------- ③d 强制 manifest.json 与 config.json 的 pages 一致 ----------
    # ★★★ 2026-12-15 黑屏的真坑之一 ★★★
    #   manifest.json 是设备启动时读的**入口表**，config.json 是安装时读的
    #   模块描述。两者必须完全对齐 —— 三个可安装参考包实测都对齐：
    #       腕上阅读器  manifest 19 页 / config 19 页
    #       我要敲木鱼  manifest  7 页 / config  7 页
    #       西窗烛      manifest 14 页 / config 14 页
    #   而源 HAP 的 manifest.json 写死的是 gradle 构建那一刻的页面集合，
    #   只要后来改过页面，它就指向一批不存在/不匹配的页面 → 入口解析失败
    #   → 黑屏。★ final_pack.py 之前**完全没有处理 manifest.json**。
    mf_ent = [e for e in ents if e['name'] == 'manifest.json']
    if not mf_ent:
        raise SystemExit('③d 包里没有 manifest.json，拒绝继续')
    mf = json.loads(mf_ent[0]['data'].decode('utf-8', 'replace'))
    old_mf_pages = mf.get('pages') or []
    mf['pages'] = list(want_pages)
    mf['appID'] = BUNDLE
    mf['versionName'] = cfg['app']['version']['name']
    mf['versionCode'] = cfg['app']['version']['code']
    mf['minPlatformVersion'] = TARGET_API
    mf['deviceType'] = cfg['module']['deviceType']
    mf_ent[0]['data'] = json.dumps(mf, ensure_ascii=False,
                                   indent=4).encode('utf-8')
    print('③d manifest.json → pages %d → %d 个（与 config 对齐）%s'
          % (len(old_mf_pages), len(want_pages),
             '  ★原来不一致 → 会黑屏' if old_mf_pages != want_pages else ''))

    # ---------- ③e preview_css.json 同步裁剪 ----------
    # ★ preview_css.json 是 ace-loader 的样式登记表（只给预览器用，
    #   设备不读）。它同样从源 HAP 继承，里面列着已删页面的绝对路径。
    #   参考包：腕上阅读器有、敲木鱼/西窗烛没有。留着已删页面只会误导排查。
    pc = [e for e in ents if e['name'] == 'preview_css.json']
    if pc:
        try:
            pj = json.loads(pc[0]['data'].decode('utf-8', 'replace'))
            ent_map = pj.get('entry') or {}
            new_map = {}
            for k, v in ent_map.items():
                norm = k.replace('\\', '/')
                if any(norm.endswith(p + '.css') for p in want_pages):
                    new_map[k] = v
            if new_map:
                pj['entry'] = new_map
                pc[0]['data'] = json.dumps(pj, ensure_ascii=False,
                                           indent=2).encode('utf-8')
                print('③e preview_css  → 登记项 %d → %d 个'
                      % (len(ent_map), len(new_map)))
        except Exception as ex:
            print('③e preview_css  → 跳过（%s）' % ex)

    # ---------- ④ 补 image_convert_result.txt ----------
    if 'image_convert_result.txt' not in have:
        ents.append({'name': 'image_convert_result.txt',
                     'path': '/assets/js/default',
                     'data': b'{exitCode:0}'})
        print('④ image_convert_result.txt → 已补')
    else:
        print('④ image_convert_result.txt → 已存在')

    # ---------- ⑤ 补 pack.info（放在最前，与参考包一致）----------
    ents = [e for e in ents if e['name'] != 'pack.info']
    # 参考包顺序有两种：pack.info 在 config.json 前（敲木鱼/西窗烛）或在后（阅读器）
    ins = 0 if ents[0]['name'] == 'config.json' else 0
    ents.insert(ins, {'name': 'pack.info', 'path': '',
                      'data': make_pack_info(ents)})
    print('⑤ pack.info    → 已生成 %d B（放在最前）'
          % len(ents[ins]['data']))

    # ---------- ⑤a 图标尺寸归一（修「桌面图标橘黄方块」）----------
    # ★ 2026-12-15 实测：装表成功但桌面图标是橘黄色占位方块。
    #   逐字节对比四个包的 icon.bin 头部（00 01 00 00 + u16 LE w + u16 LE h）：
    #       西窗烛      72 00 72 00 → 114x114
    #       腕上阅读器  72 00 72 00 → 114x114
    #       我要敲木鱼  d8 00 d8 00 → 216x216
    #     ★我们       00 01 00 01 → 256x256   ← 超出显示上限
    #   设备画不出超限位图 → 退回系统占位色（橘黄方块）。
    #   注意 icon.png 也必须同步改尺寸：restool 能从 png 生成 bin，
    #   但包里的 bin 是我们自己写的，两者必须一致，否则整包资源校验可疑。
    icon_fixed = []
    for e in ents:
        if e['name'] == 'icon.png':
            tmp = os.path.join(ROOT, '_icon_main.png')
            write_png(tmp, ICON_MAIN)
            e['data'] = open(tmp, 'rb').read()
            icon_fixed.append('icon.png')
        elif e['name'] == 'icon.bin':
            tmp = os.path.join(ROOT, '_icon_main.bin')
            make_bin_icon(tmp, ICON_MAIN)
            e['data'] = open(tmp, 'rb').read()
            icon_fixed.append('icon.bin')
        elif e['name'] == 'icon_small.png':
            tmp = os.path.join(ROOT, '_icon_small.png')
            write_png(tmp, ICON_SMALL)
            e['data'] = open(tmp, 'rb').read()
            icon_fixed.append('icon_small.png')
        elif e['name'] == 'icon_small.bin':
            tmp = os.path.join(ROOT, '_icon_small.bin')
            make_bin_icon(tmp, ICON_SMALL)
            e['data'] = open(tmp, 'rb').read()
            icon_fixed.append('icon_small.bin')
    print('⑤a 图标归一    → %s（一律圆形+四角透明）'
          % (', '.join(icon_fixed) or '未命中'))
    hit = [e for e in ents if e['name'] == 'icon.bin']
    if not hit:
        raise SystemExit('⑤a 没找到 icon.bin，拒绝继续')
    # ★ 供终检使用：把四个图标条目的最终字节挂到全局
    global _ICON_ENTS
    _ICON_ENTS = [e for e in ents
                  if e['name'] in ('icon.png', 'icon.bin',
                                   'icon_small.png', 'icon_small.bin')]

    # ---------- ⑤a2 帧图补一份到 JS 侧路径（修黑屏的最后一环）----------
    # ★★★ 2026-12-15 黑屏真根因的完整链条 ★★★
    #   ① ace-loader 缺 lib/resource-reference-script.js →
    #      $r('app.media.xxx') 不被编译期展开，原样留在 .bc →
    #      运行时 $r 未定义 → manifest.js 模块顶层抛异常 →
    #      pages/index/index 模块加载失败 → **整套页面不渲染（黑屏）**
    #      修复：manifest.js 改用路径字符串。
    #   ② 但路径字符串要能被解析，文件必须放在该路径下。
    #      参考包实测（我要敲木鱼）：
    #          HML 里写          src: "/common/images/icon_set.png"
    #          包内条目 path =   /assets/js/default/common/images
    #      即 **路径 = /assets/js/default + HML 里的路径**，且 png 与 bin
    #      成对放在同一个 path 下（background.png 58483 + background.bin 868632）。
    #      我们的帧图原来只在 /assets/entry/resources/base/media（restool 体系），
    #      与 HML 的 /common/frames/ 对不上 → 图仍取不到。
    #   所以这里补一份到 /assets/js/default/common/frames/，png/jpg 与 bin 成对。
    #
    # ★★★ 2026-12-16 定案（修「一直处于安装中，完成不了」）★★★
    #   上一版这里给每帧同时补了 .jpg 和 .bin（for suffix in ('.jpg','.png','.bin')）。
    #   实测这 24 个 .bin 合计 **7.59 MB**，而对应的 .jpg 只有 0.41 MB，
    #   同一张图 .bin 比 .jpg 大 18 倍 —— 而且 **HML 从来只引用 .jpg**：
    #       manifest.js  FRAMES = ['/common/frames/frame_000.jpg', ...]
    #       player.js    curSrc = this._frames[next]   → 直接喂给 <image src>
    #   全工程 grep '\.bin' 在 js/hml 里零命中。
    #   → 这 7.59 MB 是纯冗余。手表安装前要在内存里解开整个内层再校验，
    #     内层 8.40 MB 时就会一直转圈不结束（reference：腕上阅读器内层 1.29 MB）。
    #   去掉 .bin 后内层降到约 0.81 MB。
    P_JSMEDIA = '/assets/js/default/common/frames'
    # ★★★ v40：帧必须是「PNG + .bin 成对」，与参考包 image 形态一致 ★★★
    #   诊断包 v39 实测 I9(静态src)/I10(动态src) 都无图像，
    #   而参考包 assets/js/default/common/res/img/ 下每张被 src 引用的 png
    #   都配有同名 .bin（8B 头 + BGRA 像素），Lite 设备实际读 .bin。
    #   历史踩坑是 288×288 的 .bin 共 7.59MB 卡安装；
    #   现在帧缩到 128×128，24 个 .bin 仅 1.50MB，成对补齐才显示得出画面。
    #   源 HAP 是 gradle 按历史源码打的，里面只有 .jpg，
    #   所以这里直接从**源码 resources 目录**读新生成的 .png/.bin 覆盖。
    src_media = os.path.join(SRC_RES, 'base', 'media')
    frame_ids = sorted(set(re.findall(r'frame_(\d+)',
                        open(os.path.join(ROOT, 'entry', 'src', 'main', 'js',
                             'default', 'common', 'frames', 'manifest.js'),
                             encoding='utf-8').read())))
    for e in list(ents):
        if e['path'] == P_JSMEDIA and re.match(r'^frame_\d+\.', e['name']):
            ents.remove(e)          # 丢掉 gradle 产物里的旧 jpg 帧
    extra = []
    for fid in frame_ids:
        for suffix in ('.png', '.bin'):
            nm = 'frame_' + fid + suffix
            fp = os.path.join(src_media, nm)
            if not os.path.exists(fp):
                raise SystemExit('⑤a2 缺帧文件 %s，请先跑 _gen_frames_png_bin.py' % fp)
            with open(fp, 'rb') as fh:
                extra.append({'name': nm, 'path': P_JSMEDIA, 'data': fh.read()})
    ents.extend(extra)
    print('⑤a2 JS 侧帧图  → %d 帧 PNG+BIN 成对共 %d 个到 %s'
          % (len(frame_ids), len(extra), P_JSMEDIA))

    # ---------- ⑤b 裁剪帧图冗余（修「安装卡 3 分钟」）----------
    # ★ 2026-12-15 实测：设备提示「开始安装」后转圈 3 分钟以上不结束。
    #
    # ★★★ 2026-12-15 第三轮定案（修「一直安装中，没有执行结果」）★★★
    #   根因是**帧图在包里存在两份**：
    #       /assets/entry/resources/base/media/frame_*.{jpg,bin}   8.00 MB
    #       /assets/js/default/common/frames/frame_*.{jpg,bin}      8.00 MB
    #   内层合计 16.39 MB。手表要先在内存里解开整个内层才装，16 MB 直接卡死。
    #   而参考包（三个都实测）resources/base/media 里**只有 4 个图标条目**，
    #   帧图全在 JS 侧、走 /common/... 路径访问 —— 因为 manifest.js 已经
    #   改成路径字符串（见 ⑤a2），**resources 侧那份根本没有任何代码引用**。
    #   所以这里把 resources 侧的帧图整组删掉，只留 JS 侧。
    #   ★ 同时解决另一个隐患：帧图曾让 restool 把 MEDIA_FRAME_000 抢到
    #     0x1000003，把 icon 挤到 0x100001b，而 config 的 labelId 恰是
    #     0x1000002（落在 frame 上）→ 桌面取应用名取到一张 JPG。
    dropped = []
    kept = []
    for e in ents:
        nm = e['name']
        if not re.match(r'^frame_\d+\.(jpg|png|bin|jpg\.bin)$', nm):
            kept.append(e)
            continue
        # JS 侧那份保留，resources 侧那份丢弃
        if e['path'] == P_JSMEDIA:
            kept.append(e)
        else:
            dropped.append(e)
    dsz = sum(len(e['data']) for e in dropped)
    ents = kept
    print('⑤b 帧图裁剪    → 剔除 resources 侧帧图 %d 个 (%d B = %.2f MB)，剩 %d 条目'
          % (len(dropped), dsz, dsz / 2 ** 20, len(ents)))
    if not dropped:
        raise SystemExit('⑤b 没剔到 resources 侧帧图 —— 说明帧图根本没进包，检查 ⑤a2')
    # ★ v40：JS 侧每帧必须 png 与 bin 成对，数量与 manifest 一致
    fpng = [e for e in ents if re.match(r'^frame_\d+\.png$', e['name'])
            and e['path'] == P_JSMEDIA]
    fbin = [e for e in ents if re.match(r'^frame_\d+\.bin$', e['name'])
            and e['path'] == P_JSMEDIA]
    want = manifest_frame_count()
    if len(fpng) != want or len(fbin) != want:
        raise SystemExit('⑤b JS 侧帧 png=%d bin=%d，manifest=%d，未成对'
                         % (len(fpng), len(fbin), want))
    print('⑤b 帧成对校验  → png %d / bin %d，与 manifest %d 帧一致'
          % (len(fpng), len(fbin), want))

    # ---------- ⑤c 帧图量化（历史遗留，现在已无 .bin 可量化，保留空转）----------
    # ★ 2026-12-16：以前这里对 JS 侧 frame_*.bin 做 32 级量化压体积。
    #   现在帧图只留 .jpg、不再生成 .bin，故此步自然空转。
    #   保留代码是为了以后若重新引入 .bin 时有据可循。

    # ---------- 重建归档 + 自证 ----------
    rebuilt = build(head, ents)
    h2, e2 = parse(rebuilt)
    assert h2 == head, '归档头变了'
    assert len(e2) == len(ents), '条目数变了'
    for a, b in zip(ents, e2):
        assert a['name'] == b['name'] and a['path'] == b['path'], \
            '条目顺序/路径不一致: %s' % a['name']
    print('\n重建 %d → %d B，条目 %d → %d，重解析自证 ✓'
          % (len(raw), len(rebuilt), len(have), len(e2)))

    bin_plain = os.path.join(ROOT, '_final_plain.bin')
    open(bin_plain, 'wb').write(rebuilt)

    # ---------- ⑥ 内层签名（v2：profile 带 PKCS#7）----------
    # ★ 2026-12-15 定案：装表能过的是 **v2 形态**（magic 0200）。
    #   debug 证书场景下，p7b 里那张 CN=HOS Profile Management Debug
    #   （serial 232C2C29A41D1959）是**专门用来签 profile 本身**的；
    #   -profileSigned 0 等于把它扔掉、只塞一段无签名明文 JSON，
    #   设备判定「配置文件未签名」→ 31.签名验证失败。
    #   -profileSigned 1 + 传 p7b 原件 → magic 0200，装表通过。
    reorder_cert(CER_RAW, CER)          # ★ 证书链必须去自签根，否则报 31
    bin_signed = os.path.join(ROOT, '_final_signed.bin')
    if os.path.exists(bin_signed):
        os.remove(bin_signed)
    args = ['java', '-jar', SIGN, 'sign', '-mode', 'binlocaljks',
            '-privatekey', ALIAS, '-keystore', P12,
            '-keystorepasswd', PW, '-keyaliaspasswd', PW,
            '-certpath', CER, '-profile', P7B,
            '-signAlg', 'SHA256withECDSA', '-profileSigned', '1',
            '-inputFile', bin_plain, '-outputFile', bin_signed]
    r = subprocess.run(args, capture_output=True, text=True, errors='replace')
    if r.returncode != 0 or not os.path.exists(bin_signed):
        for ln in (r.stdout or '').splitlines() + (r.stderr or '').splitlines():
            if any(w in ln for w in ('rror', 'xception', 'Caused')):
                print('   ', ln[:170])
        raise SystemExit('⑥ 内层签名失败')
    sdata = open(bin_signed, 'rb').read()
    add = sdata[len(rebuilt):]
    magic = add[:2].hex()
    json_off = add.find(b'{"version-name')
    print('⑥ 内层签名     → 追加 %d B, magic=%s, jsonOff=%d（v2 形态）'
          % (len(add), magic, json_off))
    if magic != '0200':
        raise SystemExit('签名块不是 v2 形态（magic=%s）' % magic)
    verify_cert_block(bin_signed, bin_plain)      # ★ 守门员：含根/sid 错位就中止

    # ---------- ⑦ Deflate 打包，不加外层签名块 ----------
    if os.path.exists(OUT):
        os.remove(OUT)
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zo:
        zi = zipfile.ZipInfo(os.path.basename(i0.filename),
                             date_time=(2026, 12, 15, 3, 40, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o600 << 16
        zi.create_system = 0
        zo.writestr(zi, sdata)
    print('⑦ 打包         → %s  %d B (%.2f MB)'
          % (OUT, os.path.getsize(OUT), os.path.getsize(OUT) / 2 ** 20))

    # ---------- ⑧ 终检 ----------
    import hashlib
    from pack_hap import _bin_entries
    zz = zipfile.ZipFile(OUT)
    ii = zz.infolist()[0]
    body = zz.read(ii.filename)
    sst = _strip_bin_signature(body)
    add2 = body[len(sst):]
    ee = _bin_entries(sst)
    nm = [e[0] for e in ee]
    cc = json.loads([sst[o:o + sz].decode('utf-8')
                     for n_, p_, sz, o in ee if n_ == 'config.json'][0])

    # ★ index 声明的原始资源名是否都真在包里（黑屏/图标橘黄的根因守门员）
    idx_blob = [sst[o:o + sz] for n_, p_, sz, o in ee if n_ == 'resources.index'][0]
    declared = set(x.decode() for x in
                   re.findall(rb'entry/resources/base/media/([A-Za-z0-9_.]+)', idx_blob))
    present = set(nm)
    missing_media = sorted(d for d in declared if d not in present)

    # ★ manifest 与 config 的 pages 对齐检查（黑屏的结构性守门员）
    _cfg_pages = cc['module']['js'][0]['pages']
    _mf_pages = json.loads(
        [sst[o:o + sz].decode('utf-8', 'replace')
         for n_, p_, sz, o in ee if n_ == 'manifest.json'][0])['pages']

    # ★ iconId / labelId 必须落在 index 的 IDSS 表里（图标方块的结构性守门员）
    def _idx_ids(blob):
        _p = blob.find(b'IDSS')
        if _p < 0:
            return []
        try:
            _c = struct.unpack('<I', blob[_p + 4:_p + 8])[0]
        except Exception:
            return []
        _r = []
        for _i in range(_c):
            _o = _p + 8 + _i * 8
            if _o + 8 > len(blob):
                break
            _r.append(struct.unpack('<II', blob[_o:_o + 8])[0])
        return _r

    _ids = set(_idx_ids(idx_blob))
    _ab = (cc['module'].get('abilities') or [{}])[0]
    _iid = _ab.get('iconId')
    _lid = _ab.get('labelId')
    _ICON_ID_OK = (_iid in _ids) and (_lid in _ids)
    print('\n  · iconId=0x%x labelId=0x%x，index 共 %d 个 ID'
          % (_iid or 0, _lid or 0, len(_ids)))

    # ★ text 节点尺寸守门员：Lite 上 text 没有显式 width/height 会被折叠成 0，
    #   字画不出来但父容器灰底照常渲染 —— 用户看到的就是「灰色按钮，没有字」。
    def _scan_obj(s_, i_):
        _d = 0
        _q = None
        _k = i_
        while _k < len(s_):
            _c = s_[_k]
            if _q:
                if _c == '\\':
                    _k += 2
                    continue
                if _c == _q:
                    _q = None
            elif _c in '"\'`':
                _q = _c
            elif _c == '{':
                _d += 1
            elif _c == '}':
                _d -= 1
                if _d == 0:
                    return _k
            _k += 1
        return len(s_) - 1

    def _scan_par(s_, i_):
        _d = 0
        _q = None
        _k = i_
        while _k < len(s_):
            _c = s_[_k]
            if _q:
                if _c == '\\':
                    _k += 2
                    continue
                if _c == _q:
                    _q = None
            elif _c in '"\'`':
                _q = _c
            elif _c == '(':
                _d += 1
            elif _c == ')':
                _d -= 1
                if _d == 0:
                    return _k
            _k += 1
        return len(s_) - 1

    # ★★★ 组件守门员（2026-12-16 第十一轮重写，推翻第九轮的结论）★★★
    #
    #   第九轮曾断言「text 在 Lite 上不能出字，必须全用 input」。**那是错的。**
    #   反证（两条，都在本机实测过）：
    #     ① 参考包 腕上阅读器 readzh.js 用 **101 个 text** 渲染整页正文；
    #        books.js 的列表项、vip/see/set 等页也全是 text。
    #        样式 txt:{height:"92%",width:"79.5%",fontSize:30,color:15395546}
    #     ② tools/_hml_text_probe*.js 用真实 ace-loader 解析器逐条验证：
    #          <text class="a">文字</text>            → log 0  ✓
    #          <text class="a">{{x}}</text>           → log 0  ✓
    #          <text class="a">{{a}} 帧 · {{b}} fps</text> → log 0  ✓
    #          <text class="a" value="文字"></text>    → log 1 WARNING  ✗
    #          <text class="a" value="文字" />         → log 2 条（含 ERROR）✗
    #        且文本内容写法编译出的就是 attrs.value —— 与参考包产物一模一样。
    #
    #   → 真正的守门点不是「禁用 text」，而是：
    #       a) HML 编译产生的 log 必须为 0（否则整页模板被换成 return {}）；
    #       b) 每个 text / input 节点都必须带 value（否则画出来是空的）。
    #     a) 由 tools/_hml_lint.js 在编译前把关，这里查包内产物兜底。
    _text_nodes = 0
    _text_noval = []
    _input_nodes = 0
    _input_noval = []

    def _node_cls(_node):
        _c_ = []
        for _m2 in re.finditer(
                r"""staticClass['"]?\s*:\s*\[([^\]]*)\]""", _node):
            _c_ += re.findall(r'["\']([^"\']+)["\']', _m2.group(1))
        return '+'.join(_c_) or '-'

    for _e in ents:
        if not (_e['name'].endswith('.js') and 'pages' in _e['path']):
            continue
        _d = _e['data'].decode('utf-8', 'replace')
        for _tag, _lst, _bad in (('text', None, _text_noval),
                                 ('input', None, _input_noval)):
            for _m in re.finditer(r'_c\(\s*["\']%s["\']' % _tag, _d):
                _p = _d.find('(', _m.start())
                _node = _d[_m.start():_scan_par(_d, _p) + 1]
                if _tag == 'text':
                    _text_nodes += 1
                else:
                    _input_nodes += 1
                if "'value'" not in _node and '"value"' not in _node:
                    _bad.append('%s: %s' % (_e['name'], _node_cls(_node)))

    _COMP_OK = (_text_noval == [] and _input_noval == [])
    print('  · text 节点 %d 个、input 节点 %d 个、缺 value 各 %d / %d 个'
          % (_text_nodes, _input_nodes, len(_text_noval), len(_input_noval)))
    for _x in _text_noval[:6]:
        print('      ✗ text 无 value：%s' % _x)
    for _x in _input_noval[:6]:
        print('      ✗ input 无 value：%s' % _x)

    checks = [
        ('单条目 .bin', len(zz.infolist()) == 1),
        ('Deflate comp=8', ii.compress_type == 8),
        ('签名块 v2', add2[:2] == b'\x02\x00'),
        ('profile 内嵌 PKCS#7', add2.find(b'{"version-name') > 16),
        ('无外层 Sig Block', body.rfind(b'HAP Sig Block 42') < 0),
        ('有 pack.info', 'pack.info' in nm),
        ('有 icon_small.png', 'icon_small.png' in nm),
        ('有 icon_small.bin', 'icon_small.bin' in nm),
        ('有 app.bc', 'app.bc' in nm),
        ('有页面 .bc', all('%s.bc' % p in nm for p in PAGES)),
        ('有 image_convert', 'image_convert_result.txt' in nm),
        ('index 注册 icon_small', b'icon_small' in
         [sst[o:o + sz] for n_, p_, sz, o in ee if n_ == 'resources.index'][0]),
        ('deviceConfig 空', cc['deviceConfig'] == {}),
        ('有 distroFilter', 'distroFilter' in cc['module']),
        ('target=6', cc['app']['apiVersion']['target'] == 6),
        ('pack.info 可解析', json.loads(
            [sst[o:o + sz].decode('utf-8')
             for n_, p_, sz, o in ee if n_ == 'pack.info'][0])['summary']
         ['app']['bundleName'] == BUNDLE),
        ('证书链无自签根', not cert_has_root(OUT)),
        ('无 .jpg.bin 副本', not any(n.endswith('.jpg.bin') for n in nm)),
        # ★★★ 帧图必须只有 JS 侧一份（2026-12-15 第三轮，修「安装卡死」）★★★
        #   resources 侧那份没有任何代码引用，纯占 8 MB 未压缩位图。
        #   两份合计 16 MB 内层 → 手表解压即卡死，表现为「一直安装中没有结果」。
        ('resources 侧无帧图', not [1 for nm_, p_, sz_, o_ in ee
                                if re.match(r'^frame_\d+\.', nm_) and p_ == P_RES]),
        # ★★★ v40 定案：帧必须 PNG + .bin 成对 ★★★
        #   诊断包 I9/I10 都无图 → 参考包每张 src 引用的 png 都配 .bin，
        #   Lite 设备读 .bin 像素。历史 7.59MB bin 卡安装是因为 288×288 太大，
        #   现在 128×128 共 1.50MB，成对补齐才显示画面。
        ('JS 侧帧 png 齐全', len([1 for nm_, p_, sz_, o_ in ee
                              if re.match(r'^frame_\d+\.png$', nm_)
                              and p_ == '/assets/js/default/common/frames'])
         == manifest_frame_count()),
        ('JS 侧帧 bin 成对', len([1 for nm_, p_, sz_, o_ in ee
                              if re.match(r'^frame_\d+\.bin$', nm_)
                              and p_ == '/assets/js/default/common/frames'])
         == manifest_frame_count()),
        ('JS 侧无旧 jpg 帧', not [1 for nm_, p_, sz_, o_ in ee
                              if re.match(r'^frame_\d+\.jpg$', nm_)
                              and p_ == '/assets/js/default/common/frames']),
        # ★ 内层体积守门员：手表要先解压整个内层才装，太大就卡死。
        #   参考包内层实测：腕上阅读器 1.29 MB、我要敲木鱼 8.03 MB。
        #   ★ 2026-12-16 收紧到 3 MB —— 8.03 MB 的敲木鱼能装但很慢，
        #     我们在 8.40 MB 时直接卡在「安装中」。去掉冗余 bin 后约 0.81 MB。
        ('内层 < 3MB（解压预算）', len(sst) < 3 * 2 ** 20),
        # ★★ 黑屏/图标橘黄的守门员：index 声明的每个原始资源名都必须真在包里
        ('index 声明全部落地', not missing_media),
        # ★ media 条目数必须 <=4（只有图标），参考包三个都如此
        ('index media <=4（只有图标）',
         len([1 for x in re.findall(rb'resources/base/media/[A-Za-z0-9_.]+', idx_blob)]) <= 4),
        # ★★★ 黑屏最直接的症状指标：整包不许有未展开的 $r( / app.media
        #   参考包（敲木鱼/腕上阅读器/西窗烛）整包都是 0 次。
        #   本项目 ace-loader 缺 resource-reference-script.js，$r 不会被展开，
        #   留在包里就是运行时 ReferenceError → 模块加载失败 → 黑屏。
        ('无未展开 $r(', b'$r(' not in sst),
        ('无 app.media 字面量', b'app.media' not in sst),
        # ★★★ 黑屏的结构性守门员（2026-12-15 新增）★★★
        #   manifest.json 与 config.json 的 pages 必须逐字一致（顺序也管）。
        #   三个可安装参考包实测都一致；不一致 = 设备按入口表去找不存在的
        #   页面 → 入口解析失败 → 黑屏。这条比任何代码层检查都靠前。
        ('manifest/config pages 一致', _mf_pages == _cfg_pages),
        ('pages 与源码声明一致', _cfg_pages == want_pages),
        # 包里不许有 PAGES 之外的页面产物（残留会带着旧源码字面量）
        ('无已删页面残留', not dropped_pages),
        # ★★★ 图标守门员（2026-12-15 第二轮，修「靛蓝色方块」）★★★
        #   参考包三个 icon.png 的四角 alpha 全是 0、约 20% 像素透明；
        #   我们原来是整块不透明深蓝 → 桌面显示成实心靛蓝方块。
        #   ★ icon.png / icon.bin / icon_small.png / icon_small.bin 必须同源，
        #     以前 .png 与 .bin 各画一套，桌面读到的就是错的那份。
        ('icon.png 四角透明', _icon_corner_alpha('icon.png') == 0),
        ('icon_small.png 四角透明', _icon_corner_alpha('icon_small.png') == 0),
        ('icon.bin 四角透明', _iconbin_corner_alpha('icon.bin') == 0),
        ('icon.bin 与 icon.png 同源', _icon_same_source()),
        # ★★★ iconId 必须能在 index 里查到（2026-12-15 第四轮定案）★★★
        #   这是「图标仍是方块」的最后一环。源 HAP 带 24 张帧图时 restool 分配
        #   MEDIA_ICON = 0x100001b，config.json 的 iconId 就写死成 0x100001b。
        #   帧图从 resources 体系剔除后 icon 回到 0x1000003，iconId 却还指着
        #   0x100001b —— 新 index 里没有这个 ID，取不到就画占位方块。
        #   参考包规律：iconId/labelId 都是 index 里真实存在的 ID。
        ('iconId 在 index 中可查', _ICON_ID_OK),
        # ★★★ 路由写法守门员（2026-12-15 第二轮，修「点击菜单没反应」）★★★
        #   三个参考包 46 处 router uri，只有 1 处带前导斜杠（且不在 push/replace
        #   里，是启动页写法）。push/replace 一律写 'pages/xxx/xxx'。
        #   我们原来写 '/pages/xxx/xxx' → 路由表匹配不上 → 点击毫无反应。
        ('路由无前导斜杠', not re.search(rb"uri[\"']?\s*[:=]\s*[\"']/pages/", sst)),
        ('HAP < 3MB（安装预算）', os.path.getsize(OUT) < 3 * 2 ** 20),
        # ★★★ 文字渲染守门员（2026-12-16 第十一轮，推翻第九轮的错误结论）★★★
        #   第九轮写的是「包内已无 text 组件 / 文字由 input 渲染」——
        #   那两条基于「text 在 Lite 上不能出字」的错误判断，已由两条实测推翻：
        #     ① 参考包腕上阅读器 readzh.js 用 101 个 text 渲染整页正文；
        #     ② tools/_hml_lint.js + _hml_text_probe*.js 实测：
        #        <text>文字</text> / <text>{{x}}</text> 的 log 都是 0，
        #        编译产物就是 attrs.value，与参考包完全一致。
        #   真正会导致「有形状没文字」的是下面两条：
        #     a) HML 产生任何一条 log → template.js 把整页模板换成 return {}；
        #     b) 节点没有 value → 渲染出来是空的。
        ('text/input 都带 value', _text_noval == [] and _input_noval == []),
        ('页面确实有文字节点', _text_nodes + _input_nodes > 0),
        # HML 侧 log 必须为 0 —— 这是整页空白的唯一真因，编译前由
        # tools/_hml_lint.js 把关，这里再查一次包内 `.js` 里有没有空模板残留。
        ('包内无空模板 return {}',
         not re.search(rb'function\s*\(\s*\)\s*\{\s*return\s*\{\s*\}\s*\}', sst)),
    ]
    print('\n--- 终检 ---')
    for name, ok in checks:
        print('  %s %s' % ('✓' if ok else '✗', name))
    if missing_media:
        print('\n  ✗ index 声明了但包里缺失 %d 个:' % len(missing_media))
        for m in missing_media[:28]:
            print('     ', m)
    print('\n  md5  :', hashlib.md5(open(OUT, 'rb').read()).hexdigest())
    print('  条目 :', len(ee))
    if not all(ok for _, ok in checks):
        raise SystemExit('终检未通过')


if __name__ == '__main__':
    main()
