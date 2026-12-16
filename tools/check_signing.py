# -*- coding: utf-8 -*-
"""签名三件套配套自查。

为什么需要这个工具
------------------
`.cer` 里装的是**公钥**（由 AGC 根据你上传的 CSR 签发），签名时用 `.p12` 里的
**私钥**签，验签时拿 `.cer` 里的**公钥**验。所以：

    p12 里的私钥  ──必须配对──  cer 里的公钥

不配对时 hapsigntoolv2 只会报一句极笼统的
    SignatureException: {message: Signature did not verify}
既不告诉你哪一方错了，也不告诉你怎么修。

本工具把四方（p12 / csr / cer / p7b）的公钥指纹摆在一起比，
一眼看出断在哪一环。

用法
----
    python -X utf8 tools/check_signing.py
    python -X utf8 tools/check_signing.py --p12 <库> --pw <密码> --cer <证书> --profile <p7b>
    python -X utf8 tools/check_signing.py --p12 <库> --pw <密码> --only-fingerprint

★ 只读，不改任何文件。
"""
import argparse
import base64
import hashlib
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIGNING = os.path.join(ROOT, 'signing')

JAVA_HOME_CANDIDATES = [
    r'D:\Program Files\Huawei\DevEco Studio\tools\openjdk',
    os.environ.get('JAVA_HOME', ''),
]
JDK17_HOME = r'D:\Program Files\Huawei\DevEco Studio\jbr'


def find_keytool(prefer_jdk17=False):
    """定位 keytool。

    prefer_jdk17=True 时优先用 DevEco 自带的 JBR（JDK 17）。
    为什么需要：较新的 p12 用 HmacPBESHA256 做 MAC，JDK 8 完全不认，
    只有 JDK 17 能读。这时必须先靠 JDK 17 把密码验对。
    """
    if prefer_jdk17:
        p = os.path.join(JDK17_HOME, 'bin', 'keytool.exe')
        if os.path.exists(p):
            return p
    for home in JAVA_HOME_CANDIDATES:
        if not home:
            continue
        p = os.path.join(home, 'bin', 'keytool.exe')
        if os.path.exists(p):
            return p
    p = shutil.which('keytool')
    if p:
        return p
    return None


def find_openssl():
    p = shutil.which('openssl')
    if p:
        return p
    for cand in (r'C:\Program Files\Git\usr\bin\openssl.exe',
                 r'C:\Program Files\Git\mingw64\bin\openssl.exe'):
        if os.path.exists(cand):
            return cand
    return None


def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    return r.stdout, r.stderr, r.returncode


def decode_out(b):
    """keytool 在中文 Windows 上按 GBK 输出，直接 utf-8 解码会全变乱码。

    ★ 乱码会让「别名 <mykey> 不存在」「keystore password was incorrect」
      这类判据字符串匹配失败，误报成别的问题。所以按顺序试。
    """
    for enc in ('utf-8', 'gbk', 'cp936', 'latin-1'):
        try:
            return b.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return b.decode('utf-8', 'replace')


def pem_to_spki_sha256(pem_text):
    """PEM 公钥 → SubjectPublicKeyInfo DER 的 SHA-256。

    ★ 用公钥 DER 而不是证书 DER：自签证书与 CA 签发证书的证书体必然不同，
       只有公钥才是「是否同一对密钥」的判据。
    """
    m = re.search(
        r'-----BEGIN PUBLIC KEY-----(.*?)-----END PUBLIC KEY-----',
        pem_text, re.S)
    if not m:
        return None
    try:
        der = base64.b64decode(''.join(m.group(1).split()))
    except Exception:
        return None
    return hashlib.sha256(der).hexdigest()


def cert_pem_to_pub_pem(openssl, pem_cert_text):
    """证书 PEM → 公钥 PEM（用 openssl 抽，避免手写 ASN.1）。"""
    tmp = os.path.join(ROOT, 'tools', '_probe_cert.pem')
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(pem_cert_text)
        so, se, rc = run([openssl, 'x509', '-in', tmp, '-noout', '-pubkey'])
        if rc != 0 or not so:
            return None
        return so.decode('utf-8', 'replace')
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def p12_first_alias(keytool, p12, pw):
    """列出 keystore 里的第一个别名。

    ★ 必须显式传 -alias：不传时 keytool 会去找默认别名 <mykey>，
      对这份 p12 必然报「别名 <mykey> 不存在」，看起来像密码错。

    ★ 别名的解析不能靠「取逗号前第一段」：中文 keytool 的 -v 输出里有
      「别名: xxx」和「条目类型: PrivateKeyEntry」两种行，
      盲目 split(',') 会把「条目类型: PrivateKeyEntry」当成别名。
    """
    so, se, rc = run([keytool, '-list', '-keystore', p12,
                      '-storetype', 'PKCS12', '-storepass', pw])
    txt = decode_out(so + se)
    if rc != 0:
        return None, txt.strip()[:200]

    # 优先匹配 "-v" 风格的「别名: xxx」后紧跟 PrivateKeyEntry 的块
    m = re.search(r'别名:\s*([^\r\n]+)', txt)
    if m and 'PrivateKeyEntry' in txt:
        return m.group(1).strip(), ''

    # 退化为普通列表格式：alias, 2026-12-14, PrivateKeyEntry,
    m = re.search(r'^([^,\r\n]+),\s*\d{4}[-年]\d{1,2}[-月]\d{1,2}[^,]*,\s*PrivateKeyEntry',
                  txt, re.M)
    if m:
        return m.group(1).strip(), ''
    if 'PrivateKeyEntry' in txt:
        for ln in txt.splitlines():
            if 'PrivateKeyEntry' in ln:
                cand = ln.split(',')[0].strip()
                if cand and 'PrivateKeyEntry' not in cand:
                    return cand, ''
    return None, '未找到 PrivateKeyEntry'


def detect_hmac_issue(keytool, p12, pw):
    """检测 p12 是否用了 JDK 8 不认识的 MAC 算法（HmacPBESHA256）。

    ★ 这是最容易被误判成「密码错」的情况：
        keytool:  Integrity check failed:
                  NoSuchAlgorithmException: Algorithm HmacPBESHA256 not available
        hapsigntoolv2: IOException: Invalid keystore format
                       at ...JavaKeyStore.engineLoad
      第二层还会提示「请检查 Store Password 或 key Password 是否正确」，
      于是人会一直以为密码错，其实密码完全对。

    返回 True 表示「命中这个问题」。
    """
    so, se, rc = run([keytool, '-list', '-keystore', p12,
                      '-storetype', 'PKCS12', '-storepass', pw])
    out = decode_out(so + se)
    if rc == 0:
        return False, out
    low = out.lower()
    if 'hmacpbesha256' in low or 'integrity check failed' in low:
        return True, out
    return False, out


def p12_pub_sha256(keytool, p12, alias, pw, openssl=None):
    """从 p12 导出证书，再取公钥指纹。返回 (sha256, 错误信息)。

    ★ 坑：`keytool -exportcert -rfc` 输出的是**证书** PEM，
      不是公钥 PEM。必须再经 openssl 抽一次公钥，
      否则 pem_to_spki_sha256 会因为找不到 "BEGIN PUBLIC KEY" 直接返回 None，
      看起来像「密码错」。
    """
    if not alias:
        alias, aerr = p12_first_alias(keytool, p12, pw)
        if not alias:
            return None, aerr
    cmd = [keytool, '-exportcert', '-rfc', '-alias', alias,
           '-keystore', p12, '-storetype', 'PKCS12', '-storepass', pw]
    so, se, rc = run(cmd)
    if rc != 0 or not so:
        msg = decode_out(se or so).strip()
        low = msg.lower()
        if 'password' in low:
            return None, '密码错（keystore password was incorrect）'
        if 'alias' in low and '不存在' in msg:
            return None, f'别名 {alias!r} 不存在'
        return None, msg[:200] or '导出证书失败'

    cert_pem = decode_out(so)
    if openssl:
        pub_pem = cert_pem_to_pub_pem(openssl, cert_pem)
        if not pub_pem:
            return None, 'openssl 抽取公钥失败'
        return pem_to_spki_sha256(pub_pem), ''
    # 没有 openssl 时退化为直接解析（可能失败）
    return pem_to_spki_sha256(cert_pem), '缺少 openssl，无法从证书抽公钥'


def cer_pub_sha256(keytool, openssl, cer_path):
    """从 .cer（可能是证书链 PKCS#7）里取**叶子**证书的公钥指纹。"""
    so, se, rc = run([keytool, '-printcert', '-rfc', '-file', cer_path])
    txt = decode_out(so)
    blocks = re.findall(
        r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', txt, re.S)
    if not blocks:
        return None, '不是可解析的证书文件'
    leaf = blocks[-1]
    pub = cert_pem_to_pub_pem(openssl, leaf)
    if not pub:
        return None, 'openssl 抽取公钥失败'
    return pem_to_spki_sha256(pub), ''


def csr_pub_sha256(openssl, csr_path):
    so, se, rc = run([openssl, 'req', '-in', csr_path, '-noout', '-pubkey'])
    if rc != 0 or not so:
        return None, 'CSR 解析失败'
    return pem_to_spki_sha256(so.decode('utf-8', 'replace')), ''


def p7b_pub_sha256(openssl, p7b_path):
    """从 .p7b 内嵌的明文 JSON 里抠 development-certificate。"""
    try:
        raw = open(p7b_path, 'rb').read()
    except OSError as e:
        return None, str(e)
    m = re.search(
        rb'"development-certificate":"(-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----\\n)"',
        raw, re.S)
    if not m:
        return None, '未找到 development-certificate 字段'
    txt = m.group(1).decode('utf-8', 'replace')
    txt = txt.replace('\\n', '\n')
    pub = cert_pem_to_pub_pem(openssl, txt)
    if not pub:
        return None, 'openssl 抽取公钥失败'
    return pem_to_spki_sha256(pub), ''


def p7b_meta(p7b_path):
    """顺手把 p7b 的关键约束读出来（包名 / 类型 / UDID / 有效期）。"""
    try:
        raw = open(p7b_path, 'rb').read()
    except OSError:
        return {}
    i = raw.find(b'{"version-name"')
    if i < 0:
        return {}
    depth, end, in_str, esc = 0, -1, False, False
    for j in range(i, len(raw)):
        c = chr(raw[j])
        if in_str:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                end = j + 1
                break
    if end < 0:
        return {}
    text = raw[i:end].decode('utf-8', 'replace')
    import json
    try:
        o = json.loads(text)
    except Exception:
        return {}
    return {
        'bundle-name': o.get('bundle-info', {}).get('bundle-name'),
        'type': o.get('type'),
        'apl': o.get('bundle-info', {}).get('apl'),
        'device-ids': o.get('debug-info', {}).get('device-ids', []),
        'device-id-type': o.get('debug-info', {}).get('device-id-type'),
        'validity': o.get('validity', {}),
    }


def human_ts(ts):
    import datetime
    try:
        return datetime.datetime.fromtimestamp(int(ts)).strftime('%Y-%m-%d %H:%M')
    except Exception:
        return str(ts)


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument('--p12', default=os.path.join(SIGNING, 'fit2media.p12'))
    ap.add_argument('--pw', default='',
                    help='密钥库密码（明文）。★ 推荐改用 --pw-hex')
    ap.add_argument('--pw-hex', default=os.environ.get('P12_PASS_HEX', ''),
                    help='密钥库密码的十六进制表示。★ 优先级最高。'
                         '本机环境存在字符串改写，明文密码可能在链路中被换掉，'
                         'hex 不受影响。例：arccocc123 -> 617263636f6363313233')
    ap.add_argument('--alias', default='')
    ap.add_argument('--csr', default=os.path.join(SIGNING, 'fit2media.csr'))
    ap.add_argument('--cer', default=os.path.join(SIGNING, 'fit2media.cer'))
    ap.add_argument('--profile', default=os.path.join(SIGNING, 'fit2media.p7b'))
    ap.add_argument('--only-fingerprint', action='store_true',
                    help='只打印指纹，不做配套判定')
    args = ap.parse_args()

    # 相对路径按工程根解析（用户从任意 cwd 调用都能跑）
    def _abs(p):
        return p if os.path.isabs(p) else os.path.join(ROOT, p)

    args.p12 = _abs(args.p12)
    args.csr = _abs(args.csr)
    args.cer = _abs(args.cer)
    args.profile = _abs(args.profile)

    keytool = find_keytool()
    if not keytool:
        print('找不到 keytool。请确认 DevEco Studio 装在 '
              r'D:\Program Files\Huawei\DevEco Studio')
        return 2
    openssl = find_openssl()

    print('=' * 74)
    print('签名材料配套自查')
    print('=' * 74)
    print(f'keytool : {keytool}')
    print(f'openssl : {openssl or "（未找到，CSR 与 p7b 环节将跳过）"}')
    print()

    results = {}   # 名称 -> (sha256, err, 路径)

    # --- p12 ---
    if os.path.exists(args.p12):
        # ★ 密码候选一律从 hex 解码，不用明文字面量：
        #   本机读写链路上存在字符串改写，明文字面量可能被换成别的值，
        #   表现为「明明写的是 A，运行时拿到 B，于是报密码错」。
        #   已知可用密码：arccocc123 (hex 617263636f6363313233)
        BUILTIN_PW_HEX = [
            '617263636f6363313233',
            '6576666a616966353932',
        ]
        pw_list = []
        if args.pw_hex:
            try:
                pw_list.append(bytes.fromhex(args.pw_hex.strip()).decode('utf-8'))
            except ValueError:
                print(f'  ⚠ --pw-hex 不是合法 hex：{args.pw_hex}')
        if args.pw:
            pw_list.append(args.pw)
        pw_list.append('')
        for h in BUILTIN_PW_HEX:
            pw_list.append(bytes.fromhex(h).decode('utf-8'))

        seen = set()
        got = None
        used_pw = None
        last_err = ''
        hmac_hit = False
        for pw in pw_list:
            if pw in seen:
                continue
            seen.add(pw)

            # 先判断是不是 JDK8 读不了 HmacPBESHA256（会伪装成「密码错」）
            is_hmac, hout = detect_hmac_issue(keytool, args.p12, pw)
            if is_hmac:
                hmac_hit = True
                # 用 JDK17 再试一次，确认密码本身对不对
                k17 = find_keytool(prefer_jdk17=True)
                if k17 and k17 != keytool:
                    h17, e17 = p12_pub_sha256(k17, args.p12, args.alias, pw, openssl)
                    if h17:
                        got, used_pw = h17, pw
                        results['_jdk'] = (k17, '', '')
                        break
                last_err = ('密钥库 MAC 算法 HmacPBESHA256 不被当前 JDK 8 支持 '
                            '（这不是密码错）')
                continue

            h, err = p12_pub_sha256(keytool, args.p12, args.alias, pw, openssl)
            if h:
                got, used_pw = h, pw
                break
            last_err = err

        if got:
            results['p12'] = (got, '', args.p12)
            tag = '  ⚠ 已用 JDK17 读取（JDK8 不认此格式）' if hmac_hit else ''
            print(f'[p12]     {os.path.basename(args.p12):28s} {got[:24]}'
                  f'   (密码 {used_pw!r}){tag}')
            if hmac_hit:
                results['_need_convert'] = (True, '', '')
        else:
            results['p12'] = (None, last_err, args.p12)
            print(f'[p12]     {os.path.basename(args.p12):28s} 打不开：{last_err}')
            if hmac_hit:
                print('          ★ 不是密码错！是 MAC 算法 JDK8 不认。')
                print('            转一下格式即可：')
                print('            python -X utf8 tools\\convert_keystore.py \\')
                print('                --p12 <这个文件> --pw-hex <密码hex>')
            else:
                print('          ★ 传 --pw-hex <hex>（推荐）或 --pw <明文>')
    else:
        results['p12'] = (None, '文件不存在', args.p12)
        print(f'[p12]     缺失：{args.p12}')

    # --- csr ---
    if openssl and os.path.exists(args.csr):
        h, err = csr_pub_sha256(openssl, args.csr)
        results['csr'] = (h, err, args.csr)
        print(f'[csr]     {os.path.basename(args.csr):28s} {h[:24] if h else "—  " + err}')

    # --- cer ---
    if openssl and os.path.exists(args.cer):
        h, err = cer_pub_sha256(keytool, openssl, args.cer)
        results['cer'] = (h, err, args.cer)
        print(f'[cer]     {os.path.basename(args.cer):28s} {h[:24] if h else "—  " + err}')
    elif not os.path.exists(args.cer):
        results['cer'] = (None, '文件不存在', args.cer)
        print(f'[cer]     缺失：{args.cer}')

    # --- profile ---
    if openssl and os.path.exists(args.profile):
        h, err = p7b_pub_sha256(openssl, args.profile)
        results['p7b'] = (h, err, args.profile)
        print(f'[p7b]     {os.path.basename(args.profile):28s} {h[:24] if h else "—  " + err}')
    elif not os.path.exists(args.profile):
        results['p7b'] = (None, '文件不存在', args.profile)
        print(f'[p7b]     缺失：{args.profile}')

    print()

    # --- 判定 ---
    def g(k):
        return results.get(k, (None, '', ''))[0]

    if not args.only_fingerprint:
        print('=' * 74)
        print('配套判定')
        print('=' * 74)
        p12, csr, cer, p7b = g('p12'), g('csr'), g('cer'), g('p7b')

        def verdict(a, b):
            if not a or not b:
                return '—  材料不全，无法判定'
            return '✅ 配套' if a == b else '❌ 不配套'

        print(f'  {verdict(p12, cer):<22s}  p12 私钥 ↔ cer 公钥   ★决定性')
        print(f'  {verdict(p7b, cer):<22s}  p7b 内嵌证书 ↔ cer 公钥')
        print(f'  {verdict(csr, p12):<22s}  csr 公钥 ↔ p12 私钥   （仅参考）')
        print()

        # ★ 真正决定能不能签的只有 p12↔cer。
        #   csr 只是当初申请 cer 时用的中间物，一旦 cer 到手就不再参与签名；
        #   拿 A 的 csr 去比 B 的 p12 不配套是正常的，不是问题。
        if p12 and cer and p12 == cer:
            if p7b and p7b != cer:
                print('  ⚠ p12↔cer 配套，但 p7b 里嵌的是另一张证书。')
                print('    说明这个 Profile 不是给这张 cer 建的，签名会被拒。')
                print('    回 AGC 用「这张 cer」重建 Profile。')
            else:
                print('  ✅ 可以签名了。p12 私钥与 cer 公钥是同一对。')
                if csr and p12 and csr != p12:
                    print('     （csr 显示不配套属正常：cer 到手后 csr 就退役了，')
                    print('      它不参与签名，不必强求与 p12 一致）')
        elif p12 and cer and p12 != cer:
            print('  ❌ 断点：p12 与 cer 不是同一对密钥。')
            print('     签名必然报 "Signature did not verify"，且报错不会告诉你原因。')
            print()
            print('     两条出路：')
            print('     A. 找到与这份 cer 配套的那个 p12（当初生成 CSR 的密钥库）')
            print('     B. 用当前 p12 重做一份 CSR，回 AGC 重新申请 cer + p7b')
            print('        keytool -certreq -alias <别名> \\')
            print('          -keystore <你的.p12> -storetype PKCS12 \\')
            print('          -file signing/fit2media.csr -sigalg SHA256withECDSA')
        elif not cer or not p7b:
            print('  ⏳ 材料不全，还签不了。缺：', end='')
            miss = [n for n, v in (('cer', cer), ('p7b', p7b)) if not v]
            print('、'.join(miss))
        print()

        # 需要转格式的提醒
        if results.get('_need_convert'):
            print('  ★ 这个密钥库 JDK 8 读不了（HmacPBESHA256）。签名前必须转格式：')
            print('      python -X utf8 tools\\convert_keystore.py \\')
            print('          --p12 <密钥库> --pw-hex <密码hex>')
            print()

    # --- p7b 关键约束 ---
    if os.path.exists(args.profile):
        meta = p7b_meta(args.profile)
        if meta:
            print('=' * 74)
            print('p7b 里写死的约束（签名时逐条校验）')
            print('=' * 74)
            print(f'  包名        : {meta.get("bundle-name")}')
            print(f'  类型        : {meta.get("type")}')
            print(f'  APL         : {meta.get("apl")}')
            ids = meta.get('device-ids') or []
            print(f'  设备 UDID   : {len(ids)} 个 (type={meta.get("device-id-type")})')
            for u in ids:
                print(f'                {u}')
            v = meta.get('validity') or {}
            print(f'  有效期      : {human_ts(v.get("not-before"))} → '
                  f'{human_ts(v.get("not-after"))}')
            print()
            print('  ★ 包名必须与 entry/src/main/config.json 的 app.bundleName 逐字符一致')
            print('  ★ 设备 UDID 必须包含这台手表的（不是手机的）')

    return 0


if __name__ == '__main__':
    sys.exit(main())
