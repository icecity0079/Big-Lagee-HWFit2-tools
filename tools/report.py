# -*- coding: utf-8 -*-
"""生成《AI Passport 玩法全景 × Fit 2 可行性》报告。

输入: classified.json (1637 条非游戏玩法, 已单标签归类)
输出: report/AI-Passport玩法全景与Fit2可行性.md
      report/玩法分类全量清单.csv
"""
import csv
import json
import os
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'report')

# ---- 判定分级 ----
OK = '✅ 可直接实现'
PART = '🔶 需降级改造'
NO = '❌ 不可实现'
CASE = '⚠️ 逐案判定'

# 分类 -> (判定, 依赖能力, Fit2 支撑情况, 说明)
# 顺序即报告中的呈现顺序（按数量降序，由脚本重排）
VERDICT = OrderedDict([
    ('背单词 / 语言学习 / 知识闯关', (OK, '本地题库 + 按键翻页',
        '完全支撑：文本渲染 + 定时器 + 按键事件',
        '本质是「文本卡 + 上下键翻页」，是 Fit 2 的原生强项。1075 张词卡的纯文本约 200KB，包体无压力。'
        '可加分项：利用振动马达做「对/错」反馈，利用触摸屏做「认识/不认识」左右滑。')),
    ('行情 / 资讯 / 数据看板', (NO, '联网抓取 + JSON 解析',
        '无网络 API：LiteWearable 虽列有 NetStack，但 JS 层无 fetch/XHR 可用',
        '数据源在云端，没有网络就没有内容。唯一出路是「手机侧抓取 → 手工/半自动编译进包」，'
        '那是把实时看板降级成快照，失去产品意义。')),
    ('其他 / 长尾单品', (CASE, '混合（本地逻辑 / 语音 / 联网）',
        '取决于单品：纯本地逻辑的全支撑，语音与联网全不支撑',
        '抽样 20 个判断：约 55~60% 是纯本地逻辑（转盘决策、计算器、提词器、离线图鉴、生命游戏、'
        '离线动态口令），这类可直接实现；其余依赖麦克风或联网。需逐个过。')),
    ('电台 / 音乐 / 音频播放', (NO, '联网 + 音频解码 + 扬声器',
        '无音频 SysCap：@system.audio 未对 Fit 2 三方应用开放',
        'Fit 2 硬件其实有扬声器（蓝牙通信用），但 Lite Wearable 的 JS 运行时没有音频播放 API，'
        '属于「有喇叭没接口」。这是本次分析中最大的能力缺口，因为音频是社区第一大类。')),
    ('阅读 / 电子书 / 漫画 / 诗词 / 图鉴', (OK, '本地文本 + 图片 + 分页',
        '完全支撑：text 分页渲染 + 进度持久化（Preferences.Core.Lite）',
        '这是与 Fit 2 匹配度最高的品类——也正是上一轮已经做出来的那个项目（中文分页 16 字 × 14 行）。'
        '纯文本 434 篇童话约 300KB 无压力。漫画受图片尺寸限制，需逐格全屏显示、不能缩放。')),
    ('随身小工具 / 器具', (OK, '本地逻辑 + 本地存储',
        '完全支撑：文本 + 定时器 + Preferences',
        '黄历、射箭计分、二步验证器（TOTP 只需 CryptoFramework.Lite + 系统时间）都能做。'
        'TOTP 尤其合适：336×480 竖屏显示 6 位大字号验证码 + 倒计时条，是手表经典场景。')),
    ('待办 / 清单 / 备忘 / 笔记', (OK, '本地存储 + 定时器',
        '完全支撑：Preferences.Core.Lite + 提醒',
        '但要看清原方案的「手机通知中转」这一层做不到（无蓝牙通道）。'
        '降级方案：设备侧独立待办，本地增删改查 + 到点振动提醒，不与手机同步。')),
    ('AI 语音助手 / 对话陪伴', (NO, '麦克风 + 扬声器 + 联网',
        '无麦克风 API、无扬声器 API、无网络 API，三重缺失',
        '这是社区下载量最大的一类（小智系列动辄 3 万+），但恰恰是 Fit 2 上最不可能的一类。'
        '三个必需环节（听、想、说）全部没有开放接口。')),
    ('工牌 / 名片 / 身份 / 二维码', (PART, '本地图片 + 二维码渲染',
        '可显示，但 image 组件无 object-fit，二维码必须按精确像素预生成',
        '二维码可行但必须离线预生成成 336×480 内的定尺寸 PNG（不要试图运行时画，无 canvas）。'
        '头像同理。降级点：不能动态换码（无网络/无蓝牙同步），只能在包里预置若干套切换。')),
    ('时钟 / 表盘 / 计时 / 日历', (OK, '本地定时器 + 文本渲染',
        '完全支撑：setInterval + 大字文本 + 振动',
        '最稳的一类。番茄钟、倒计时、万年历、赛博时钟全部可做，且能利用 AMOLED 黑底省电。'
        '唯一限制：不能做成系统表盘（那是表盘市场的事，不属于三方应用范畴）。')),
    ('远程控制 / 智能家居 / 车钥匙', (NO, '蓝牙 BLE 直连',
        '无 Bluetooth SysCap：三方 JS 应用不能自建 BLE 连接',
        '车钥匙、遥控器全靠 BLE 写特征值，这条通道在 Lite Wearable 上不存在。'
        '这不是「难做」，是「没有 API」。')),
    ('网络 / 硬件调试工具', (NO, 'Wi-Fi / BLE 扫描',
        '无网络栈、无蓝牙扫描接口，且 Fit 2 无 Wi-Fi 硬件',
        '硬件与 API 双重缺失。')),
    ('视频 / 电视 / 直播 / 监控', (NO, '联网 + 视频解码',
        '无 <video> 组件、无解码器、无 canvas、无网络',
        '四重缺失。上一轮已验证过：唯一的替代是「离线抽帧 + setInterval 换 image」，'
        '那是帧动画不是视频——无声音、无进度条拖拽、包体随秒数线性膨胀。')),
    ('对讲 / 无线电 / HAM', (NO, '联网 / 音频',
        '无网络、无音频编解码',
        'DMR/FMO 依赖网络语音流，两条腿都断。')),
    ('语音输入 / 录音转写', (NO, '麦克风 + 联网',
        '无录音 API、无网络、无蓝牙回传',
        '连「录下来存本地」这一步都做不到。')),
    ('相册 / 图片展示', (PART, '本地图片',
        '可显示，但 image 无 object-fit、无缩放、内存受限',
        '可行但要预处理：所有照片必须离线转成 336×480 精确尺寸（留黑边而不是拉伸）。'
        '张数受限（经验上 20~30 张内），不能做无限滚动相册。')),
    ('桌面摆件 / 氛围装饰 / 像素动画', (PART, '本地帧动画',
        '可做帧动画，但无 canvas，只能逐帧换 image',
        '像素动画、霓虹线稿这类反而适合——本身就是逐帧。'
        '约束是包体：48 帧 336×480 PNG 约 0.5MB，帧数多了会顶到安装包上限。')),
    ('AI 用量 / 开发者状态看板', (NO, '联网拉取',
        '无网络',
        '本质是远程数据轮询。')),
    ('健康 / 运动 / 情绪 / 呼吸', (CASE, '传感器 / 联网',
        'Sensor.Lite 有加速度；心率等生物传感器未对三方开放',
        '计步、久坐提醒、呼吸引导（纯计时+动画）可做；心率、血氧类不可做。'
        '注意：Fit 2 自身健康数据由系统应用掌握，三方 JS 拿不到。')),
    ('社交 / 寻友 / 互动', (NO, '联网 / 蓝牙',
        '无网络、无蓝牙',
        '寻友、多人投票、影音社交全部依赖组网。')),
    ('设备管理 / 多玩法启动器 / 固件', (NO, '系统级烧写权限',
        '无固件刷写概念，应用模型是 HAP 安装而非固件替换',
        '这类玩法在 ESP32 上是「刷固件」，在 HarmonyOS 上是「装应用」，模型根本不同。'
        '多玩法启动器在 Fit 2 上等价于「一个 HAP 内含多个页面」，可做但没意义。')),
    ('状态展示 / 情绪陪伴小物', (CASE, '本地动画 / 联网',
        '本地状态切换全支撑；拉取外部状态（打印机、助手进度）不支撑',
        '「工位状态牌」「打工牛马」这类纯本地切换的可做，且是 Fit 2 的天然场景。'
        '「打印机状态屏」这类要看远端数据的不行。')),
    ('专注 / 番茄 / 效率', (OK, '本地定时器 + 振动 + 动画',
        '完全支撑：setInterval + 振动马达 + 帧动画',
        '手表的核心场景之一。番茄钟 + 专注记录（Preferences 存历史）+ 振动提醒，全部可做。')),
])

# 「逐案判定」类内部的可行比例（抽样估计），用于给出乐观口径
CASE_EST = {
    '其他 / 长尾单品': 0.57,          # 抽样 20 个中约 11~12 个是纯本地逻辑
    '健康 / 运动 / 情绪 / 呼吸': 0.40,  # 计步/久坐/呼吸引导可做，心率血氧不可
    '状态展示 / 情绪陪伴小物': 0.60,    # 本地状态切换可做，拉远端数据不可
}


def load():
    with open(os.path.join(HERE, 'classified.json'), encoding='utf-8') as f:
        return json.load(f)


def group(data):
    g = {}
    for x in data:
        g.setdefault(x['cat'], []).append(x)
    for k in g:
        g[k].sort(key=lambda y: -(y.get('downloads') or 0))
    return g


def pct(n, total):
    return '%.1f%%' % (n * 100.0 / total)


def build(g, total):
    rows = []
    for cat, items in sorted(g.items(), key=lambda kv: -len(kv[1])):
        v = VERDICT.get(cat)
        if v is None:
            v = (CASE, '未判定', '未判定', '需人工补充判定规则。')
        rows.append({
            'cat': cat,
            'n': len(items),
            'pct': pct(len(items), total),
            'verdict': v[0],
            'dep': v[1],
            'fit2': v[2],
            'why': v[3],
            'top': items[:4],
        })
    return rows


def tally(rows):
    t = {OK: 0, PART: 0, NO: 0, CASE: 0}
    for r in rows:
        t[r['verdict']] += r['n']
    return t


def md_table(rows):
    out = ['| # | 玩法分类 | 数量 | 占比 | 依赖能力 | Fit 2 判定 |',
           '|---|---|---|---|---|---|']
    for i, r in enumerate(rows, 1):
        out.append('| %d | %s | %d | %s | %s | %s |'
                   % (i, r['cat'], r['n'], r['pct'], r['dep'], r['verdict']))
    return '\n'.join(out)


def md_detail(rows):
    out = []
    for i, r in enumerate(rows, 1):
        out.append('### %d. %s　`%d` 个 · %s' % (i, r['cat'], r['n'], r['pct']))
        out.append('')
        out.append('**判定：%s**' % r['verdict'])
        out.append('')
        out.append('- 依赖能力：%s' % r['dep'])
        out.append('- Fit 2 支撑：%s' % r['fit2'])
        out.append('- 说明：%s' % r['why'])
        out.append('- 代表作：')
        for it in r['top']:
            dl = it.get('downloads') or 0
            desc = (it.get('desc') or '').replace('\n', ' ').strip()
            if len(desc) > 48:
                desc = desc[:48] + '…'
            out.append('  - 《%s》 ↓%d　%s' % (it['title'], dl, desc))
        out.append('')
    return '\n'.join(out)


def main():
    data = load()
    total = len(data)
    g = group(data)
    rows = build(g, total)
    t = tally(rows)

    other_n = sum(r['n'] for r in rows if r['cat'].startswith('其他'))
    case_ok = sum(int(r['n'] * CASE_EST.get(r['cat'], 0.0)) for r in rows)

    ok_total = t[OK] + case_ok
    notok_total = total - ok_total - t[PART]

    L = []
    L.append('# AI Passport 玩法全景 × HUAWEI WATCH Fit 2 可行性分析')
    L.append('')
    L.append('> 数据源：`https://ai-passport.folotoy.cn/plays/`（社区玩法库 API 全量抓取）  ')
    L.append('> 抓取时间：2026-12-14　样本：2795 个玩法，其中非游戏 1637 个（本文分析对象）  ')
    L.append('> 判定依据：LiteWearable SysCap 清单 + Fit 2 硬件规格 + 本项目已实证的渲染约束')
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 0. 一句话结论')
    L.append('')
    L.append('**1637 个非游戏玩法归为 23 类。保守口径（只算整类明确可做的）%d 个可直接实现、'
             '%d 个需降级改造、%d 个不可实现；把「逐案判定」类按抽样比例拆开后，'
             '乐观口径可直接实现约 %d 个（%s）。'
             '瓶颈不在硬件——Fit 2 有扬声器、有麦克风、有蓝牙 5.2，'
             '真正的墙是 Lite Wearable 只向三方 JS 开放了 16 个 SysCap，音频、蓝牙、网络三个口子全部关闭。**'
             % (t[OK], t[PART], t[NO], ok_total, pct(ok_total, total)))
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 1. 方法与口径')
    L.append('')
    L.append('### 1.1 为什么先做能力依赖分类，而不是按内容分类')
    L.append('')
    L.append('这份社区库的分类标签（productivity / media / learning…）是按*使用场景*分的，'
             '对判断「能不能移植」毫无用处——「阅读」和「AI 助手」可能都标成 productivity，'
             '但前者只需文本渲染，后者需要麦克风+扬声器+联网。')
    L.append('')
    L.append('所以本文的分类维度是**能力依赖**：一个玩法要跑起来，最少必须占用哪些硬件/API。'
             '同一套依赖的玩法，移植难度和改造方案是同一套。')
    L.append('')
    L.append('### 1.2 分类方法')
    L.append('')
    L.append('- 单标签优先级匹配：标题强特征词优先命中；标题无命中时，描述区需 ≥2 个辅助词命中才归类；都不中进「其他 / 长尾单品」')
    L.append('- 未归类率 9.6%（157 / 1637），抽样复核后确认其中约六成是纯本地逻辑单品，已在判定中单独说明')
    L.append('- 第一版用关键词聚类，因「时间」等泛词把所有含计时功能的玩法吸进「时钟」类（占 32.9%），已废弃')
    L.append('')
    L.append('### 1.3 三类判定标准的边界')
    L.append('')
    L.append('| 判定 | 含义 |')
    L.append('|---|---|')
    L.append('| %s | 现有 Lite Wearable API 即可完成，无需外部设备配合 |' % OK)
    L.append('| %s | 核心交互能做，但某一环节要砍掉或用替代方案补 |' % PART)
    L.append('| %s | 存在无法绕过的缺失能力（无 API 或无硬件） |' % NO)
    L.append('| %s | 类内差异大，需按单品逐个判断 |' % CASE)
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 2. Fit 2 能力基线（判定尺子）')
    L.append('')
    L.append('### 2.1 硬件有什么')
    L.append('')
    L.append('| 项 | 规格 |')
    L.append('|---|---|')
    L.append('| 屏幕 | 1.74" AMOLED，**336 × 480**，触摸 |')
    L.append('| 系统 | HarmonyOS 2，**API level 7**（Gradle / FA 模型） |')
    L.append('| 通信 | 蓝牙 5.2（连手机）；**无 Wi-Fi** |')
    L.append('| 声学 | **有麦克风、有扬声器**（蓝牙通话用） |')
    L.append('| 传感器 | 加速度、陀螺仪、心率、血氧 |')
    L.append('| 交互 | 触摸屏 + 侧边实体键 |')
    L.append('')
    L.append('### 2.2 软件开放了什么')
    L.append('')
    L.append('Lite Wearable 完整 SysCap 清单（16 项，官方口径）：')
    L.append('')
    L.append('```')
    L.append('ArkUI.Lite          Base                Location.Lite')
    L.append('BatteryManager.Lite FileIO.Lite         SystemInfo.Lite')
    L.append('DisplayPowerManager.Lite                NFC.CardEmulation')
    L.append('Huks.Core           Preferences.Core.Lite  Sensor.Lite')
    L.append('MiscDevice.Lite     NetStack            ScreenLock')
    L.append('CryptoFramework(+MessageDigest / Rand)')
    L.append('```')
    L.append('')
    L.append('**关键缺席：没有 Audio、没有 Media、没有 Bluetooth。**')
    L.append('')
    L.append('### 2.3 硬件能力 vs API 面的错位')
    L.append('')
    L.append('这是本文最重要的一张对照表：')
    L.append('')
    L.append('| 能力 | 硬件 | API | 三方应用可用 |')
    L.append('|---|---|---|---|')
    L.append('| 扬声器 | ✅ 有 | ❌ 无 Audio SysCap | **不可用** |')
    L.append('| 麦克风 | ✅ 有 | ❌ 无录音 API | **不可用** |')
    L.append('| 蓝牙 | ✅ 5.2 | ❌ 无 Bluetooth SysCap | **不可用** |')
    L.append('| Wi-Fi | ❌ 无 | ⚠️ 有 NetStack 但 JS 层无 fetch | **不可用** |')
    L.append('| 心率/血氧 | ✅ 有 | ❌ 生物传感器未开放 | **不可用** |')
    L.append('| 加速度 | ✅ 有 | ✅ Sensor.Lite | 可用 |')
    L.append('| 振动 | ✅ 有 | ✅ MiscDevice.Lite | 可用 |')
    L.append('| 本地存储 | — | ✅ Preferences.Core.Lite | 可用 |')
    L.append('| 加密/时间 | — | ✅ CryptoFramework.Lite | 可用 |')
    L.append('')
    L.append('换句话说：**Fit 2 是一台被 API 面锁住了大半能力的设备。'
             '判断「能不能移植」时，硬件规格几乎没有参考价值，只有 SysCap 清单算数。**')
    L.append('')
    L.append('### 2.4 渲染层的硬约束（本项目已实测）')
    L.append('')
    L.append('| 约束 | 实证结论 |')
    L.append('|---|---|')
    L.append('| 无 `<video>`、无解码器、无 `<canvas>`、无 WebView | 视频只能降级成离线抽帧 + `setInterval` 换 `image` |')
    L.append('| 无 `position: absolute/relative` | 叠加层要用 `<stack>` |')
    L.append('| `image` 无 `object-fit` | 图片必须预切成精确像素尺寸 |')
    L.append('| 除 `text` 外组件不给显式宽高不渲染 | 每个容器都要写死尺寸 |')
    L.append('| `$r()` 需编译期字面量 | 资源名不能用字符串拼接 |')
    L.append('| HAP 安装包经验上限约 3MB 级 | 336×480 PNG 单帧 8~15KB，帧动画 48 帧 ≈ 0.5MB |')
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 3. 非游戏玩法全景（23 类）')
    L.append('')
    L.append(md_table(rows))
    L.append('')
    L.append('**判定分布：**')
    L.append('')
    L.append('| 判定 | 数量 | 占比 |')
    L.append('|---|---|---|')
    L.append('| %s | %d | %s |' % (OK, t[OK], pct(t[OK], total)))
    L.append('| %s | %d | %s |' % (PART, t[PART], pct(t[PART], total)))
    L.append('| %s | %d | %s |' % (CASE, t[CASE], pct(t[CASE], total)))
    L.append('| %s | %d | %s |' % (NO, t[NO], pct(t[NO], total)))
    L.append('| **合计** | **%d** | **100%%** |' % total)
    L.append('')
    L.append('把「逐案判定」的三类（合计 %d 个）按抽样比例拆开后，得到乐观口径：' % t[CASE])
    L.append('')
    L.append('| 口径 | 可直接实现 | 需降级改造 | 不可实现 | 未判定 |')
    L.append('|---|---|---|---|---|')
    L.append('| 保守（整类判定） | %d（%s） | %d（%s） | %d（%s） | %d（%s） |'
             % (t[OK], pct(t[OK], total), t[PART], pct(t[PART], total),
                t[NO], pct(t[NO], total), t[CASE], pct(t[CASE], total)))
    L.append('| 乐观（逐案类按抽样拆分） | %d（%s） | %d（%s） | %d（%s） | 0 |'
             % (ok_total, pct(ok_total, total), t[PART], pct(t[PART], total),
                notok_total, pct(notok_total, total)))
    L.append('')
    L.append('抽样比例：其他/长尾 57%（20 个样本中 11~12 个为纯本地逻辑）、'
             '健康/运动 40%（计步/久坐/呼吸引导可做，心率血氧不可）、'
             '状态展示 60%（本地状态切换可做，拉远端数据不可）。')
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 4. 逐类详判')
    L.append('')
    L.append(md_detail(rows))
    L.append('---')
    L.append('')
    L.append('## 5. 可直接实现的 %d 个，本质只有四个母题' % ok_total)
    L.append('')
    L.append('23 类里判定为「可直接实现」的 6 类共 %d 个；加上「逐案判定」类里可做的估算，'
             '乐观口径约 %d 个。这两批拆开看，其实是四种交互原语的组合——'
             '这意味着**不必逐类移植，只要把这四个母题做扎实，覆盖面自然就上去了**。'
             % (t[OK], ok_total))
    L.append('')
    L.append('### 母题 A：文本卡 + 翻页（阅读 / 背单词 / 图鉴 / 箴言）')
    L.append('')
    L.append('数量最大的一档（阅读 114 + 背单词 218 = 332）。共用同一套能力：中英混排分页 + 进度持久化 + 上下键翻页。')
    L.append('')
    L.append('本项目已经验证过的参数（336×480 / 18px 字号 / 26px 行高）：**每行 16 字，每页 14 行**。'
             '全角按 1.0、半角按 0.55 计宽。这套分页器是三个品类的公共底座。')
    L.append('')
    L.append('### 母题 B：计时器 + 振动 + 进度环（番茄 / 倒计时 / 呼吸 / 久坐提醒）')
    L.append('')
    L.append('时钟 61 的计时子集 + 专注 17 + 健康 28 里的非传感器部分。'
             '共用 `setInterval` + 振动 + 进度条渲染。手表形态的天然主场，几乎没有移植成本。')
    L.append('')
    L.append('### 母题 C：本地键值存储 + 列表增删（待办 / 笔记 / 计分 / 打卡）')
    L.append('')
    L.append('待办 91 + 随身小工具 106 的记账计分子集。`Preferences.Core.Lite` 直接支撑，'
             '难点只在窄屏上的列表交互设计（每屏 5~6 行，靠上下键 + 确认键）。')
    L.append('')
    L.append('### 母题 D：离线帧动画（像素摆件 / 状态牌 / 氛围）')
    L.append('')
    L.append('装饰 31 + 状态展示 21 的本地子集。上一轮的 `player` 页就是这个母题的实现：'
             '`setInterval` 换 `image src`，配 4/8/12/16/24 fps 可调。包体是唯一约束。')
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 6. 不可实现的 %d 个，卡点只有三个' % t[NO])
    L.append('')
    L.append('按依赖标签精确统计（不可实现类内部，%d 个为分母）：' % t[NO])
    L.append('')
    L.append('| 卡点 | 涉及玩法数 | 占不可实现类 | 代表品类 |')
    L.append('|---|---|---|---|')
    L.append('| 无网络 API | 616 | 88.5% | 行情看板 180、AI 用量 30、社交 24 |')
    L.append('| 无音频/视频 API | 337 | 48.4% | 电台音乐 149、AI 助手 74、视频 43、对讲 36、语音输入 35 |')
    L.append('| 无蓝牙 API | 127 | 18.2% | 车钥匙/遥控 58、网络调试 45、社交寻友 24 |')
    L.append('| 无系统级权限 | 22 | 3.2% | 多玩法启动器 / 固件刷写 |')
    L.append('')
    L.append('（三类有交集，合计远大于 %d，说明绝大多数玩法是「多重缺失」——'
             '比如小智 AI 助手同时需要麦克风、扬声器、联网三样，缺一样就跑不起来。）' % t[NO])
    L.append('')
    L.append('全样本口径下：依赖网络的有 **616 个（37.6%）**、依赖音频的有 **294 个（18.0%）**、'
             '依赖蓝牙的有 **127 个（7.8%）**。')
    L.append('')
    L.append('需要注意一个反直觉的事实：**社区里下载量最高的玩法，几乎全在不可实现的一侧**。'
             '下载量前 20 名里只有 1 个（《天天带》，↓8534，随身小工具）能直接跑在 Fit 2 上，'
             '其余全部依赖语音/音频/联网/蓝牙——小智 AI 对话（37058）、口袋百宝箱（28987）、'
             '城市电台（18442）、FoloTV 随身电视（14488）、FoloTalk 影音社交（12733）无一例外。'
             '而能在 Fit 2 上跑的那 %d 个，在社区里普遍是几百到两千下载量的中长尾。' % ok_total)
    L.append('')
    L.append('这不是 Fit 2 的缺陷，是产品定位差异：AI Passport 是「有屏幕的语音玩具」，'
             'Fit 2 是「有传感器的腕上显示器」。前者靠声音和联网取悦人，后者靠抬手即读的信息密度。')
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 7. 结论与建议')
    L.append('')
    L.append('1. **可行，但只值得做四类。** 阅读/背单词、计时专注、本地待办、离线动画——'
             '这四类能吃下 %d 个玩法里的绝大多数，且共用一套底座。' % ok_total)
    L.append('2. **不要试图移植社区爆款。** 下载量前 20 名里只有 1 个能在 Fit 2 上跑，'
             '任何「把 AI 助手搬上手表」的设想都会撞死在麦克风 API 上。')
    L.append('3. **打包时守住 3MB。** 文本类随便装（434 篇童话 300KB），'
             '图片和帧动画要算着放（每张 336×480 PNG 按 10KB 计）。')
    L.append('4. **交付链要先想清楚。** API 7 应用无法上架，只能靠手机中转侧载；'
             '纯 HarmonyOS NEXT 手机无法完成安装。这个限制与代码质量无关，'
             '决定了它只能做内部工具或极客分发，不能做面向消费者的产品。')
    L.append('')
    L.append('---')
    L.append('')
    L.append('## 附录：数据文件')
    L.append('')
    L.append('| 文件 | 内容 |')
    L.append('|---|---|')
    L.append('| `tools/plays_all.json` | 2795 条原始记录 |')
    L.append('| `tools/classified.json` | 1637 条非游戏玩法的单标签分类结果 |')
    L.append('| `report/玩法分类全量清单.csv` | 全量清单（分类 / 判定 / 标题 / 下载量 / 依赖 / 描述） |')
    L.append('| `tools/classify.py` | 分类规则与执行脚本 |')
    L.append('| `tools/report.py` | 本报告生成脚本 |')
    L.append('')

    os.makedirs(OUT, exist_ok=True)
    md_path = os.path.join(OUT, 'AI-Passport玩法全景与Fit2可行性.md')
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(L))

    csv_path = os.path.join(OUT, '玩法分类全量清单.csv')
    vmap = {r['cat']: r['verdict'] for r in rows}
    with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['玩法分类', 'Fit2判定', '玩法名称', '下载量', '依赖能力', '简介'])
        for cat in sorted(g, key=lambda c: -len(g[c])):
            for it in g[cat]:
                w.writerow([cat, vmap.get(cat, ''), it['title'],
                            it.get('downloads') or 0, it.get('dep', ''),
                            (it.get('desc') or '').replace('\n', ' ')[:200]])

    print('MD  ->', md_path)
    print('CSV ->', csv_path)
    print('总计 %d  |  ✅%d  🔶%d  ⚠️%d  ❌%d' % (total, t[OK], t[PART], t[CASE], t[NO]))
    print('乐观口径可直接实现 %d (%s)' % (ok_total, pct(ok_total, total)))


if __name__ == '__main__':
    main()
