#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用开源的 lite 编译链（ace-loader）真编一次，验证源码能产出 .bc。

★★ 这个脚本绕开了「没有 API 7 SDK」的死结 ★★
   华为的 SDK（含 js 组件）已经拿不到了，但 Lite Wearable 的 JS 编译链
   ace-loader 是 **Apache-2.0 开源**的，华为云镜像上还能下到：
       https://repo.huaweicloud.com/harmonyos/compiler/ace-loader/1.0/ace-loader-1.0.tar.gz
   它带 webpack.lite.config.js + bin/jerry-snapshot(.exe)，
   正是「HML/CSS/JS → .bc 字节码」的那一环。

   所以能验证到「源码可编译、能出字节码」，
   但**仍然不能产出可安装的 HAP** —— 因为 HAP 还要以 SDK 里的
   js 组件（@system.* 接口声明）作为编译输入，这一份只有华为有。

前置（一次性，脚本会自动做）：
   1) 下载并解压 ace-loader 到 tools/_ace-loader/
   2) 在里面 npm install

用法：
    python tools/build_lite.py            # 全流程
    python tools/build_lite.py --check    # 只检查环境，不编译

判定标准：
    每个页面都要有 <page>.bc，且文件头是 JRRY（JerryScript 字节码魔数）。
    少任何一个 → 该页装到表上就是空白页。
"""

import io
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS_DIR = os.path.join(ROOT, 'entry', 'src', 'main', 'js', 'default')
MEDIA_DIR = os.path.join(ROOT, 'entry', 'src', 'main', 'resources', 'base', 'media')

ACE_URL = ('https://repo.huaweicloud.com/harmonyos/compiler/'
           'ace-loader/1.0/ace-loader-1.0.tar.gz')
ACE_HOME = os.path.join(ROOT, 'tools', '_ace-loader')
ACE_SRC = os.path.join(ACE_HOME, 'ace-loader')
STAGE = os.path.join(ROOT, 'tools', '_litebuild')

PAGES = ['index', 'reader', 'player', 'import', 'diag']
JRRY = b'JRRY'


def log(msg):
    print(msg)


def download(url, dest):
    """带 UA 的下载。华为云镜像对空 UA 的请求会返回 403。"""
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
    })
    with urllib.request.urlopen(req, timeout=120) as r, \
            open(dest, 'wb') as f:
        shutil.copyfileobj(r, f)


def ensure_ace():
    """确保 ace-loader 已下载 + 依赖已装。返回 True 表示可用。"""
    if not os.path.isdir(ACE_SRC):
        os.makedirs(ACE_HOME, exist_ok=True)
        tgz = os.path.join(ACE_HOME, 'ace-loader.tar.gz')
        if not os.path.exists(tgz):
            log('下载 ace-loader ...')
            download(ACE_URL, tgz)
        log('解压 ...')
        with tarfile.open(tgz, 'r:gz') as t:
            t.extractall(ACE_HOME)

    if not os.path.isdir(os.path.join(ACE_SRC, 'node_modules', 'webpack')):
        log('装 npm 依赖（首次约 1~2 分钟）...')
        r = subprocess.run(
            'npm install --no-audit --no-fund --legacy-peer-deps --no-save',
            cwd=ACE_SRC, shell=True,
        )
        if r.returncode != 0:
            log('npm install 失败，看上面的输出。')
            return False
    return True


def stage_sources():
    """把 js/default 摊平成 ace-loader 期望的目录结构，并生成 manifest.json。

    ★ ace-loader 期望的是「老的 JS 工程结构」：app.js + pages/ 直接放在工程根，
      不是 DevEco 的 entry/src/main/js/default/ 那一套。
      这里做一次搬运，源码本身不动。
    """
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)

    for name in os.listdir(JS_DIR):
        s = os.path.join(JS_DIR, name)
        d = os.path.join(STAGE, name)
        if os.path.isdir(s):
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)

    if os.path.isdir(MEDIA_DIR):
        shutil.copytree(MEDIA_DIR, os.path.join(STAGE, 'media'))

    import json
    manifest = {
        'appID': 'huawei.fit2.Big_Lagee',
        'appName': '腕上媒体',
        'versionName': '1.0.0',
        'versionCode': 1,
        'minPlatformVersion': 7,
        'pages': ['pages/%s/%s' % (p, p) for p in PAGES],
    }
    with io.open(os.path.join(STAGE, 'manifest.json'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(manifest, ensure_ascii=False, indent=2))


def compile_once():
    webpack = os.path.join(ACE_SRC, 'node_modules', 'webpack', 'bin', 'webpack.js')
    cfg = os.path.join(ACE_SRC, 'webpack.lite.config.js')
    r = subprocess.run(
        'node "%s" --config "%s"' % (webpack, cfg),
        cwd=STAGE, shell=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    out = r.stdout.decode('utf-8', 'replace')
    return r.returncode, out


def verify():
    """检查每个页面的 .bc 是否齐全且魔数正确。"""
    build = os.path.join(STAGE, 'build')
    problems = []
    for p in ['app'] + ['pages/' + x + '/' + x for x in PAGES]:
        bc = os.path.join(build, p + '.bc')
        if not os.path.exists(bc):
            problems.append('缺 %s.bc' % p)
            continue
        with open(bc, 'rb') as f:
            head = f.read(4)
        if head != JRRY:
            problems.append('%s.bc 魔数不对（%r，应为 JRRY）' % (p, head))
    return problems


def main():
    check_only = '--check' in sys.argv

    if not ensure_ace():
        return 2
    log('ace-loader 就绪：' + ACE_SRC)

    if check_only:
        log('（--check 模式，不编译）')
        return 0

    stage_sources()
    log('源码已摊平到：' + STAGE)

    log('开始编译 ...')
    rc, out = compile_once()

    # 只回显有价值的行，避免 NOTE 刷屏
    for line in out.split('\n'):
        s = line.strip()
        if not s:
            continue
        if 'COMPILE RESULT' in s or 'Failed' in s or 'ERROR' in s:
            log('  ' + s)

    problems = verify()

    print('-' * 56)
    if problems:
        print('编译未通过，%d 个问题：' % len(problems))
        for x in problems:
            print('  [X] ' + x)
        print('\n★ 最常见原因：源码里有字面量正则。')
        print('  跑 python tools/preview.py 会精确指到文件和行号。')
        return 1

    print('编译通过：app + %d 个页面的 .bc 全部产出，魔数均为 JRRY。'
          % len(PAGES))
    for p in ['app'] + ['pages/' + x + '/' + x for x in PAGES]:
        bc = os.path.join(STAGE, 'build', p + '.bc')
        print('  %-22s %6d B' % (p + '.bc', os.path.getsize(bc)))

    print('\n产物目录：' + os.path.join(STAGE, 'build'))
    print('★ 这只是 .bc 字节码，还不是 HAP。')
    print('  打 HAP 还需要 SDK 的 js 组件（@system.* 声明）+ toolchains 打包签名，')
    print('  后者能下到，前者拿不到 —— 详见 README 第十节。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
