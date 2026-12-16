#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
探测华为 SDK 清单与下载可用性 —— 回答「API 7 的 SDK 现在还能不能拿到」。

用法：
    python tools/probe_sdk.py            # 列清单 + 逐个试下载
    python tools/probe_sdk.py --list     # 只看清单，不试下载

背景（2026-12-14 实测）：
  DevEco Studio 的 SDK Manager 报 "Could not found download URL"，
  直觉会以为整个服务下线了。实际上服务还活着，只是 CDN 上的文件被清了一部分：
    清单接口 /sdkmanager/v5/hos/getSdkList 正常返回 api 4~9 共 34 条；
    下载接口 /sdkmanager/v5/hos/download  对多数条目返回
        {"code":1004,"body":"can not get SDK file download url"}。
  唯一能解析出直链的是 API 8 的 3.1.1.4 这一对（toolchains + previewer），
  而它恰好不含 liteWearable 需要的 js 组件。

这两个 URL 是从哪个文件挖出来的（便于日后接口变了再挖）：
    plugins/harmony/lib/sdk-hos-core-3.1.0.501.jar
      ├─ sdk-hos-core.properties          sdk.domain = https://devecostudio-drcn.op.hicloud.com
      │                                   supportVersion = 3.1-hos-double-14
      ├─ sdk-hos-core-osVersionMapper.properties   api 7 → SDK 3.0.0
      └─ com/huawei/deveco/sdkmanager/hos/core/util/BizUrlUtil.class
           常量池里三条路径：/sdkmanager/v5/hos/getSdkList  /sdkmanager/v5/hos/download
                            /sdkmanager/license

请求体结构（来自 DownReqDto / PathDto 反编译）：
    {"osType":"windows","osArch":"x64",
     "path":{"path":"<组件名>","version":"<版本>"}}
  注意 osType 必须是 "windows"（小写全拼），osArch 必须是 "x64"，
  其它写法直接 400。path 是**对象**不是字符串，写成字符串也是 400。
"""

import json
import sys
import urllib.error
import urllib.request

DOMAIN = 'https://devecostudio-drcn.op.hicloud.com'
LIST_URL = DOMAIN + '/sdkmanager/v5/hos/getSdkList'
DL_URL = DOMAIN + '/sdkmanager/v5/hos/download'
SUPPORT_VERSION = '3.1-hos-double-14'   # 等于 sdk-hos-core.properties 里的 hos.supportVersion
OS_TYPE = 'windows'
OS_ARCH = 'x64'


def _post(url, payload, timeout=30):
    body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(
        url, data=body,
        headers={'Content-Type': 'application/json',
                 'User-Agent': 'DevEco-Studio/3.1.0.501'},
    )
    try:
        raw = urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8')
    except urllib.error.HTTPError as e:
        return {'_http_error': e.code, '_body': e.read().decode('utf-8', 'replace')[:200]}
    except Exception as e:                                    # noqa: BLE001
        return {'_error': str(e)}
    try:
        return json.loads(raw)
    except ValueError:
        return {'_non_json': raw[:200]}


def fetch_catalog():
    return _post(LIST_URL, {
        'osType': OS_TYPE,
        'osArch': OS_ARCH,
        'supportVersion': SUPPORT_VERSION,
    })


def try_download(path, version):
    """返回直链字符串；拿不到时返回 None。"""
    r = _post(DL_URL, {
        'osType': OS_TYPE,
        'osArch': OS_ARCH,
        'path': {'path': path, 'version': version},
    })
    # ★ 判据必须是「有没有 url 这个键」，不能写 'url' in str(r) —
    #   失败信息 "can not get SDK file download url" 本身就含 url，会全判成 OK。
    return r.get('url')


def main():
    catalog = fetch_catalog()
    if not isinstance(catalog, list):
        print('清单接口异常：', catalog)
        return 1

    print('清单共 %d 条，api 版本：%s\n' % (
        len(catalog),
        ','.join(sorted({x['apiVersion'] for x in catalog})),
    ))

    rows = {}
    for x in catalog:
        rows.setdefault((x['apiVersion'], x['path'], x['version']), x)

    only_list = '--list' in sys.argv
    ok_count = 0
    for (api, path, ver) in sorted(rows, key=lambda k: (int(k[0]), k[1], k[2])):
        if ',' in path:                      # system-image,phone_x86 这类跳过
            continue
        if only_list:
            print('  api%-2s %-12s %s' % (api, path, ver))
            continue
        url = try_download(path, ver)
        if url:
            ok_count += 1
            print('  \u2713 api%-2s %-12s %-10s %s' % (api, path, ver, url))
        else:
            print('  \u2717 api%-2s %-12s %-10s 拿不到直链' % (api, path, ver))

    if not only_list:
        print('\n可下载 %d / %d。' % (ok_count, len(rows)))
        print('★ liteWearable（Fit 2）编译必须的是 api7 的 js + toolchains，'
              '两者都拿不到 → 现在编译不出 HAP。详见 README 第十节。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
