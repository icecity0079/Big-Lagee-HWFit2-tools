#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 tools/_litebuild/build/ 的字节码产物打成可安装的 HAP（并可选签名）。

这是 build_lite.py 的下半段。build_lite.py 只管「源码 → .bc」，
本脚本管「.bc + 资源 → resources.index → .hap → 签名」。

用法：
    # 1) 先编字节码（如果还没编）
    python -X utf8 tools/build_lite.py

    # 2) 打包（产出 tools/_hapstage/fit2media-unsigned.hap）
    python -X utf8 tools/pack_hap.py

    # 3) 有 cer + p7b 之后签名
    python -X utf8 tools/pack_hap.py --sign \
        --cer signing/fit2media.cer \
        --profile signing/fit2media.p7b

    # 只体检环境，不打包
    python -X utf8 tools/pack_hap.py --check

★ SDK 位置：脚本读 local.properties 的 sdk.dir；也可以用 --sdk 指定。

★★ 两个踩过的坑（改了会直接打不出包）★★
1. restool 的 -i 要传「包含 resources 子目录的工程根」，不是 resources 本身。
   传 resources 会报 `ref:'$string:app_name' don't be defined`，
   看起来像资源没定义，实际是它没找到 resources/element/ 下的 json。
2. restool 会按扩展名解析图片。把 jpg 改名成 icon.png 会失败
   （PNG 解析器读到 ffd8ffe0 直接报错）→ 用 tools/make_icon.py 生成真 PNG。
"""

import glob
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'tools', '_litebuild', 'build')
STAGE = os.path.join(ROOT, 'tools', '_hapstage')
SIGNING = os.path.join(ROOT, 'signing')

BUNDLE = 'huawei.fit2.Big_Lagee'
PAGES = ['index', 'reader', 'player', 'import']
JRRY = b'JRRY'


def log(msg):
    print(msg)


def die(msg, code=1):
    print('[X] ' + msg)
    sys.exit(code)


def read_sdk_dir():
    """从 local.properties 读 sdk.dir；读不到就用 --sdk。"""
    for i, a in enumerate(sys.argv):
        if a == '--sdk' and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    lp = os.path.join(ROOT, 'local.properties')
    if os.path.exists(lp):
        with io.open(lp, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line.startswith('sdk.dir='):
                    v = line.split('=', 1)[1].strip()
                    # properties 里反斜杠是转义符，需要还原
                    return v.replace('\\\\', '\\').replace('\\:', ':')
    return ''


def find_sdk_tools(sdk):
    """在 SDK 根下定位 restool / 打包工具 / 签名工具。"""
    paths = {
        'restool': None,
        'packing': None,
        'signing': None,
    }
    if not sdk or not os.path.isdir(sdk):
        return paths

    # ★ 关键：不要用 os.path.join(sdk, '*/java/...')
    #   Windows 下 join 会在 '*' 前拼反斜杠，得到的模式含混合分隔符，glob 直接失效
    #   （实测返回 []）。统一改成 sdk + '/' + 正斜杠模式。
    base = sdk.rstrip('\\/').replace('\\', '/')

    # restool：API 7/8 在 java/build-tools/restool.exe（无 restool/ 子目录）
    # 当前 SDK 布局是 java/3.0.0.5/build-tools/restool.exe，中间多一层版本号。
    for pat in ('java/*/build-tools/restool.exe',
                'java/build-tools/restool.exe',
                '*/build-tools/restool.exe',
                'toolchains/restool.exe'):
        hit = glob.glob(base + '/' + pat)
        if hit:
            paths['restool'] = hit[0]
            break

    for pat in ('toolchains/lib/hmos_app_packing_tool.jar',
                '*/lib/hmos_app_packing_tool.jar'):
        hit = glob.glob(base + '/' + pat)
        if hit:
            paths['packing'] = hit[0]
            break

    for pat in ('toolchains/lib/hapsigntoolv2.jar',
                '*/lib/hapsigntoolv2.jar'):
        hit = glob.glob(base + '/' + pat)
        if hit:
            paths['signing'] = hit[0]
            break

    return paths


def check_bytecode():
    """确认 build_lite.py 的产物齐全。"""
    if not os.path.isdir(BUILD):
        die('没有字节码产物，先跑：python -X utf8 tools/build_lite.py')
    miss = []
    for p in ['app'] + ['pages/%s/%s' % (x, x) for x in PAGES]:
        bc = os.path.join(BUILD, p + '.bc')
        if not os.path.exists(bc):
            miss.append(p + '.bc')
        else:
            with open(bc, 'rb') as f:
                if f.read(4) != JRRY:
                    miss.append(p + '.bc（魔数不对）')
    if miss:
        die('字节码不完整：' + ', '.join(miss))
    log('字节码就绪：app + %d 页' % len(PAGES))


def build_config_json():
    """生成 restool 要读的 config.json（含 module 段）。

    ★★ compatible 必须是 6，不能是 7 ★★（2026-12-15 修正）

      之前写成 compatible:7，装表报「解压失败」。对比 _ref/腕上阅读器
      里那个**确认能装到 Lite Wearable 上**的 config.json：

          ref : {"compatible": 6, "releaseType": "Release", "target": 7}
          我们: {"compatible": 7,                       "target": 7}

      社区里有完全对应的现象：「开发侧兼容版本选 6.0 以下时提示解压失败」。
      版本号不匹配在「应用调测助手」里就表现成「解压失败」，很有误导性。

      正确口径：compatible = 设备最低可运行版本，target = 编译目标。
      FIT 2 跑 HarmonyOS 2.1（API 6 运行时），target 7 保留即可。
    """
    cfg = {
        'app': {
            'bundleName': BUNDLE,
            'vendor': 'arccocc',
            'version': {'code': 1, 'name': '1.0.0'},
            'apiVersion': {
                'compatible': 6,          # ★ 不是 7
                'releaseType': 'Release', # ★ 参考包有，缺了也可能被拒
                'target': 7,
            },
        },
        'deviceConfig': {},
        'module': {
            'package': BUNDLE,
            'name': '.MainAbility',
            'deviceType': ['liteWearable'],
            'distro': {
                'deliveryWithInstall': True,
                'moduleName': 'entry',
                'moduleType': 'entry',
            },
            'abilities': [{
                'name': 'default',
                'icon': '$media:icon',
                'label': '$string:app_name',
                'type': 'page',
                'launchType': 'singleton',
                'visible': True,
                'skills': [{
                    'actions': ['action.system.home'],
                    'entities': ['entity.system.home'],
                }],
            }],
            'js': [{
                'name': 'default',
                'pages': ['pages/%s/%s' % (p, p) for p in PAGES],
            }],
        },
    }
    path = os.path.join(STAGE, 'config.json')
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(cfg, ensure_ascii=False, indent=2))
    return path


def stage_resources():
    """拷资源到暂存目录，并保证 icon.png 是真 PNG。"""
    res_src = os.path.join(ROOT, 'entry', 'src', 'main', 'resources')
    res_dst = os.path.join(STAGE, 'resources')
    if os.path.isdir(res_dst):
        shutil.rmtree(res_dst)
    shutil.copytree(res_src, res_dst)

    icon = os.path.join(res_dst, 'base', 'media', 'icon.png')
    need_icon = True
    if os.path.exists(icon):
        with open(icon, 'rb') as f:
            need_icon = f.read(8) != b'\x89PNG\r\n\x1a\n'
    if need_icon:
        log('生成 icon.png（必须是真 PNG，jpg 改名不行）...')
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        from make_icon import write_png
        write_png(icon, 100)
    return res_dst


def stage_assets():
    """把 build/ 摊到 assets/js/default/（HAP 内部的 Lite 布局）。"""
    dst = os.path.join(STAGE, 'assets', 'js', 'default')
    if os.path.isdir(os.path.join(STAGE, 'assets')):
        shutil.rmtree(os.path.join(STAGE, 'assets'))
    os.makedirs(dst)

    # manifest.json：Lite 运行时靠它找页面
    man = {
        'appID': BUNDLE,
        'appName': '腕上媒体',
        'versionName': '1.0.0',
        'versionCode': 1,
        'minPlatformVersion': 7,
        'pages': ['pages/%s/%s' % (p, p) for p in PAGES],
    }
    with io.open(os.path.join(dst, 'manifest.json'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(man, ensure_ascii=False, indent=2))

    # app 字节码 + 页面字节码（连同 .js/.js.map 一起带，方便真机报错定位）
    for name in ('app.bc', 'app.js', 'app.js.map'):
        s = os.path.join(BUILD, name)
        if os.path.exists(s):
            shutil.copy2(s, dst)
    for p in PAGES:
        rel = 'pages/%s' % p
        s_dir = os.path.join(BUILD, rel)
        d_dir = os.path.join(dst, rel)
        os.makedirs(d_dir)
        for name in ('%s.bc' % p, '%s.js' % p, '%s.js.map' % p):
            s = os.path.join(s_dir, name)
            if os.path.exists(s):
                shutil.copy2(s, d_dir)

    # media（.bin 是 ace-loader 转好的腕表位图，运行时用这个）
    media = os.path.join(BUILD, 'media')
    if os.path.isdir(media):
        shutil.copytree(media, os.path.join(dst, 'media'))


def run_restool(restool, stage):
    """编译资源 → resources.index。★ -i 传 stage 根目录，不是 resources。"""
    out_dir = os.path.join(stage, '_resout')
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)

    cmd = [
        restool, 'package',
        '-i', stage,                                   # ★ 工程根，不是 resources
        '-o', out_dir,
        '-p', BUNDLE,
        '-j', os.path.join(stage, 'config.json'),
        '-r', os.path.join(out_dir, 'ResourceTable.h'),
        '-f',
    ]
    r = subprocess.run(cmd, cwd=stage,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = r.stdout.decode('utf-8', 'replace')
    if 'compile success' not in out:
        log(out.strip())
        die('restool 失败。最常见原因：-i 传了 resources 而不是工程根；'
            '或 resources/base/media/icon.png 不是真 PNG。')

    # restool 会把编译后的 config.json + resources/ + resources.index 写进 out_dir
    idx = os.path.join(out_dir, 'resources.index')
    if not os.path.exists(idx):
        die('restool 没产出 resources.index')
    return out_dir


def pack_hap(packing, stage, out_dir):
    """调打包工具产出 HAP。"""
    hap = os.path.join(stage, 'fit2media-unsigned.hap')
    cmd = [
        'java', '-jar', packing,
        '--mode', 'hap',
        '--json-path', os.path.join(out_dir, 'config.json'),
        '--index-path', os.path.join(out_dir, 'resources.index'),
        '--resources-path', os.path.join(out_dir, 'resources'),
        '--assets-path', os.path.join(stage, 'assets'),
        '--out-path', hap,
        '--force', 'true',
    ]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = r.stdout.decode('utf-8', 'replace')
    if not os.path.exists(hap):
        log(out.strip())
        die('打包失败')
    return hap, out


def _run_signtool(args):
    r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode('utf-8', 'replace')


def _signtool_base(signing, alias, cer, profile, p12, passwd):
    return [
        'java', '-jar', signing, 'sign',
        '-privatekey', alias,
        '-keystore', p12,
        '-keystorepasswd', passwd,
        '-keyaliaspasswd', passwd,
        '-certpath', cer,
        '-profile', profile,
        '-signAlg', 'SHA256withECDSA',
        '-profileSigned', '1',
    ]


def _zip_entries(path):
    with zipfile.ZipFile(path) as z:
        return [(i.filename, z.read(i.filename), i) for i in z.infolist()]


def _rebuild_zip(out, entries):
    """按 STORED 方式重写 ZIP，尽量保留原条目的属性与时间戳。"""
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as zo:
        for name, data, info in entries:
            ni = zipfile.ZipInfo(name, date_time=info.date_time)
            ni.compress_type = zipfile.ZIP_STORED
            ni.external_attr = info.external_attr
            ni.internal_attr = info.internal_attr
            ni.create_system = info.create_system
            zo.writestr(ni, data)


DEFAULT_DEVICE_API = 6
"""FIT 2 跑 HarmonyOS 2.1，对应 API 6。
   config.json 里 apiVersion.target 必须 ≤ 这个值，否则调测助手报
   「安装失败 40.配置文件格式错误」（华为官方 FAQ 口径）。"""


def _bin_entries(raw):
    """解析 Lite bin 归档，返回 [(name, path, size, off)] 与 header 信息。

    ★ 归档格式（已逐字节验证）：
        header : count(u32 LE) + nl(u8) + bundle(nl 字节)
        条目   : name_len(u32 BE) + name + path_len(u32 BE) + path
                 + size(u64 BE) + data
      ★ size 是 **u64 大端**。误当 u32 会得到「看起来合理」的错值，
        这个坑绕过很久。

    ★ count 字段实测是 190，但实际条目只有 93 个。含义不明（可能含目录项
      或历史遗留）。本函数**不依赖 count**，而是按字节一路解析到文件末尾，
      用「是否恰好用尽全部字节」自证解析正确。
    """
    if len(raw) < 5:
        return None
    nl = raw[4]
    p = 5 + nl
    out = []
    while p + 8 <= len(raw):
        nlen = struct.unpack_from('>I', raw, p)[0]
        if nlen == 0 or nlen > 4096 or p + 4 + nlen + 4 > len(raw):
            break
        name = raw[p + 4:p + 4 + nlen].decode('utf-8', 'replace')
        q = p + 4 + nlen
        plen = struct.unpack_from('>I', raw, q)[0]
        if plen > 4096 or q + 4 + plen + 8 > len(raw):
            break
        path_s = raw[q + 4:q + 4 + plen].decode('utf-8', 'replace')
        r = q + 4 + plen
        size = struct.unpack_from('>Q', raw, r)[0]
        off = r + 8
        if off + size > len(raw):
            break
        out.append((name, path_s, size, off))
        p = off + size
    return out if p == len(raw) else None


def patch_inner_config(raw, target):
    """把 config.json 的 apiVersion.target 改成 target（等长字节替换）。

    返回 (新字节, 说明) 或 None（无需改动）。
    等长替换：只动那一个数字，其余字节完全不变，所有偏移都安全。
    """
    ents = _bin_entries(raw)
    if not ents:
        return None
    hit = [e for e in ents if e[0] == 'config.json']
    if len(hit) != 1:
        return None
    _, _, size, off = hit[0]
    seg = raw[off:off + size]
    text = seg.decode('utf-8', 'replace')
    try:
        cur = json.loads(text)['app']['apiVersion']['target']
    except Exception:
        return None
    if cur == target:
        return None
    old_lit = str(cur)
    new_lit = str(target)
    if len(old_lit) != len(new_lit):
        raise RuntimeError(
            'target 由 %s 改 %s 会改变长度（%d→%d 字符），'
            '等长替换做不到，需要重建归档。' % (old_lit, new_lit,
                                        len(old_lit), len(new_lit)))
    needle = '"target": %s' % old_lit
    if text.count(needle) != 1:
        raise RuntimeError('config.json 里定位不到唯一的 %s（出现 %d 次）'
                           % (needle, text.count(needle)))
    text = text.replace(needle, '"target": %s' % new_lit)
    newseg = text.encode('utf-8')
    if len(newseg) != size:
        raise RuntimeError('替换后 config.json 长度变了，拒绝写入')
    out = bytearray(raw)
    out[off:off + size] = newseg
    return bytes(out), 'apiVersion.target %s → %s（等长替换）' % (old_lit, new_lit)


def sign_hap_lite(signing, hap, cer, profile, p12, passwd, alias,
                  workdir=None, device_api=None):
    """★★★ Lite Wearable 的两阶段签名 —— 「10.内部错误」的最终答案 ★★★

    2026-12-15 实测确认，**单靠任何一种 -mode 都签不出能装表的包**：

      -mode localjks
          只给 ZIP 追加 HAP Sig Block 42（位于 central directory 之前，
          位置是对的），但**内层 .bin 一个字节都不动**。
          表拿到内层裸 .bin，里面没有 "hw signed app" → 判定未签名
          → 调测助手报「安装失败 10.内部错误」。

      -mode binlocaljks
          只给 .bin 追加签名块，但它是把「整个输入文件」当黑盒在尾部贴签。
          若输入是 ZIP，签名块就落到 EOCD **之后**，ZIP 结构直接被破坏；
          官方 verify 报 `ZIP End of Central Directory not found`。

    正解（与社区复盘的可安装包结构一致）：

        xxx.hap  (zip)                       ← 外层，签名块在 CD 之前
        └── entry-debug-unsigned.bin         ← 内层，尾部带 hw signed app
            ├── config.json
            ├── resources.index
            ├── assets/js/default/...
            └── "hw signed app" + DER        ← ★ 内层签名

    所以流程是：
        ⓪ 把 config.json 的 apiVersion.target 改成设备 API（FIT 2 = 6）
           ★ 不先做这一步，装表必报「40.配置文件格式错误」
        ① binlocaljks 对**裸 .bin** 签名        → 内层带上 hw signed app
        ② 把签名后的 .bin 装回 ZIP（STORED）    → 恢复外壳
        ③ localjks 对重建的 ZIP 签名            → 外层补 Hap Sig Block 42

    ★ 为什么 ⓪ 必须在构建后做（2026-12-15 定案）：
      hap 2.4.4.2 的 defaultConfig **只认 compatibleSdkVersion**，
      没有 targetSdkVersion 字段（写了报 "No signature of method: ohos()"）。
      target 一律按 compileSdkVersion 写成 7，而 compileSdkVersion 又降不了 6
      —— 本机 SDK 只有 3.0.0.5/API 7，改 6 报
      "Cannot find component java in apiVersion 6"。
      源码 config.json 里写 target:6 也没用，构建时会打出
      "The config.json apiVersion tag ... has been deprecated" 并覆盖回 7。
      所以只能在打包产物上做等长字节补丁（tools/patch_config.py）。

    返回 (输出路径, 三阶段日志)。
    幂等：若输入内层已签名，会先剥掉旧签名块，避免签名叠加。
    """
    import tempfile
    import shutil

    workdir = workdir or tempfile.mkdtemp(prefix='litesign_')
    logs = []
    base = _signtool_base(signing, alias, cer, profile, p12, passwd)

    # ---------- 取出内层 bin ----------
    entries = _zip_entries(hap)
    if len(entries) != 1 or not entries[0][0].endswith('.bin'):
        raise RuntimeError(
            '输入不是「ZIP 外壳 + 单个 .bin」形态（实际 %d 个条目：%s）\n'
            '  这个函数只处理 Gradle 产出的 Lite 包。'
            % (len(entries), [e[0] for e in entries][:5]))
    name, inner, info = entries[0]
    raw_inner = inner

    # 幂等：剥掉可能已存在的尾部签名块（长度由尾部 header 反推）
    stripped = _strip_bin_signature(raw_inner)
    if stripped is not None:
        raw_inner = stripped
        logs.append('检测到内层已有签名块，已剥离（%d → %d 字节）'
                    % (len(inner), len(raw_inner)))

    # ---------- ⓪ 修 apiVersion.target（否则装表报 40）----------
    target = device_api or DEFAULT_DEVICE_API
    patched = patch_inner_config(raw_inner, target)
    if patched is not None:
        raw_inner, msg = patched
        logs.append('[⓪ target 补丁] %s' % msg)
    else:
        logs.append('[⓪ target 补丁] 已是 %s，无需改动' % target)

    bin_in = os.path.join(workdir, 'inner.bin')
    bin_out = os.path.join(workdir, 'inner-signed.bin')
    with open(bin_in, 'wb') as f:
        f.write(raw_inner)

    # ---------- ① 内层签名 ----------
    args = base + ['-mode', 'binlocaljks',
                   '-inputFile', bin_in, '-outputFile', bin_out]
    rc, out = _run_signtool(args)
    logs.append('[① 内层 binlocaljks] rc=%d' % rc)
    if rc != 0 or not os.path.exists(bin_out):
        raise RuntimeError('内层签名失败：\n%s' % out[-1500:])
    if b'hw signed app' not in open(bin_out, 'rb').read():
        raise RuntimeError('内层签名后仍找不到 hw signed app 标记')

    signed_inner = open(bin_out, 'rb').read()
    logs.append('    内层 %d → %d 字节（+%d 签名块）'
                % (len(raw_inner), len(signed_inner),
                   len(signed_inner) - len(raw_inner)))

    # ---------- ② 装回 ZIP ----------
    hap_mid = os.path.join(workdir, 'rebuild.hap')
    _rebuild_zip(hap_mid, [(name, signed_inner, info)])
    logs.append('[② 重装 ZIP] %d 字节' % os.path.getsize(hap_mid))

    # ---------- ③ 外层签名 ----------
    out_hap = hap.replace('-unsigned', '-signed')
    if out_hap == hap:
        out_hap = hap[:-4] + '-signed.hap' if hap.endswith('.hap') \
            else hap + '-signed.hap'
    args = base + ['-mode', 'localjks',
                   '-inputFile', hap_mid, '-outputFile', out_hap]
    rc, out = _run_signtool(args)
    logs.append('[③ 外层 localjks] rc=%d' % rc)
    if rc != 0 or not os.path.exists(out_hap):
        raise RuntimeError('外层签名失败：\n%s' % out[-1500:])

    ok, why = verify_hap(signing, out_hap)
    logs.append('[校验] %s — %s' % ('通过' if ok else '失败', why))
    if not ok:
        raise RuntimeError('签名产物未通过官方 verify：%s' % why)
    return out_hap, '\n'.join(logs)


def _strip_bin_signature(raw):
    """若 raw 尾部带 Lite 签名块，返回剥离后的字节；否则 None。

    ★ 2026-12-15 实测确认的尾部布局（已逐字节验证）：

        hw signed app   1000 \\x00\\x00 <u32 BE = 追加区总长> <u32 BE = 2> <u32 BE = 0>
        └─ 13 字节 ──┘ └ 7 字节 ┘                ↑ 偏移 marker+20

    也就是 marker 后偏移 20 处是一个 **u32 大端**，值为整个追加区（签名块）
    的字节数。所以剥离公式是：

        raw[: len(raw) - BE_u32(marker+20) ]

    验证方法：对一个 bin 签名后按此公式剥离，与原始 bin **逐字节相同**。
    """
    pos = raw.rfind(b'hw signed app')
    if pos < 0 or pos + 24 > len(raw):
        return None
    import struct as _s
    add_len = _s.unpack_from('>I', raw, pos + 20)[0]
    # ★ marker 位于追加区的**末尾**，所以 add_len（如 6677）远大于
    #   len(raw)-pos（如 32）。判据应是「marker 落在被剥掉的那段里」：
    #       pos >= len(raw) - add_len
    if 0 < add_len < len(raw):
        stripped = raw[:len(raw) - add_len]
        if pos >= len(stripped):
            return stripped
    return None


def verify_hap(signing, hap):
    """调用官方 verify，返回 (ok, 说明)。这是唯一的可信判据。"""
    import tempfile
    d = tempfile.mkdtemp(prefix='hapverify_')
    args = ['java', '-jar', signing, 'verify', '-inputFile', hap,
            '-outcertchain', os.path.join(d, 'c.cer'),
            '-outprofile', os.path.join(d, 'p.bin')]
    rc, out = _run_signtool(args)
    if 'Verify success' in out:
        return True, '官方 verify 通过，外层签名块位置正确'
    for line in reversed(out.splitlines()):
        if 'errorcode' in line or 'ERROR' in line:
            return False, line.strip()[:200]
    return False, out.strip().splitlines()[-1][:200] if out.strip() else '未知错误'


def check_hap_structure(path):
    """检查 Lite 包的完整结构，返回 (ok, 明细列表)。

    逐条核对可安装包的四个必要条件：
      1. ZIP 外壳可打开，且只有 1 个 .bin 条目
      2. 外层有 HAP Sig Block 42，且位于 central directory **之前**
      3. EOCD 之后没有残留数据（binlocaljks 误用 ZIP 会留签名在尾部）
      4. 内层 .bin 尾部带 hw signed app 签名块
    """
    import struct as _s
    issues, notes = [], []
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            inner = z.read(names[0]) if names else b''
    except Exception as e:
        return False, ['不是合法 ZIP：%s' % e]

    raw = open(path, 'rb').read()
    notes.append('外壳：%d 条目，%s' % (len(names), names))
    if len(names) != 1 or not names[0].endswith('.bin'):
        issues.append('外壳条目数应为 1 且以 .bin 结尾，实际 %d 个' % len(names))

    i = raw.rfind(b'PK\x05\x06')
    if i < 0:
        issues.append('找不到 EOCD')
        return False, issues
    n1, n2, cdsize, cdoff, clen = _s.unpack_from('<HHIIH', raw, i + 8)
    tail = len(raw) - (i + 22 + clen)
    if tail != 0:
        issues.append('EOCD 之后残留 %d 字节（签名块位置错误）' % tail)

    p = raw.find(b'HAP Sig Block 42')
    if p < 0:
        issues.append('缺外层签名块 HAP Sig Block 42')
    elif p > cdoff:
        issues.append('外层签名块在 central directory 之后（应在之前）')
    else:
        notes.append('外层签名块 @%d，位于 CD(@%d) 之前 ✓' % (p, cdoff))

    if b'hw signed app' not in inner:
        issues.append('内层 .bin 无签名块（设备会报 10.内部错误）')
    else:
        notes.append('内层 .bin 含 hw signed app ✓（%d 字节）' % len(inner))

    return (not issues), issues + notes


def hap_sanity(path):
    """判断一个 .hap 是不是「能装到 Lite Wearable 上」的包。

    ★★★ 2026-12-15 彻底改正（上一版判断是反的）★★★

      上一版把 Gradle 链的「单 .bin」包判成「嵌套空壳、装必失败」，
      结论**恰好相反**。真相是：

        单 .bin（entry-*-unsigned.bin，里面是 count+name+path+size 的
                自定义归档，190 条目）        ← ★ 这才是 Lite 的正确形态
        展开的 ZIP（assets/... + config.json） ← 这是手机/平板形态

      Lite Wearable 是 LiteOS，没有 zip 解压能力，按自己的归档格式读包。
      用 `-mode binlocaljks` 签名后，产物就是「ZIP 外壳 + 单个 .bin」，
      与 Gradle 链一致。用 `-mode localjks` 签出来是展开 ZIP，表不认，
      调测助手报「解压失败」。

    判据（两种都算合法，只是用途不同）：
      A) 单 .bin 形态：1 个条目且名字以 .bin 结尾，且 .bin 内 bundle 名可读
      B) 展开 ZIP 形态：有 config.json 且条目数 > 10

    返回 (ok, 说明, kind)，kind ∈ {'bin', 'zip'}
    """
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except Exception as e:
        return False, '不是合法 zip：%s' % e, ''

    # A) 单 .bin 形态 —— Lite Wearable 正解
    bins = [n for n in names if n.endswith('.bin')]
    if len(names) <= 3 and bins:
        try:
            with zipfile.ZipFile(path) as z:
                raw = z.read(bins[0])
            if len(raw) > 8:
                import struct as _s
                cnt = _s.unpack_from('<I', raw, 0)[0]
                nl = raw[4]
                bundle = raw[5:5 + nl].decode('utf-8', 'replace')
                if 0 < cnt < 5000 and bundle and all(32 <= ord(c) < 127 for c in bundle):
                    return (True,
                            'Lite 归档：%d 条目，bundle=%s（%.1f MB）'
                            % (cnt, bundle, len(raw) / 1048576.0), 'bin')
        except Exception:
            pass
        return False, '只有 .bin 但内部格式读不出', ''

    # B) 展开 ZIP 形态
    if 'config.json' not in names:
        return False, ('没有 config.json（只有 %d 个条目）' % len(names)), ''
    if len(names) < 10:
        return False, '条目只有 %d 个，太像空壳' % len(names), ''
    return True, '展开 ZIP：条目 %d 个，含 config.json' % len(names), 'zip'


def find_existing_hap():
    """找一个现成的 **可安装** -unsigned.hap 来签。

    ★ 顺序很重要：先扫手工链 _hapstage（展开的正确结构），
      再扫 Gradle 链（可能是嵌套空壳）。
      每个候选都用 hap_sanity 验一遍，不合格的跳过。
    """
    cands = []
    for pat in ('tools/_hapstage/*-unsigned.hap',
                'build/outputs/hap/**/*-unsigned.hap',
                'entry/build/outputs/hap/**/*-unsigned.hap',
                'build/outputs/hap/*-unsigned.hap'):
        cands.extend(glob.glob(os.path.join(ROOT, pat), recursive=True))

    seen, uniq = set(), []
    for c in cands:
        # ★ 绝不拿已签名的包再签一遍（会套娃，而且签名块会叠加）
        if '-signed' in os.path.basename(c):
            continue
        n = os.path.normcase(os.path.abspath(c))
        if n not in seen:
            seen.add(n)
            uniq.append(c)

    good = []
    for c in uniq:
        ok, why, kind = hap_sanity(c)
        if ok:
            good.append(c)
        else:
            log('  跳过 %s：%s' % (os.path.basename(c), why))

    if not good:
        return None
    good.sort(key=lambda x: os.path.getmtime(x), reverse=True)
    return good[0]


def do_sign_only():
    """★ 只签名，不重打包。

    HAP 已经由 DevEco/Gradle 产好，只差 AGC 的 .cer + .p7b 时用这个。
    用法：
        python -X utf8 tools/pack_hap.py --sign-only ^
            --cer signing/fit2media.cer --profile signing/fit2media.p7b
        # 也可指定具体 HAP
        python -X utf8 tools/pack_hap.py --sign-only --hap 路径.hap ^
            --cer ... --profile ...
    """
    sdk = read_sdk_dir()
    tools = find_sdk_tools(sdk)
    if not tools['signing']:
        die('找不到 hapsigntoolv2.jar。检查 local.properties 的 sdk.dir '
            '（应含 toolchains/lib/hapsigntoolv2.jar）')

    hap = _arg('--hap') or find_existing_hap()
    if not hap:
        die('没找到可安装的 *-unsigned.hap。先用 pack_hap.py（不带 --sign-only）'
            '产一个，或用 --hap 指定路径。')
    if not os.path.exists(hap):
        die('指定的 HAP 不存在：' + hap)

    # ★ 结构校验：单 .bin（Lite 正解）或 展开 ZIP（手机形态）都算合法
    ok, why, kind = hap_sanity(hap)
    if not ok:
        die('这个 HAP 结构不合法：%s\n     %s' % (os.path.basename(hap), why))
    log('包结构   : %s' % why)

    cer = _arg('--cer')
    profile = _arg('--profile')
    p12 = _arg('--p12') or _arg('--keystore') or os.path.join(SIGNING, 'fit2media.p12')
    passwd = _arg('--passwd') or _arg('--keystorepasswd')
    alias = _arg('--alias') or 'fit2media'

    if not passwd:
        # ★ 不再写死默认密码。优先环境变量，且支持 hex（本机字面量会被改写）
        passwd = os.environ.get('P12_PASS', '')
        if not passwd:
            hx = os.environ.get('P12_PASS_HEX', '')
            if hx:
                try:
                    passwd = bytes.fromhex(hx).decode('utf-8')
                except ValueError:
                    pass

    for need, name in ((cer, '--cer(.cer 证书)'),
                       (profile, '--profile(.p7b Profile)')):
        if not need:
            die('签名需 ' + name + '，由 AGC 签发')
        if not os.path.exists(need):
            die('文件不存在：' + need)
    if not os.path.exists(p12):
        die('密钥库不存在：' + p12)

    log('签名工具 : %s' % tools['signing'])
    log('待签 HAP : %s（%.1f MB）' % (hap, os.path.getsize(hap) / 1048576.0))
    log('证书     : %s' % cer)
    log('Profile  : %s' % profile)
    log('密钥库   : %s' % p12)
    log('别名     : %s' % alias)
    log('')

    # ★★★ Lite Wearable 走两阶段签名（sign_hap_lite）★★★
    #   单用 localjks → 内层 .bin 未签 → 表报「10.内部错误」
    #   单用 binlocaljks → 签名块贴到 EOCD 之后，ZIP 结构坏掉
    #   正解：① 内层 bin 签名 ② 装回 ZIP ③ 外层再签
    log('签名流程 : 两阶段（内层 binlocaljks → 外层 localjks）')
    api = _arg('--device-api')
    api = int(api) if api else DEFAULT_DEVICE_API
    log('设备 API : %d（config.json 的 apiVersion.target 会被改成这个值）' % api)
    log('')
    try:
        signed, out = sign_hap_lite(tools['signing'], hap, cer, profile,
                                    p12, passwd, alias, device_api=api)
    except Exception as e:
        log(str(e))
        die('签名失败。常见原因：①.p7b 里没有本机 UDID ②.cer 与 .p12 不配套 '
            '③包名与 .p7b 里的 bundleName 不一致 ④别名不对')
    log(out)
    if not signed:
        log(out.strip()[-2000:])
        low = out.lower()
        if 'invalid keystore format' in low or 'hmacpbesha256' in low:
            die('密钥库格式／MAC 算法与 JDK 8 不兼容。'
                '先用 tools/convert_keystore.py 转成 legacy 格式再签。')
        if 'did not verify' in low:
            die('私钥与证书不配套。先跑 tools/check_signing.py 定位断点。')
        die('签名失败。常见原因：①.p7b 里没有本机 UDID ②.cer 与 .p12 不配套 '
            '③包名与 .p7b 里的 bundleName 不一致 ④别名不对')
    log('[OK] 签名完成：%s（%.1f MB）'
        % (signed, os.path.getsize(signed) / 1048576.0))
    print('')
    print('下一步：')
    print('  1) 把 %s 复制到手机 /sdcard/haps/' % os.path.basename(signed))
    print('  2) 手机蓝牙连手表（运动健康 → 设备 → 添加设备）')
    print('  3) 打开应用调测助手 → Lite Wearable 页签 → 应用管理 → 选这个文件安装')
    return 0


def main():
    check_only = '--check' in sys.argv
    do_sign = '--sign' in sys.argv
    sign_only = '--sign-only' in sys.argv

    # ★ 2026-12-14 新增：只签名，不重打包。
    #   场景 = HAP 已经由 DevEco/Gradle 产好了（build/outputs/hap/.../*-unsigned.hap），
    #   现在只差 AGC 的 .cer + .p7b，不想再跑一遍手工打包链。
    #   手工链产 23 MB，Gradle 链产 43 MB，两者内容等价；重打包反而会换掉产物。
    if sign_only:
        return do_sign_only()

    sdk = read_sdk_dir()
    tools = find_sdk_tools(sdk)

    log('SDK      : %s' % (sdk or '(local.properties 里 sdk.dir 为空)'))
    log('restool  : %s' % (tools['restool'] or '未找到'))
    log('打包工具 : %s' % (tools['packing'] or '未找到'))
    log('签名工具 : %s' % (tools['signing'] or '未找到'))

    if check_only:
        ok = all(tools.values())
        log('\n%s' % ('环境齐全，可以打包。' if ok else
                      '缺工具 —— 把 API 7 SDK 的 js / java / toolchains 解压到'
                      '同一个 3.0.0 目录，再把该目录写进 local.properties 的 sdk.dir。'))
        return 0 if ok else 1

    if not tools['restool'] or not tools['packing']:
        die('缺 restool 或打包工具。先跑 --check 看缺什么。')

    check_bytecode()

    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)

    build_config_json()
    stage_resources()
    stage_assets()
    log('暂存目录就绪：' + STAGE)

    out_dir = run_restool(tools['restool'], STAGE)
    log('resources.index 已产出（%d B）'
        % os.path.getsize(os.path.join(out_dir, 'resources.index')))

    hap, out = pack_hap(tools['packing'], STAGE, out_dir)
    size = os.path.getsize(hap)
    log('HAP 已产出：%s（%.1f MB）' % (os.path.basename(hap), size / 1048576.0))

    # 结构自检：必须是 zip，且含关键三件
    with open(hap, 'rb') as f:
        if f.read(4) != b'PK\x03\x04':
            die('HAP 不是 zip 容器，格式异常')
    import zipfile
    with zipfile.ZipFile(hap) as z:
        names = z.namelist()
        need = ['config.json', 'assets/js/default/manifest.json',
                'assets/entry/resources.index']
        for n in need:
            if n not in names:
                die('HAP 里缺 ' + n)
        bcs = [n for n in names if n.endswith('.bc')]
        log('  条目 %d 个，其中 .bc %d 个' % (len(names), len(bcs)))

    if do_sign:
        cer = _arg('--cer')
        profile = _arg('--profile')
        p12 = _arg('--p12') or _arg('--keystore') or os.path.join(SIGNING, 'fit2media.p12')
        passwd = _arg('--passwd') or _arg('--keystorepasswd')
        alias = _arg('--alias') or 'fit2media'
        if not cer or not profile:
            die('签名需 --cer 和 --profile（AGC 签发的 .cer / .p7b）')
        if not passwd:
            # ★ 不写死默认密码：密码以 hex 通道给出更可靠
            passwd = os.environ.get('P12_PASS', '')
            if not passwd:
                hx = os.environ.get('P12_PASS_HEX', '')
                if hx:
                    try:
                        passwd = bytes.fromhex(hx).decode('utf-8')
                    except ValueError:
                        pass
        if not passwd:
            die('签名需密钥库密码：--passwd <明文> 或 --keystorepasswd，'
                '或用环境变量 P12_PASS / P12_PASS_HEX（hex 更可靠）')
        log('签名流程：两阶段（内层 binlocaljks → 外层 localjks）')
        api = _arg('--device-api')
        api = int(api) if api else DEFAULT_DEVICE_API
        log('设备 API：%d' % api)
        try:
            signed, sout = sign_hap_lite(tools['signing'], hap, cer, profile,
                                         p12, passwd, alias, device_api=api)
        except Exception as e:
            log(str(e))
            die('签名失败')
        log('签名完成：' + signed)
        print('\n下一步：把 %s 复制到手机 /sdcard/haps/，用应用调测助手安装。'
              % os.path.basename(signed))
    else:
        print('\n★ 这是「未签名」HAP，装不到表上。')
        print('  拿到 AGC 的 .cer + .p7b 后重跑并加 --sign --cer ... --profile ...')

    return 0


def _arg(name):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return ''


if __name__ == '__main__':
    sys.exit(main())
