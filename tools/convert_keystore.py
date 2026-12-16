# -*- coding: utf-8 -*-
"""签名前置处理：把 p12 转成 JDK 8 能读的格式。

为什么需要这一步
----------------
hapsigntoolv2.jar 跑在 **JDK 8** 上（本工程 Gradle 链锁定 JDK 8）。
但较新版本的 keytool / DevEco 生成的 PKCS#12 默认用 **HmacPBESHA256** 做
完整性校验（MAC），而 JDK 8 在 8u301 之前**不认识这个算法**。

后果是两层报错，都很误导：

    keytool:  java.io.IOException: Integrity check failed:
              NoSuchAlgorithmException: Algorithm HmacPBESHA256 not available

    hapsigntoolv2: java.io.IOException: Invalid keystore format
                   at sun.security.provider.JavaKeyStore.engineLoad

第二层尤其坑 —— 它会提示「请检查 Store Password 或 key Password 是否正确」，
于是你会一直以为密码错了，其实密码完全正确，是**容器格式**读不进来。

解决办法
--------
用 JDK 17 的 keytool 把 p12 重新导入为 legacy 格式（SHA-1 MAC +
PBEWithSHA1AndDESede 加密），JDK 8 立刻就能读。私钥本身不变。

用法
----
    python -X utf8 tools/convert_keystore.py --p12 <源> --pw-hex <hex>
    python -X utf8 tools/convert_keystore.py --p12 <源> --pw <明文>
    python -X utf8 tools/convert_keystore.py --p12 <源> --pw-hex <hex> --checkonly

★ 为什么支持 --pw-hex：某些机器上密码字面量在「输入->落盘->回显」链路上会被
  改写，导致明明写对了却提示密码错。hex 是纯数字，不受影响，是可信通道。
"""
import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

JDK8_HOME = r'D:\Program Files\Huawei\DevEco Studio\tools\openjdk'
JDK17_HOME = r'D:\Program Files\Huawei\DevEco Studio\jbr'


def keytool(home):
    p = os.path.join(home, 'bin', 'keytool.exe')
    return p if os.path.exists(p) else None


def decode_out(b):
    for enc in ('utf-8', 'gbk', 'cp936', 'latin-1'):
        try:
            return b.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return b.decode('utf-8', 'replace')


def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    return decode_out(r.stdout + r.stderr), r.returncode


def list_aliases(kt, ks, pw):
    """返回 [(alias, type)]。按行尾的 Entry 类型判断，不靠位置猜。"""
    out, rc = run([kt, '-list', '-keystore', ks, '-storepass', pw])
    if rc != 0:
        return None, out
    res = []
    for ln in out.splitlines():
        s = ln.strip()
        if 'PrivateKeyEntry' in s:
            # 形如 "别名: xxx" 或 "xxx, 2026年..., PrivateKeyEntry"
            if s.startswith('别名') and ':' in s:
                a = s.split(':', 1)[1].strip()
            else:
                a = s.split(',')[0].strip()
            if a and a not in [x[0] for x in res]:
                res.append((a, 'PrivateKeyEntry'))
        elif 'trustedCertEntry' in s:
            a = s.split(',')[0].strip()
            if s.startswith('别名') and ':' in s:
                a = s.split(':', 1)[1].strip()
            res.append((a, 'trustedCertEntry'))
    return res, out


def convert(src, pw, out_dir, checkonly=False):
    k8, k17 = keytool(JDK8_HOME), keytool(JDK17_HOME)
    if not k17:
        print('找不到 JDK17 的 keytool（应在 %s）' % JDK17_HOME)
        print('它用来读写新格式 PKCS12；JDK8 的 keytool 写不出来。')
        return 2

    print('=' * 74)
    print('keystore 格式转换（让 JDK 8 能读）')
    print('=' * 74)
    print('源文件 : %s' % src)
    print('大小   : %d B' % os.path.getsize(src))

    # 1) 先看 JDK8 能不能直接读
    if k8:
        out8, rc8 = run([k8, '-list', '-keystore', src,
                         '-storetype', 'PKCS12', '-storepass', pw])
        if rc8 == 0 and 'PrivateKeyEntry' in out8:
            print('JDK 8  : ✅ 能直接读，不需要转换')
            print()
            print('结论：这个 keystore 可以直接给 hapsigntoolv2 用。')
            return 0
        print('JDK 8  : ❌ 读不了')
        for ln in out8.strip().splitlines()[:3]:
            print('         ' + ln)
        if 'HmacPBESHA256' in out8 or 'Integrity check failed' in out8:
            print('         ↑ 典型症状：MAC 算法不被 JDK 8 支持')
        elif 'password' in out8.lower():
            print('         ↑ 可能是密码错，继续用 JDK17 验证一次')

    # 2) JDK17 读，确认密码并取别名
    print()
    print('JDK 17 : 尝试读取…')
    aliases, out17 = list_aliases(k17, src, pw)
    if aliases is None or not aliases:
        print('         ❌ 也读不了 —— 密码应该是真的不对')
        for ln in (out17 or '').strip().splitlines()[:5]:
            print('         ' + ln)
        return 3
    print('         ✅ 读取成功，密码正确')
    for a, t in aliases:
        print('         别名: %-28s %s' % (a, t))

    if checkonly:
        print()
        print('--checkonly：只诊断，不转换。')
        return 0

    # 3) 转存
    print()
    print('=' * 74)
    print('转换')
    print('=' * 74)
    out_dir = out_dir or os.path.join(ROOT, 'signing')
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(src))[0]

    results = []
    plan = [
        ('legacy-pkcs12',
         os.path.join(out_dir, base + '-legacy.p12'),
         ['-deststoretype', 'PKCS12',
          '-J-Dkeystore.pkcs12.keyProtectionAlgorithm=PBEWithSHA1AndDESede',
          '-J-Dkeystore.pkcs12.certProtectionAlgorithm=PBEWithSHA1AndRC2_40',
          '-J-Dkeystore.pkcs12.macAlgorithm=HmacPBESHA1']),
        ('jks',
         os.path.join(out_dir, base + '-legacy.jks'),
         ['-deststoretype', 'JKS']),
    ]

    pk_alias = next((a for a, t in aliases if t == 'PrivateKeyEntry'), None)
    if not pk_alias:
        print('里面没有私钥条目，不需要转换。')
        return 1

    for label, dest, extra in plan:
        if os.path.exists(dest):
            os.remove(dest)
        cmd = [k17, '-importkeystore',
               '-srckeystore', src, '-srcstoretype', 'PKCS12',
               '-srcstorepass', pw, '-srcalias', pk_alias,
               '-destkeystore', dest, '-deststorepass', pw,
               '-destalias', pk_alias, '-noprompt'] + extra
        out, rc = run(cmd)
        if rc != 0 or not os.path.exists(dest):
            print('  %-14s ❌ 失败' % label)
            for ln in out.strip().splitlines()[:4]:
                print('      ' + ln)
            continue
        # 验证 JDK8 能读
        ok8 = False
        if k8:
            o8, r8 = run([k8, '-list', '-keystore', dest, '-storepass', pw])
            ok8 = (r8 == 0 and 'PrivateKeyEntry' in o8)
        results.append((label, dest, ok8))
        print('  %-14s %s  %d B' % (label, '✅ JDK8 可读' if ok8 else '⚠️ JDK8 仍读不了',
                                   os.path.getsize(dest)))

    print()
    print('=' * 74)
    if any(r[2] for r in results):
        print('完成。用下面这个签名：')
        for label, dest, ok8 in results:
            if ok8:
                print()
                print('  python -X utf8 tools\\pack_hap.py --sign-only ^')
                print('      --keystore "%s" ^' % dest)
                print('      --alias %s ^' % pk_alias)
                print('      --keystorepasswd <密码> ^')
                print('      --cer <cert.cer> --profile <profile.p7b>')
                break
        print()
        print('  ★ 密码仍需是原文；换成转存文件不改密码。')
    else:
        print('全部失败。')
    print('=' * 74)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--p12', required=True)
    ap.add_argument('--pw', default='')
    ap.add_argument('--pw-hex', default='')
    ap.add_argument('--out-dir', default='')
    ap.add_argument('--checkonly', action='store_true')
    args = ap.parse_args()

    pw = ''
    if args.pw_hex:
        try:
            pw = bytes.fromhex(args.pw_hex.strip()).decode('utf-8')
        except ValueError:
            print('--pw-hex 不是合法十六进制')
            return 2
    elif args.pw:
        pw = args.pw
    else:
        print('必须给 --pw 或 --pw-hex')
        return 2

    src = args.p12 if os.path.isabs(args.p12) else os.path.join(ROOT, args.p12)
    if not os.path.exists(src):
        print('找不到文件：%s' % src)
        return 2

    return convert(src, pw, args.out_dir, args.checkonly)


if __name__ == '__main__':
    sys.exit(main())
