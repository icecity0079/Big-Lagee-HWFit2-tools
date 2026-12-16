# -*- coding: utf-8 -*-
"""按 SDK 自带的 package-lock.json 逐个下载并解压依赖，绕过 npm 的卡顿。

为什么不用 npm ci：
  在本机网络下 `npm ci` 会停在「439 个空目录、11MB」再也不动，
  而且 434 个目录里没有 package.json —— 说明它只建了目录没真正下载。
  直接下 tarball 更可控：可断点续传、可看到每个包成败、不受 npm 解析器影响。

lockfileVersion 1 的结构是 { dependencies: { name: { version, resolved, requires, dependencies } } }，
带 nested `dependencies` 的是版本冲突时的嵌套副本，本脚本先只处理顶层扁平安装
（webpack 5.48 这套依赖基本是扁平的），嵌套的单独记录待人工确认。

用法：
    python -X utf8 tools/install_ace_deps.py            # 安装
    python -X utf8 tools/install_ace_deps.py --dry-run  # 只看要装什么
"""
import io
import json
import os
import shutil
import sys
import tarfile
import time
import urllib.parse
import urllib.request

ACE = r'E:\harmonyos-fit2sdk\js\3.0.0.5\build-tools\ace-loader'
LOCK = os.path.join(ACE, 'package-lock.json')
NM = os.path.join(ACE, 'node_modules')
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_npmcache')

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'


def log(m):
    print(m, flush=True)


def fetch(url, dest, tries=3):
    """下载 tarball，带重试。

    ★ 必须绕开系统代理：本机 HTTP_PROXY=127.0.0.1:57107 是转发代理，
      对 npm registry 返回 502，导致 772 个包全下不来。
    ★ 但也不能纯直连：本机 DNS 在批量请求时偶发 `getaddrinfo failed`
      （11001），所以失败要重试几次——实测重试后能拿到。
    """
    last = None
    for i in range(tries):
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with opener.open(req, timeout=90) as r, open(dest, 'wb') as f:
                shutil.copyfileobj(r, f)
            return
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise last



def collect(lock):
    """展开所有包（含嵌套），返回 {安装路径: 元数据}。

    嵌套依赖装到 <parent>/node_modules/<name>，与 npm 的行为一致。
    """
    plan = {}

    def walk(deps, prefix):
        for name, meta in (deps or {}).items():
            if not isinstance(meta, dict):
                continue
            path = (prefix + '/' if prefix else '') + name
            plan[path] = meta
            nested = meta.get('dependencies')
            if nested:
                walk(nested, path + '/node_modules')

    walk(lock.get('dependencies'), '')
    return plan


# lock 里出现过的、已失效的旧镜像域名
DEAD_HOSTS = (
    'registry.nlark.com',       # 淘宝 npm 旧域名，DNS 已拒绝解析
    'registry.npm.taobao.org',  # 同上
    'registry.npmjs.org',       # 国外源，本机走代理才通，统一换国内镜像
)

# 这些路径段是旧镜像特有的，换成 npmmirror 时要一并改
URL_REWRITES = (
    ('/download/', '/-/'),      # nlark: /@babel/cli/download/x.tgz
                                # npmmirror: /@babel/cli/-/x.tgz
)


def normalized_url(meta):
    """把 lock 里的 resolved 改写成当前可用的 npmmirror 地址。

    ★ 这是整个安装能否成功的关键。华为 2021 年的 lock 文件里
      resolved 全是 registry.nlark.com，该域名已彻底下线
      （nslookup 直接 Query refused），且有 758 个包依赖它。
      只换域名还不够——URL 路径结构也不同，见 URL_REWRITES。
    """
    url = meta.get('resolved') or ''
    if not url:
        return ''

    for host in DEAD_HOSTS:
        if host in url:
            url = url.replace('https://' + host, 'https://registry.npmmirror.com')
            url = url.replace('http://' + host, 'https://registry.npmmirror.com')
            break

    for old, new in URL_REWRITES:
        if old in url:
            url = url.replace(old, new)
    return url


def main():
    dry = '--dry-run' in sys.argv

    with io.open(LOCK, encoding='utf-8') as f:
        lock = json.load(f)

    plan = collect(lock)
    log('lock 里共 %d 个包（含嵌套）' % len(plan))

    if dry:
        for p in sorted(plan)[:40]:
            print('  %-50s %s' % (p, plan[p].get('version')))
        if len(plan) > 40:
            print('  ... 还有 %d 个' % (len(plan) - 40))
        return 0

    os.makedirs(CACHE, exist_ok=True)
    ok = skip = fail = 0
    failed = []

    for i, (path, meta) in enumerate(sorted(plan.items()), 1):
        target = os.path.join(NM, path.replace('/', os.sep))

        # 已装且完整 → 跳过
        if os.path.isfile(os.path.join(target, 'package.json')):
            skip += 1
            continue

        resolved = meta.get('resolved')
        if not resolved:
            # 有些条目只有 version 没有 resolved（本地 link 之类），跳过
            skip += 1
            continue

        # ★ 关键：华为 2021 年的 lock 里 resolved 写的是 registry.nlark.com
        #   （当年淘宝 npm 镜像的旧域名），该域名已彻底下线、DNS 直接 Query refused。
        #   必须统一改写到 registry.npmmirror.com，否则 772 个包全下不来。
        #   注意 URL 结构也变了：nlark 是 /<pkg>/download/<file>.tgz，
        #   npmmirror 是 /<pkg>/-/<file>.tgz，不能只换域名。
        url = normalized_url(meta)

        base = os.path.basename(urllib.parse.urlparse(url).path)
        tgz = os.path.join(CACHE, base)

        try:
            if not os.path.exists(tgz) or os.path.getsize(tgz) < 200:
                fetch(url, tgz)

            if os.path.isdir(target):
                shutil.rmtree(target, ignore_errors=True)
            os.makedirs(target, exist_ok=True)

            # npm tarball 的内容在 package/ 下，去掉这一层
            with tarfile.open(tgz, 'r:gz') as t:
                members = []
                for m in t.getmembers():
                    if not m.name.startswith('package/'):
                        continue
                    m.name = m.name[len('package/'):]
                    if not m.name:
                        continue
                    members.append(m)
                t.extractall(target, members=members)
            ok += 1
            log('[%d/%d] OK   %s@%s' % (i, len(plan), path, meta.get('version')))
        except Exception as e:
            fail += 1
            failed.append((path, repr(e)))
            log('[%d/%d] FAIL %s : %r' % (i, len(plan), path, e))

    log('')
    log('=' * 56)
    log('新装 %d / 跳过 %d / 失败 %d' % (ok, skip, fail))
    if failed:
        log('失败清单：')
        for p, e in failed[:20]:
            log('  %s -> %s' % (p, e))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
