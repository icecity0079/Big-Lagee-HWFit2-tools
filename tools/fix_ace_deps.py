# -*- coding: utf-8 -*-
"""把 tools/_ace-loader 里完整的依赖包补进 SDK 的 ace-loader/node_modules。

为什么需要这个脚本：
  SDK 的 ace-loader 自带 package-lock.json，但 npm ci 在本机网络下会中断，
  留下 434 个「目录存在但内容为空」的残缺包。而项目里 tools/_ace-loader
  那份依赖是完整的（webpack 4.x），其中大量包（graceful-fs / enhanced-resolve /
  tapable / loader-runner ...）与 webpack 5.x 通用。

策略：
  ★ 只补「SDK 里残缺或缺失」的包，**绝不覆盖** SDK 已完整的包
    —— 否则会把 webpack 5.48 降级回 4.47，反而更糟。
"""
import json
import os
import shutil
import sys

SDK_NM = r'E:\harmonyos-fit2sdk\js\3.0.0.5\build-tools\ace-loader\node_modules'
OLD_NM = r'E:\VSCodeFile\WorkBuddy\projects\fit2-lite-media\tools\_ace-loader\ace-loader\node_modules'


def is_broken(d):
    """判断一个包目录是否残缺：没有 package.json 就是没装成。"""
    return not os.path.isfile(os.path.join(d, 'package.json'))


def main():
    if not os.path.isdir(SDK_NM):
        print('[X] SDK node_modules 不存在：' + SDK_NM)
        return 1
    if not os.path.isdir(OLD_NM):
        print('[X] 旧 node_modules 不存在：' + OLD_NM)
        return 1

    filled, skipped_no_src, kept = [], [], 0

    for name in sorted(os.listdir(SDK_NM)):
        dst = os.path.join(SDK_NM, name)
        if not os.path.isdir(dst) or name.startswith('.'):
            continue

        if not is_broken(dst):
            kept += 1
            continue

        src = os.path.join(OLD_NM, name)
        if not os.path.isdir(src) or is_broken(src):
            skipped_no_src.append(name)
            continue

        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(src, dst)
        filled.append(name)

    print('SDK 里本来就完整的包 : %d 个（保留不动）' % kept)
    print('从旧目录补上的包     : %d 个' % len(filled))
    if filled:
        print('  ' + ', '.join(filled[:20])
              + (' ...' if len(filled) > 20 else ''))
    print('两边都没有、无法补的 : %d 个' % len(skipped_no_src))
    if skipped_no_src:
        print('  ' + ', '.join(skipped_no_src[:30]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
