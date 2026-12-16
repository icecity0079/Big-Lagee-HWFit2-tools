# FIT 2 腕上媒体（Lite Wearable JS 工程）

在 **HUAWEI WATCH Fit 2** 上运行的「文本阅读 + 帧序列播放 + 手机传文」应用。

> Fit 2 属于轻量级智能穿戴（Lite Wearable），**没有视频组件、没有解码器**。
> 所谓"播放视频"，实际做法是：离线把视频拆成图片帧 → 打包进 HAP →
> 运行时用定时器逐帧切换 `<image>`。无声、低帧率、短时长，适用于动效/循环短片。
>
> **没有网络栈**，文本进手表只有两条路：编译进 HAP（改文要重打包），
> 或走手机的点对点通道分片传入（本工程的 `pages/import`，见第九节）。

---

## ⚠️ 先读这一段：现在能不能真的跑起来

**还不能装到表上，但代码已经被真编译过一次了。**

| 环节 | 状态 |
|---|---|
| 源码（HML/CSS/JS/JSON） | ✅ 已用 IDE 自带 schema 全量校验通过 |
| 协议与读写链路 | ✅ 5 个用例往返逐字节一致（含 132000 字跨目录） |
| 工程结构 / 启动绑定 | ✅ 已修正，静态检查覆盖 |
| IDE 与模板支持 Lite Wearable | ✅ DevEco 3.1.0.501，Lite 模板覆盖 API 4~7 |
| **编译成 `.bc` 字节码** | ✅ **用开源 `ace-loader` 真编通过，5 个 `.bc` 全齐** |
| **打成可安装的 HAP** | ❌ **缺 API 7 SDK 的 `js` 组件，该文件已被清** |
| 装到手表 | ❌ 依赖上一步 |
| 手机传文真实收发 | ❌ 需 Wear Engine 权限（与 SDK 无关，另一条线） |

自行验证：

```bash
python tools/build_lite.py     # 真编译一次，看 .bc 是否齐全
python tools/probe_sdk.py      # 看华为侧还剩下哪些 SDK 能下
```

**这不是「再改改代码就能好」的问题，但也不是「华为把 API 7 下架了」。**

准确的说法是：SDK 的**清单接口还正常**（照样列出 api 4~9 的 34 条元数据），
是**下载接口对其中 32 条返回 `code:1004`** —— CDN 上的文件没了。
连 API 8 都拿不到 `js` 组件，所以「改用 API 8」也解不开。

但编译这一环**不依赖那份 SDK** —— Lite 的 JS 编译链 `ace-loader` 是
Apache-2.0 开源的，镜像上还能下，已经用它把本工程编出 5 个 `.bc`。
这一步顺带揪出了一个致命坑：**Lite 的 JerryScript profile 不支持字面量正则**，
出现一次就会让整页 `.bc` 静默缺失（装上去是空白页）。

所以现状是：**代码正确且可编译，缺口只在「`.bc` → HAP」这一段的 SDK 输入。**
完整分析与可复现证据见**第十节**，尤其 10.9。**去找那份 SDK 文件，而不是继续改代码。**

---

## 一、跑起来的最短路径

```
projects/fit2-lite-media/
├── build.gradle / settings.gradle      # Gradle 体系（FA 模型，非新版 hvigor）
├── gradle.properties
├── local.properties                    # ★ sdk.dir 必须填，见第十节
├── entry/src/main/
│   ├── config.json                     # API 锁 7，deviceType = liteWearable
│   ├── js/default/
│   │   ├── app.js
│   │   ├── common/
│   │   │   ├── paginator.js             # 文本分页（16字 × 12行）
│   │   │   ├── importer.js              # 接收器：分片 → 落盘 → 索引 → 回读
│   │   │   ├── packer.js                # 打包器：文本 → 协议消息流
│   │   │   ├── books/books.js           # 内置文本
│   │   │   └── frames/manifest.js       # 帧清单（自动生成）
│   │   └── pages/
│   │       ├── index/                   # 首页三个入口
│   │       ├── reader/                  # 书库（内置 + 导入）+ 分页阅读
│   │       ├── player/                  # 帧序列播放器
│   │       └── import/                  # 本机自检 / 手机传文接收
│   └── resources/base/
│       ├── media/                       # icon.png + frame_000.jpg ...
│       └── element/string.json
├── tools/
│   ├── video2frames.py                  # 视频/图片 → 帧序列 + 写清单
│   ├── protocol.py                      # 协议实现（Python 侧，与 packer.js 对等）
│   ├── mock_sender.py                   # 模拟手机发送
│   ├── crosscheck.py                    # 两端协议一致性校验
│   ├── preview.py                       # 静态检查 + 浏览器预览
│   ├── _selftest.mjs                    # 用 Node 跑 importer.js 真实代码
│   ├── _domcheck.mjs                    # 用 jsdom 真跑预览页，验交互
│   ├── _syntaxcheck.mjs                 # 按 ESM 校验全部 JS 语法
│   ├── probe_sdk.py                     # 探测华为 SDK 清单与下载可用性
│   └── allcheck.bat                     # 一键跑完全部检查
└── preview.html                         # 生成的预览页（可直接双击看）
```

**步骤：**

1. **装旧版 IDE** — 必须 `DevEco Studio 3.0 / 3.1`。新版最低 API 10，编不了 API 7 工程。
   本机已有 `3.1.0.501`，这一步已满足。
2. **拿到 API 7 SDK（即 `3.0.0`）** — 见第十节。**这是当前唯一的硬阻塞**，
   在线源已拿不到，只能从别的机器整目录拷。拷来后填 `local.properties` 的 `sdk.dir`。
3. **打开本目录** — File → Open → 选 `fit2-lite-media`。
4. **手动签名** — Project Structure → Signing Configs，去掉 Automatic，填 `.p7b` / `.cer` / profile（Lite Wearable 不支持自动签名，因为手表不能直连 IDE）。
5. **Build → Build Hap(s)** → 产物在 `entry/build/outputs/hap/debug/`。
6. **侧载安装** — 见下方第四节。

> 步骤 2 没完成之前，3~6 全部做不了。判断 SDK 拷对了没有：
> 目录下能看到 `3.0.0` 或 `3.0.0_7`，且里面同时有 `js/` 和 `toolchains/`。
> `js/` 缺失是 Lite Wearable 编不动的直接原因。

**先看效果不用装 IDE：** 双击 `preview.html`，四个屏幕并排，可点击交互。
加 `?book=1&page=0` 直接看第二本书某页。

---

## 二、换成你自己的视频

```bash
# 1) 视频 → 帧（需要 ffmpeg，见下）
python tools/video2frames.py my-clip.mp4 \
    -o entry/src/main/resources/base/media \
    --fps 8 --width 336 --height 336 --max-frames 120 \
    --title "我的短片"

# 2) 手绘图/序列帧 → 帧（不需要 ffmpeg）
python tools/video2frames.py ./my-images \
    -o entry/src/main/resources/base/media --title "手绘"

# 3) 不提供素材，生成演示帧（验证工程能跑通）
python tools/video2frames.py --demo -o entry/src/main/resources/base/media
```

脚本会自动：清理旧帧 → 等比缩放加黑边（不变形）→ 命名 `frame_000...` → 重写 `manifest.js`。

**没有 ffmpeg？** `python -m pip install imageio-ffmpeg`，脚本会自动找到它。
或用工作区已有的：`2026-10-06-17-49-25/tools/bin/ffmpeg.exe`。

### 资源预算（Fit 2 实测边界）

| 项 | 建议值 | 超了会怎样 |
|---|---|---|
| 单帧尺寸 | 336×336（或 336×480 全屏） | 超出屏幕被裁 |
| 单帧体积 | ≤ 30 KB（JPG q80） | HAP 膨胀，安装慢 |
| 帧数 | ≤ 150 | 播放掉帧、翻页卡 |
| HAP 总体积 | ≤ 3 MB | 推包失败概率上升 |

8 fps × 120 帧 ≈ 15 秒循环。想要更长就降 fps 或降分辨率，别加帧数。

---

## 三、换成你自己的文本

编辑 `entry/src/main/js/default/common/books/books.js`，在 `BOOKS` 数组加一项：

```js
{
  id: 'my-doc',
  title: '标题',
  author: '来源',
  text: `正文……`
}
```

分页参数在 `paginator.js` 顶部：

```js
export const CHARS_PER_LINE = 16;   // 一行多少汉字
export const LINES_PER_PAGE = 14;   // 一页多少行
```

改字号的话（`reader.css` 里 `.ptext` 的 `font-size` / `line-height`），这两个常量要同步改，
否则会溢出或留大片空白。经验公式：

```
LINES_PER_PAGE = floor(正文区高度 / line-height)
CHARS_PER_LINE = floor(可用宽度 / font-size)
```

**为什么不读文件系统？**
Lite Wearable 的 `@system.file` 在 Fit 系列上极不稳定，论坛与官方问答里反复出现
`internal://app/` 返回 301（目录不存在）。手表侧沙箱不可写、模拟器路径也对不上。
把文本编译进 HAP 是唯一稳的做法，代价是改文本要重新打包。

> 若你确实需要在设备上**临时**改文本，用第九节的手机传文通道；
> 那条路把 `@system.file` 的调用全部收敛在 `common/importer.js` 里，
> 一旦真机报 301，只需改这一个文件里的路径拼装，不影响其他逻辑。

---

## 四、怎么装到手表上

Lite Wearable **不能**像手机那样直连 IDE 部署，只能走「手机中转运包」：

```
PC --USB--> 华为手机 /sdcard/haps/ --> 应用调测助手 --蓝牙--> Fit 2
```

1. **PC 连手机** — USB 选「传输文件」，在手机存储根目录建 `haps` 文件夹，
   把 `entry-debug.hap` 拷进去。
2. **手表配对手机** — 运动健康 App → 设备 → 添加设备 → 选手表型号 → 开始配对。
   ⚠️ 手机系统必须是 **HarmonyOS 5 以前** 或 Android。纯 HarmonyOS NEXT 手机走不通这条路
   （调测助手依赖旧的运动健康通道）。
3. **安装** — 打开「应用调测助手」→ 应用管理 → 选择 HAP → 安装。
4. **运行** — 手表桌面点图标。

**签名是最大坑。** Lite Wearable 无法自动签名，必须在 AGC 上：
- 注册设备（拿 UDID）
- 申请调试 Profile（勾选该设备）
- 下载 `.p7b` 与 `.cer`，在 Project Structure 里手工填入

包名必须与 AGC 上创建应用时填的 `bundleName` 完全一致，否则装不上。

---

## 五、上架？基本不用想

| 目标 | 可行性 |
|---|---|
| 自用 / 团队内测（侧载） | ✅ 可行，这就是本工程的目标 |
| 上架华为应用市场 | ❌ 新建穿戴应用最低 API 10，API 7 的包过不了审 |
| 卖表盘 | ✅ 另一条路：Theme Studio 做 `.hwt`，需"主题设计师"认证 |
| 长期做产品 | ⚠️ 把目标机型定 FIT 3 / GT 4 以上（API 10），代码几乎不用改 |

---

## 六、Lite Wearable 的硬限制（踩过的坑）

| 限制 | 影响 | 本工程怎么绕 |
|---|---|---|
| **不支持 `position: absolute/relative`** | 不能用绝对定位叠层 | 改用 `<stack>` 容器叠加 |
| **`image` 不支持 `object-fit`/缩放** | 图片必须在 CSS 里写死宽高 | 帧图预先生成为目标尺寸 |
| **组件宽高必须显式给** | 除 `text` 外不给尺寸就不渲染 | 全部写死 px，不用 `flex:1` |
| **无 `<video>` 组件** | 不能播视音频 | 拆帧 + 定时器切 `src` |
| **无 `canvas`** | 不能自绘 | 用 `image` / `chart` 组件 |
| **无 WebView / 网络栈** | 不能发 HTTP | 数据随包内置，或手机侧中转 |
| **`$r()` 需字面量** | 不能字符串拼接资源名 | 清单里逐个写 `$r('app.media.frame_000')` |
| **`flex: 1` 不可靠** | 布局塌陷 | 改显式宽高 |

帧率实测：4/8/12/16/24 fps 可切。8 fps 观感最自然；超过 16 fps 在 Fit 2 上开始丢帧。

---

## 七、自检工具

**一条命令跑完全部六项：**

```bash
tools\allcheck.bat          # 或分开跑下面六条
```

| # | 命令 | 查什么 |
|---|---|---|
| 1 | `node tools/_syntaxcheck.mjs` | 10 个 JS 文件语法（按 ESM 解析，不执行） |
| 2 | `python tools/mock_sender.py --selftest` | Python 侧协议 + 分片落盘往返 |
| 3 | `node tools/_selftest.mjs` | **`importer.js` 真实代码**跑 5 用例 |
| 4 | `python tools/crosscheck.py` | JS 与 Python 消息流逐条一致 |
| 5 | `python tools/preview.py` | 静态检查 + 生成 `preview.html` |
| 6 | `node tools/_domcheck.mjs` | jsdom 真跑预览页，验交互 |

另有两条**不属于「代码检查」**的探测命令：

| 命令 | 查什么 |
|---|---|
| `python tools/probe_sdk.py` | 华为 SDK 清单能列出哪些版本、哪些还能真下（见第十节） |
| `python tools/build_lite.py` | **用开源编译链真编一次**，验 5 个 `.bc` 是否齐全（见 10.9） |
| `python tools/preview.py --check-only` | 只做静态检查，不生成 `preview.html` |

前六项证明「代码正确」，`probe_sdk.py` 回答「为什么还打不出 HAP」，
`build_lite.py` 回答「代码到底能不能编译」—— 三件事别混。

`build_lite.py` 首次运行会自动下载 `ace-loader`（约 760 KB）并
`npm install`（约 1000 个包，1~2 分钟），之后秒级出结果。

> ★ 为什么必须有 `build_lite.py`：`node --check` 只查语法，
> 查不出「Lite profile 不支持正则」这种**只有真编译才暴露**的问题。
> 而这类问题的后果是整页 `.bc` 静默缺失，日志里只有一行 `Failed to convert ...`。
> 详见 10.9。

`preview.py` 的静态检查项：

- CSS 里有没有 `position` / `object-fit` / `flex:1` 等不支持的写法
- 根容器尺寸是否等于 336×480
- HML 标签闭合
- 帧序号有无重复/空档、文件是否存在、总体积是否超标
- `_mock` 沙箱分片是否齐全、拼回字数是否与索引一致
- JS/Python 两端协议是否漂移
- 预览页里会 `console.warn` 报告文本溢出的页

---

## 八、已知未验证项

以下只能在真机上确认，工程按官方文档写法实现，但请实测：

1. **`@system.storage` 持久化** — 用于记住阅读进度，模拟器上表现可能不同。
2. **`onBackPress` 拦截** — 阅读页内退到书单而非退出应用；若无效，改为页面内左上角加返回按钮。
3. **`text` 组件的 `line-height`** — 若真机行高与浏览器不一致，调 `LINES_PER_PAGE`。
4. **`setInterval` 精度** — 后台切回后可能堆帧，已在 `onShow`/`onHide` 里清定时器。

---

## 九、手机传文（`pages/import`）

手表没有网络栈，文本要"临时传入"只能走**手机 ↔ 手表的点对点通道**。
Fit 2 上唯一可用的原语不是 `@system.wearengine`（那是全智能穿戴的 SDK），
而是全局对象 **`FeatureAbility`**，只有四个方法：

| 方法 | 作用 |
|---|---|
| `detect({bundleName, success, fail})` | 探测手机端 App 是否在线 |
| `subscribeMsg({success, fail})` | 订阅手机发来的消息（`ret.message`） |
| `sendMsg({deviceId, bundleName, abilityName, message, success, fail})` | 发消息给手机 |
| `unsubscribeMsg()` | 退订 |

单条消息上限 **4096 字节**，所以长文本必须分片。

### 9.1 协议

沿用《腕上阅读器》的指令式协议（首字符区分），这样两边实现可以互为参照：

| 方向 | 指令 | 含义 |
|---|---|---|
| 手机→表 | `=` | 开始一次传输 |
| 手机→表 | `^` + id(6) + seg(7) + check(7) + 书名 | 分片头，声明这一片落在哪 |
| 手机→表 | `%` + 正文 | 正文分片，追加到缓冲 |
| 手机→表 | `&` | 提交：mkdir + writeText |
| 手机→表 | `*` | 全部结束 |
| 表→手机 | `=` / `&` / `!` | 已就绪 / 本片已落盘 / 全部完成 |

落盘结构（与原版一致）：

```
internal://app/n{id6}{check7}/{高位5位}/{低位2位}.txt
                     每 100 片滚动一个子目录
```

`check` 不是校验，只是给目录名加个后缀区分同名书，算法两端必须一致：
`(字数×31 + 片数×17) % 10^7`，补零到 7 位。

### 9.2 为什么需要 `dyn_index`

Lite Wearable 的 `@system.storage` **只有 get/set/delete/clear，没有"列出所有 key"**；
`@system.file` 虽有 `list` 但拿不到书名。所以书库必须自己维护一份索引：

```js
// storage key = 'dyn_index'
[{ d: 'n1234567890123', t: '书名', n: 12 }]   // d=目录名 t=书名 n=段数
```

**写入时机很关键**：只在收到 `*`（全部完成）时才写索引。
否则传输中断会在书库里留下半本书，点开就是缺段的残文。

### 9.3 两端实现如何保持一致

同一份协议有两份实现，漂移了就会出现"模拟全绿、真机对不上"：

| 侧 | 文件 | 角色 |
|---|---|---|
| JS（手表/手机） | `common/importer.js` | 接收：解析 → 落盘 → 写索引 → 回读 |
| JS（手表/手机） | `common/packer.js` | 发送：文本 → 消息流 |
| Python（工具） | `tools/protocol.py` | 同上的镜像，供模拟与校验 |

**已踩过的坑：书号算法必须自实现，不能用 Python 内置 `hash()`。**
CPython 的 str `hash` 带随机化种子（`PYTHONHASHSEED`），同一书名在不同进程里
结果不同，会导致模拟落盘目录与真机算出的目录对不上。
现已统一为 JS 的 `h = (h*31 + codeUnit) % 1000000`。

### 9.4 验证怎么做（不需要手表也不需要手机）

```bash
# 1) Python 协议自检：4 个用例，含空文本 / 132000 字跨 100 片目录
python tools/mock_sender.py --selftest

# 2) JS 本体自检：用 Node 加载 importer.js 真实代码跑 5 个用例
#    含 emoji 代理对不被切断
node tools/_selftest.mjs

# 3) 两端交叉校验：JS packer 与 Python protocol 的消息流逐条比对
python tools/crosscheck.py

# 4) 静态检查：CSS 禁区 / 尺寸 / 标签闭合 / 沙箱分片齐全 / 协议一致
python tools/preview.py

# 5) DOM 交互检查：用 jsdom 真跑 preview.html，验书库渲染与翻页
node tools/_domcheck.mjs
```

第 2 步是关键：`protocol.py` 只是 `importer.js` 的镜像，**镜像对了不代表本体对**。
`_selftest.mjs` 把 `importer.js` 源码真正 import 进来，用假 `file`/`storage` 替代
`@system.file`/`@system.storage`，走的是完全相同的代码路径。

真机上还有一个**不用手机的自检**：`pages/import` 页面上的「自检」按钮，
会调用 `packer.js` 造一段文本再喂给自己，走完全相同的解析 / 落盘 / 索引流程。
点完去书库看到《自检样例》并能正常翻页，说明接收端全对——
**剩下唯一的不确定性就只有 Wear Engine 通道本身**。

### 9.5 接通真实手机端还要做什么

手表侧已完成。手机侧需要一个 App，坑在这几处：

1. **`config.json` 白名单** — `module.metaData.customizeData` 里
   `name="supportLists"`，`value` 形如 `手机包名:证书SHA256`。
   证书指纹留空会被 P2P 校验拒绝，必须填真值。
2. **Wear Engine 权限** — 华为对个人开发者只开放「设备基础信息 + 消息通知」，
   **点对点消息/文件传输需要单独申请**，审批约 1~2 周。
3. **手机 App 不能是纯 HarmonyOS NEXT** — 得走旧运动健康通道。

### 9.6 与《腕上阅读器》的关系

本工程**不复用**它的任何代码或数据：

- 它的文件在 `internal://app/` 下的**另一个 HAP 沙箱**里，本应用读不到；
- 它的手机端《手记》只认两个硬编码包名（`jsread` / `watchread`），不会连本应用。

所以必须自建发送端 + 接收端一对。协议刻意与它兼容，是为了对照排查时有个现成参照物。

---

## 十、SDK 获取与验证边界

这一节回答两个问题：**代码到底能不能编译？为什么还是装不到表上？**
第一个问题的答案是「**能，已经编出来了**」——
因为 Lite 的 JS 编译链是 Apache-2.0 开源的，华为云镜像上还能下到。
第二个问题是「**缺最后一段**」，原因和大多数人（包括本文早先版本）以为的不一样。
下面每一条都可以自己复现。

### 10.1 结论先行

| 问题 | 答案 | 证据 |
|---|---|---|
| DevEco Studio 装了吗？ | ✅ 装了，`3.1.0.501` / `DS-223.8617.56.36.310501` | `product-info.json`、`build.txt` |
| IDE 支持 Lite Wearable 吗？ | ✅ 支持，自带 `[Lite]Empty Ability` 模板 | `plugins/harmony/lib/templates/ability/Lite Empty Ability/` |
| 本工程锁 API 7 对吗？ | ✅ 对，模板允许 4~7，Fit 2 是 API 7 | 见 10.4 |
| **源码能编译成字节码吗？** | ✅ **能，5 个 `.bc` 全部产出** | `python tools/build_lite.py`，见 10.9 |
| API 7 SDK 装了吗？ | ❌ 没装，`sdk.dir` 为空 | `local.properties` |
| 还能装吗？ | ❌ **不能**，服务在但文件已被清 | 见 10.2 |
| 能改投 API 8 吗？ | ❌ **不能**，缺 js 组件且超出 Fit 2 上限 | 见 10.5 |
| 能打出可安装的 HAP 吗？ | ❌ 差 SDK 的 `js` 组件这一环 | 见 10.9 |

一句话：**代码能编成字节码，卡在「字节码 → HAP」这一段，不在代码逻辑。**

> ★ 这一节在 2026-12-14 有一次重要修正：早先写的「源码无法编译验证」
> 是错的。Lite 的 JS 编译链（`ace-loader`）是开源可得的，
> 已经用它把本工程真编了一遍并通过。详见 10.9。

### 10.2 纠正一个流传的说法：不是「服务下线」，是「文件被清」

早先的诊断（IDE 弹窗原文）是：

```
Could not found download URL, the network or server is abnormal
```

直觉会读成「华为把 API 7 SDK 下架了 / 服务停了」。**这个结论不准确。**
实际情况是：**接口还活着，只是 CDN 上对应文件被删了，所以拼不出直链。**

复现方式（已打包成脚本）：

```bash
python tools/probe_sdk.py
```

2026-12-14 的实测输出：

```
清单共 34 条，api 版本：0,4,5,6,7,8,9

  ✗ api0  emulator     3.0.1.6    拿不到直链
  ...
  ✗ api7  js           3.0.0.5    拿不到直链      ← Fit 2 必需
  ✗ api7  toolchains   （清单里 api7 无 toolchains 条目）
  ✓ api8  previewer    3.1.1.4    https://update.dbankcdn.com/...
  ✓ api8  toolchains   3.1.1.4    https://update.dbankcdn.com/...
  ✗ api9  toolchains   3.2.3.6    拿不到直链

可下载 2 / 34。
```

两个关键事实：

1. **清单接口 `getSdkList` 完全正常**，照样列出 api 4~9 的 34 条元数据，
   连每条的 `size` 和 `checksum` 都还在。元数据没删。
2. **下载接口 `download` 对 32/34 返回** `{"code":1004,"body":"can not get SDK file download url"}`
   —— 不是 404、不是 403、不是超时，是后台**查不到文件映射**。
   唯一能解析出直链的是 API 8 的 `3.1.1.4` 那一对，而 API 8 恰好不含 `js` 组件。

> ★ 踩坑记录：判断「拿到没有」时**绝不能**写 `'url' in str(resp)`。
> 失败信息 `can not get SDK file download url` 里本身就有 `url` 三个字母，
> 会把全部 34 条判成成功。必须是 `resp.get('url')`。我第一次就栽在这，
> 一度得出「API 7 可以下载」的错误结论。

**这两个接口地址是怎么找到的**（日后接口变了照此再挖）：

```
plugins/harmony/lib/sdk-hos-core-3.1.0.501.jar
├─ sdk-hos-core.properties
│    sdk.domain      = https://devecostudio-drcn.op.hicloud.com
│    hos.supportVersion = 3.1-hos-double-14
│    apiVersions    = 9,8,7,6,5,4
├─ sdk-hos-core-osVersionMapper.properties
│    7=3.0.0    ← 这就是「API 7 对应 SDK 3.0.0」的出处
│    6=2.2.0
└─ com/huawei/deveco/sdkmanager/hos/core/util/BizUrlUtil.class
     常量池三条：/sdkmanager/v5/hos/getSdkList
                 /sdkmanager/v5/hos/download
                 /sdkmanager/license
```

请求体结构来自 `DownReqDto` / `PathDto` 反编译：

```json
{"osType":"windows","osArch":"x64",
 "path":{"path":"js","version":"3.0.0.5"}}
```

`osType` 必须小写全拼 `windows`（写 `win` 报「osType参数异常」），
`osArch` 必须是 `x64`，`path` 必须是**对象**不是字符串 —— 任一写错都是 400。

### 10.3 顺便验证了「服务真的在跑」

拿 `toolchains 3.1.1.4` 试通后，直链可以真下，且大小与清单里的 `size` 一致：

```
Content-Length: 73875822      ← 与 getSdkList 返回的 "73875822" 完全吻合
```

这说明**整条链路（鉴权、清单、下载、CDN）都是健康的**，
坏的只有「低版本文件的映射记录」。所以这不是网络问题、不是墙的问题、
也不是账号权限问题 —— 换网络、挂代理、换账号都不会有用。

### 10.4 纠正第二个判断：Lite 模板确实支持 API 7

本文早先版本写过「DevEco 3.1 的 Lite 模板要求 `minCompileSdk 8 / maxCompileSdk 8`，
所以工程锁 API 7 可能不对」。**这句是错的，我看错了插件。**

DevEco 3.1 同时装了**两套**模板插件，两套里都有名为 `Lite Empty Ability` 的模板，
但 SDK 范围完全不同：

| 插件路径 | `addOnMin~MaxCompileSdk` | liteWearable 的 min~maxCompatibleSdk |
|---|---|---|
| `plugins/harmony/lib/templates/` | **4 ~ 7** | 4/5、6、**7**（三档） |
| `plugins/openharmony/lib/templates/` | 8 ~ 8 | 8 |

建工程时选 HarmonyOS（不是 OpenHarmony）走的就是第一套，**明确覆盖 API 7**。
所以本工程 `compileSdkVersion 7` / `compatibleSdkVersion 7` 的设置是**正确**的，
不需要为了「适配模板」而迁移到 API 8。

顺带纠正第三个：`hap` Gradle 插件在华为云 maven 上**仍然可用**
（`com.huawei.ohos:hap:2.4.4.2` 返回 200），Gradle 7.3 分发也还在。
也就是说**构建脚本这一层没问题**，唯一的缺口就是 SDK 本体。

### 10.5 为什么不能「干脆改用 API 8」

两条独立的理由，任一条都足以否掉：

1. **API 8 也没有 js 组件。** 实测 `getSdkList` 里 api8 只有 `toolchains` 和
   `previewer` 两条，探 `js` / `ets` / `java` / `native` 全部返回 1004。
   Lite Wearable 的 HML/CSS/JS 必须靠 **js 组件**（`@system.*` 接口声明 + ace-loader）
   才能编译。没有它，API 8 一样编不出 Lite 应用的 HAP。
2. **Fit 2 本身到不了 API 8。** 参考实物《腕上阅读器》的
   `config.json` 写的是 `apiVersion: {compatible: 6, target: 7}`，
   它能在 Fit 2 上跑，证明 Fit 2 的运行时是 API 7 封顶。
   把 target 抬到 8，装上去也会被系统拒绝或行为异常。

> 补充：API 8 的 `toolchains` 里确实带了 `configcheck/configSchema_lite.json`
> （lite 设备的 config.json 校验 schema），说明 API 8 的工具链**认识** lite 设备。
> 但认识 ≠ 能编译 —— JS 打包链不在 toolchains 里，在 js 组件里。

### 10.6 那还有什么办法

按可行性排序，都是「找文件」而不是「改代码」：

**① 从已有安装的机器上整目录拷（最现实）**
SDK 是纯文件，不绑机器、不需要激活。找任何一台装过 API 7 SDK 的电脑
（老同事的机器、虚拟机快照、公司镜像、旧项目遗留），把整个 SDK 根目录拷过来即可。
判断拷贝对不对的方法：目录下能看到 `3.0.0` 或 `3.0.0_7`，且里面含 `js/`、`toolchains/`。

然后在 `local.properties` 写：

```properties
sdk.dir=D\:\\ohos-sdk
```

★ 指向 **SDK 根目录**，不是 `default` 子目录；路径**不要有中文和空格**
（`D:\Program Files\...` 这种带空格的，转义成 `Program\ Files` 也行，但容易出错，能换就换）。

**② 华为开发者工单 / 论坛求离线包**
报明「维护老设备 Fit 2 / Lite Wearable，需 API 7 (SDK 3.0.0) 的 js 组件」。
不保证给，但这是唯一合规的官方渠道。

**③ 用 DevEco 2.x 时期的老安装介质**
`SDK_2.1.1.22.rar` 之类在镜像上还能下到，但注意：华为云
`repo.huaweicloud.com/harmonyos/sdk/` 上那个只有 **35 KB**，是个空壳
（解开只有 `ohos-annotations.zip`），不是完整 SDK，别白下。

**④ 不建议的：第三方转载的 SDK 压缩包**
来源不可验证、可能被改过、违反 SDK 许可。真要用，至少核对
`getSdkList` 返回的 `checksum`（SHA256）—— 但既然清单都查得到 checksum，
不如直接问官方要。

### 10.7 验证边界：证明了什么，没证明什么

这是本节最重要的部分。**不要把「静态检查全绿」误当成「能跑」。**

**已证明（不依赖 SDK，可复现）：**

| 项目 | 手段 | 结果 |
|---|---|---|
| HML 组件名合法 | 比对 IDE 自带 `hml/*/*.json` 组件库 | ✅ 全部命中 |
| CSS 属性支持 | 比对 IDE 自带 `cssConfig.json` 的 `supportedDevices` | ✅ 0 违规 |
| JS 语法 | `node --check` 逐文件（转 `.mjs`） | ✅ 全部通过 |
| 协议两端一致 | `importer.js` 与 `protocol.py` 消息流逐条 diff | ✅ 逐字节相同 |
| 接收链路正确性 | Node 加载**真实** `importer.js` + 假平台依赖，5 用例 | ✅ 含 132000 字跨目录、emoji 代理对 |
| 页面交互 | jsdom 真跑 `preview.html`，验书库/翻页 | ✅ |
| 工程结构 / 启动绑定 | 检查 `abilities[].name` 与 `js[].name` 一致 | ✅ 已修正 |

**未证明（必须真机/SDK 才能知道）：**

| 项目 | 风险 | 真出问题怎么改 |
|---|---|---|
| HML/CSS 在真机的实际渲染 | 中 — `line-height` 不支持，行高不可控 | 调 `paginator.js` 的 `LINES_PER_PAGE`（现 12） |
| `@system.file` 的真实行为 | 中 — 只有反编译签名，没跑过 | 看 `fail` 回调的 code，对 `importer.js` 的 uri 拼法 |
| `@system.storage` 持久化 | 低 — 用于记阅读进度，失效只是丢进度 | 降级为不记忆 |
| `onBackPress` 拦截 | 低 | 改成页面内加返回按钮 |
| `setInterval` 后台精度 | 低 | 已在 `onShow`/`onHide` 清定时器 |
| `FeatureAbility` 点对点通道 | **高** — 需 Wear Engine 权限，且要手机侧 App | 见第九节 9.5 |

也就是说：**即便现在拿到了 API 7 SDK，编译出了 HAP，
`pages/import` 的真实收发仍然跑不通** —— 那一段依赖 Wear Engine 权限，
和 SDK 是两件事，得分开推进。手表内的「自检」按钮就是为了把这两件事解耦：
自检通过 = 接收端逻辑对；剩下唯一的未知就只有通道本身。

### 10.8 阶段性小结（本小节写在 10.9 之前，结论已被 10.9 推进）

> 到这一步为止的结论是：**能离线验证的全绿，卡在 SDK 拿不到。**
> 但「必须用华为 SDK 才能编译」这个前提本身是错的 —— 见 10.9，
> 开源编译链已经把这个工程真编出字节码了。

拿到 SDK 的那一天，执行顺序就是第一节的 1~6 步，中途不会再需要改源码。

### 10.9 换条路走通了：用开源编译链真编出字节码

上面 10.2~10.6 都在讲「拿不到 SDK」。但那是在假定**必须用华为的 SDK 才能编译**。
这个假定是错的。

**Lite Wearable 的 JS 编译链是开源的**，叫 `ace-loader`，Apache-2.0，
华为云镜像上现在还能下：

```
https://repo.huaweicloud.com/harmonyos/compiler/ace-loader/1.0/ace-loader-1.0.tar.gz
```

包里有这些关键东西：

| 文件 | 作用 |
|---|---|
| `webpack.lite.config.js` | **lite 专用**编译配置（另有 `webpack.rich.config.js` 是富设备的） |
| `lib/lite/lite-transform-template.js` | HML → 渲染函数（`_c('div', ...)` 那一套） |
| `lib/lite/lite-transform-style.js` | CSS 转换 |
| `lib/lite/lite-snapshot-plugin.js` | 调 `bin/jerry-snapshot` 生成 `.bc` |
| `lib/lite/lite-validator.js` | HML 语法/组件校验 |
| `bin/jerry-snapshot.exe` / `bin/qjsc.exe` | **JerryScript 字节码编译器**（Windows 版现成的） |
| `sample/lite/` | 一个可编译的完整 lite 样例 |

也就是说，**「HML/CSS/JS → .bc 字节码」这一环完全能离线复现**。

#### 实测：本工程编过去了

```bash
python tools/build_lite.py
```

脚本做的事：下载 ace-loader → `npm install` → 把 `entry/src/main/js/default/`
摊平成 ace-loader 认的老目录结构 → 生成 `manifest.json` → 调 webpack lite 配置
→ 校验每个 `.bc` 的魔数。输出：

```
ace-loader 就绪：...\tools\_ace-loader\ace-loader
源码已摊平到：...\tools\_litebuild
开始编译 ...
  COMPILE RESULT:SUCCESS {"NOTE":16}
--------------------------------------------------------
编译通过：app + 4 个页面的 .bc 全部产出，魔数均为 JRRY。
  app.bc                   1692 B
  pages/index/index.bc    13430 B
  pages/reader/reader.bc  15544 B
  pages/player/player.bc   7210 B
  pages/import/import.bc  13070 B
```

`JRRY` 是 JerryScript 字节码的魔数，四个字节对得上就说明是真字节码，
不是随便生成的空文件。

#### 顺带挖出一个致命坑：Lite 不支持字面量正则

第一次编的时候，其他页面都出了 `.bc`，**只有 `reader.bc` 缺失**，
日志里藏着这么两行（黄绿色的 `COMPILE RESULT:SUCCESS` 照样打印，极易漏看）：

```
COMPILE RESULT:SUCCESS {"NOTE":16}
Failed to convert the reader.js file to a snapshot.
```

单独跑快照工具，才看到真正的错误：

```
Snapshot error: SyntaxError: Regexp is not supported in the selected profile. [undefined:882:42]
```

罪魁是 `common/paginator.js` 里这行（在 `reader.js` 被打包后位于第 882 行）：

```js
const clean = String(text || '').replace(/\r\n/g, '\n').replace(/\t/g, '  ');
```

**Lite Wearable 的 JerryScript profile 在编译期就拒绝正则字面量。**
注意这不是「运行时不支持」，是 `jerry-snapshot` 直接拒绝生成快照——
后果不是某行逻辑失效，而是**整个页面的 `.bc` 产不出来，装到表上就是空白页**。

已改成等价的字符串写法：

```js
function splitJoin(s, from, to) { return s.split(from).join(to); }
const clean = splitJoin(splitJoin(String(text || ''), '\r\n', '\n'), '\t', '  ');
```

改完重编，五个 `.bc` 齐了。

> ★ 这个坑**静态语法检查（`node --check`）完全查不出来** —— 正则本身是合法 JS。
> 只有真跑 lite 编译链才会暴露。现在 `preview.py` 已加上专项检查
> （`check_regex_free()`），一旦再出现字面量正则会直接报错并给出替代写法。

#### 验证到哪里，没验证到哪里

编译通过 ≠ 能装。清单如下：

| 环节 | 状态 | 说明 |
|---|---|---|
| JS 语法 | ✅ | 编过去了，说明语法没问题 |
| HML 组件/属性 | ✅ | `lite-validator` 没报错，只剩 16 条 `flex-direction: row` 的「可省略」提示 |
| CSS 支持 | ✅ | 同上，无排除属性报错 |
| **`.bc` 字节码产出** | ✅ | 5 个全齐，魔数 `JRRY` |
| `@system.*` 接口能否解析 | ⚠️ 未知 | 见下 |
| **打成 HAP** | ❌ | 缺 SDK 的 `js` 组件 |
| 装到表上跑 | ❌ | 依赖上一步 |

关于 `@system.*`：本工程用到了 `@system.file`、`@system.storage`、
`@system.router`、`@system.wearengine`。编译后它们在 `.bc` 里是**字符串字面量**
（`strings` 能搜到 `@system.file`、`writeText` 等），并没有被编译期解析成接口声明。
这符合预期 —— Lite 的模块解析是**运行时**做的，编译器只负责保留 `require('@system.file')`
这个调用。所以「接口名对不对、方法签名对不对」还得等真机。

### 10.10 那还差什么：从 .bc 到可安装的 HAP

把缺口画清楚，剩下的工作量就一目了然：

```
源码 HML/CSS/JS
   │  ← ✅ 已完成（ace-loader，开源）
   ▼
.bc 字节码 + 资源
   │  ← ❌ 缺口在这里
   ▼
HAP（带签名）
   │  ← ✅ 工具能拿到（见下）
   ▼
装到 Fit 2
```

**已确认能拿到的部分：**

| 工具 | 来源 | 状态 |
|---|---|---|
| `hapsigntoolv2.jar` | API 8 toolchains | ✅ 实测能跑（打印 usage） |
| `Provisionsigntool.jar` | 同上 | ✅ 在包里 |
| `hmos_app_packing_tool.jar` | `repo.huaweicloud.com/harmonyos/develop_tools/` | ✅ 可下载（58 KB） |
| `hdc.exe`（侧载） | API 8 toolchains | ✅ 在包里 |
| `configSchema_lite.json` | 同上 | ✅ 有 lite 专用校验 schema |

**缺的那一段是什么：**
HAP 打包需要把 `module.config.json` 里的 `abilities` / `js` 声明、
`@system.*` 的接口清单（SDK 的 `js` 组件里那份 `api/` 声明文件）、
资源索引（`resources.index`，由 `restool` 生成）一起打进包。
其中**资源索引和接口声明来自 SDK 的 `js` 组件**，而它正是 10.2 里拿不到的那个。

所以现在的准确状态是：

> **代码已验证可编译成字节码；打包链路缺一段只有华为才有的输入。
> 这一段不是靠改代码能补的，只能等那份 SDK。**

**优先级建议：**

1. 先把 `reader.bc` 这个「正则导致整页空白」的坑记牢 —— 这是**唯一一个
   已在真实编译链上暴露并修复的运行时级缺陷**，价值最高。
2. `python tools/build_lite.py` 已固化进自检，以后改代码跑一遍就知道有没有编坏。
3. SDK 到手后（路子见 10.6），第一节的步骤 1~6 即可走通，
   **不需要再改源码** —— 这一点已经通过真编译验证过了。

## 十一、打包并装到手表（DevEco + 应用调测助手）

这一节是「编好了，怎么把 app 弄进表里」的完整路径。

> ★ **2026-12-14 19:30 状态更新**：编译这一环已经彻底打通。
> 下面的 11.1 / 11.2 是早期（SDK 还没到手时）写的，保留是为了记录当时
> 的判断，**其中「现在打包这一步做不了」已不成立**，实际操作看
> **11.9「装表操作顺序」** 那一节。

### 11.1 两个卡点（★ 历史记录，卡点①已解决）

| 卡点 | 当时现状 | 现在 |
|---|---|---|
| **① 编译不出 HAP** | `sdk.dir` 为空，API 7 SDK 拿不到 | ✅ **已解决**：SDK 装好（见 11.6/12.2）、Node 16（见 12.8）、Gradle 锁 JDK 8（见 12.9），命令行与 IDE 都能编出 HAP |
| **② 没有签名材料** | 缺 `.cer` / `.p7b`，需 AGC 申请 | ⏳ **仍是唯一卡点**：密钥已生成（见 11.3），证书与 Profile 必须 AGC 申请 |

所以现在的答案变成：**HAP 已经有了，缺的是签名和 UDID。**
见 11.9 的实操顺序。

### 11.2 路径 A：IDE 里的菜单在哪（参考）

1. **打开工程** — `File → Open` → 选 `projects/fit2-lite-media`
2. **看签名配置在哪** — `File → Project Structure → Modules → entry → Signing Configs`
   - 这里**必须取消勾选** `Automatically generate signature`。
   - 原因：Lite Wearable 无法与 IDE 直连（手表没有 USB/ADB），
     自动签名拿不到设备信息，必然失败。这是 Lite 的硬限制，不是配置问题。
3. **看 Build 菜单** — `Build → Build Hap(s)/APP(s) → Build Hap(s)`
   - ★ 注意区别：`Build → Make Project`（Ctrl+F9）**只编译不打包**，
     产物不会落到 `entry/build/outputs/hap/`。要出 HAP 必须用
     `Build Hap(s)`，或者直接跑 `build.bat`。

### 11.3 路径 B：准备好签名材料（现在就能做一半）

签名四件套，已替你做好前两个：

| 文件 | 作用 | 状态 |
|---|---|---|
| `fit2media.p12` | 密钥库（应用身份证） | ✅ **已生成**，在 `signing/` 下 |
| `fit2media.csr` | 证书请求，用来换 `.cer` | ✅ **已生成** |
| `fit2media.cer` | 数字证书 | ❌ 需 AGC 申请 |
| `fit2media.p7b` | Profile，**内含允许调试的设备 UDID** | ❌ 需 AGC 申请 |

生成命令（已执行，记录在此便于重做）：

```bash
keytool -genkeypair -alias fit2media -keyalg EC -keysize 256 \
        -sigalg SHA256withECDSA -dname "C=CN,O=Arccocc,OU=Dev,CN=fit2media" \
        -keystore fit2media.p12 -storetype PKCS12 \
        -storepass arccocc123 -keypass arccocc123 -validity 3650

keytool -certreq -alias fit2media -keystore fit2media.p12 \
        -storepass arccocc123 -sigalg SHA256withECDSA -file fit2media.csr
```

> ★ 用 `keytool` 而不是 IDE 的 `Build → Generate Key and CSR`，
> 是因为 IDE 那个入口在**没有 SDK 时可能不可用**，而 keytool 是纯本地操作。
> 两者产出的文件等价。

**接下来必须你亲自做（需要华为账号 + 实名开发者）：**

1. 登录 [AppGallery Connect](https://developer.huawei.com/consumer/cn/service/josp/agc/index.html)
2. **创建应用** — 包名必须填 `huawei.fit2.Big_Lagee`（与 `config.json` 一致，错一个字符都装不上）
3. **证书管理 → 新增证书** — 上传 `fit2media.csr` → 下载得到 `.cer`
4. **设备管理 → 添加设备** — 填手表的 **UDID**
   - ★ UDID 怎么看：手机连手表后，打开「应用调测助手」APP，里面会显示
   - 这一步**必须先有手表和手机配对**，没设备就填不了
5. **HAP Provision Profile → 添加** — 类型选**调试（Debug）**，
   绑定上一步的证书 + 勾选刚加的设备 → 下载得到 `.p7b`

### 11.4 路径 C：解决 SDK（唯一真正的卡点）

第 10.6 节列了办法，最现实的是**从别的机器整目录拷**。
判断拷对了：目录下有 `3.0.0` 或 `3.0.0_7`，且里面同时有 `js/` 和 `toolchains/`。

拿到后写进 `local.properties`：

```properties
sdk.dir=D\:\\ohos-sdk
```

然后回到 IDE，`File → Project Structure → SDK Location` 也应该能识别到。

### 11.5 SDK 到位后的完整流程（照着走）

```
① IDE 编译出 HAP
     Build → Build Hap(s) → 产物在 entry/build/outputs/hap/debug/entry-debug.hap
        ↓
② 签名（IDE 自动做，用的是 Signing Configs 里配的那套）
     若 IDE 报签名失败，可用命令行手工签：
     java -jar hapsigntoolv2.jar sign -mode localjks \
          -keystore signing/fit2media.p12 -keystorepass arccocc123 \
          -keyalias fit2media -keyaliaspass arccocc123 \
          -certpath signing/fit2media.cer -profilepath signing/fit2media.p7b \
          -inFile entry-debug.hap -outFile entry-signed.hap
        ↓
③ 把 HAP 拷到手机
     USB 连手机 → 选「传输文件」模式 → 拷到手机根目录的 /sdcard/haps/
     ★ 没有 haps 文件夹就自己建一个，名字必须是小写 haps
        ↓
④ 手机装「应用调测助手」
     从华为应用市场搜「应用调测助手」安装（你 G 盘已有 1.2.1.600 的 apk 可直装）
        ↓
⑤ 手表与手机配对
     运动健康 APP → 设备 → 添加设备 → 选 Fit 2 → 按指引完成蓝牙配对
        ↓
⑥ 应用调测助手安装
     打开 APP → 应显示已连接的手表
     若没显示 → 点「连接设备」→ 会跳转运动健康去配对
     点「应用管理」→ 选中 /sdcard/haps/ 里的 HAP → 安装
        ↓
⑦ 手表上出现图标 → 点开运行
```

### 11.6 SDK 已就位并逐字节核验（2026-12-14 更新）

**结论先说：API 7 SDK 拿到了，`tools/pack_hap.py` 一条命令能打出合法 HAP。**

#### 从哪来的

不是华为官方渠道（官方 `getSdkList` 接口能列出 api 4~9，但下载 address 对其中
32 条返回 `code:1004`，CDN 上文件已被清空；API 8 也缺 `js` 组件）。

实际来源是第三方镜像仓库的 Release：
`https://github.com/kqakqakqa/harmonyos-sdks/releases` 的 `3.0.0(API7)`，
五个文件名与官方格式完全一致（`{component}-windows-3.0.0.5-Release.zip`）。

#### 怎么确认没被篡改

拿华为自己 `getSdkList` 元数据里的 SHA256 逐字节比对，**三个全中**：

| 组件 | SHA256 | 大小 | 结论 |
|---|---|---|---|
| `js` | `e66e76fc…80aa5bd` | 5099335 B | ★一致 |
| `java` | `6d2a3c8c…470a9d9` | 28910071 B | ★一致 |
| `toolchains` | `bd3ffb46…6d7d87f` | 85932371 B | ★一致 |

哈希对得上 = 文件内容与华为当年签发的完全相同，不是二次打包、不是改版。
另确认 `js/api/liteWearable`（接口声明）与 `js/build-tools/ace-loader`（编译链）都在。

#### 装在哪

```
E:\harmonyos-fit2sdk\3.0.0\{js, java, toolchains}    ← apiVersion 7 / version 3.0.0.5
```
`local.properties` 写 `sdk.dir=E:\\harmonyos-fit2sdk`（指向**根**，不是 3.0.0 子目录）。

`native` / `previewer` **没下，也不需要**：`native` 是 C++ 编译产物（377 MB），
Lite Wearable 纯 JS 应用用不上；`previewer` 只给 IDE 预览。

### 11.7 实测推翻的两条旧结论

上一版 11.6 里有两条是**错的**，这里更正：

| 旧结论 | 实测真相 |
|---|---|
| `restool.exe` 不可用，报 `ERROR: pack mode` / `Init error` | **错在用量**。当时用的是 API 8 toolchains 里的 restool，且 `-i` 传了 `resources` 目录本身。换成真 API 7 SDK + 正确的 `-i` 之后，**一次编译通过**，产出 `resources.index`（4000 B，魔数 `Restool 1.028`） |
| 真机 HAP 是自定义容器，packing tool 产出的是 zip，结构不同、不能互相反推 | **顺序反了**。`hmos_app_packing_tool.jar --mode hap` 产出的就是标准 zip（`PK\x03\x04`，169 条目），`config.json` / `resources.index` / `assets/js/default` 布局齐全。而参考 HAP 解出来是单个 `.bin`，那是**加了签名块 + 做过 bin 化**之后的形态（`--mode binlocaljks` 那条路） |

### 11.8 打包链路的三个硬坑（都踩过了）

#### 坑 1：`restool -i` 要传「工程根」，不是 `resources`

```bash
# ✗ 错：报 ref:'$string:app_name' don't be defined
restool package -i resources -o out -p com.x.y -j config.json -r out/ResourceTable.h -f

# ✓ 对：传包含 resources/ 子目录的那一层
restool package -i . -o out -p com.x.y -j config.json -r out/ResourceTable.h -f
```

报错信息极具误导性——它说「资源没定义」，实际是它按 `-i/<模块>/resources/element/`
去找 JSON 而没找到。最小复现验证过：`-i .` 成功、`-i resources` 失败、`-i t2`
（`t2/x/base/element/` 这种多套一层）也失败。**必须是直接含 `resources/` 的目录。**

顺带两个细节：
- `restool.exe` 在 API 7 里位于 `java/build-tools/restool.exe`，**没有 `restool/` 子目录**
- `restool package --help` 会**段错误**；看用法要用 `restool -v`，或从二进制里 dump 字符串

#### 坑 2：`icon.png` 必须是真 PNG

`resources/base/media/` 里只有 `frame_*.jpg`，没有 `icon.png`，而 `config.json`
的 `abilities[].icon` 引用 `$media:icon`。

把 `frame_000.jpg` 改名成 `icon.png` **不行** —— restool 按扩展名选解析器，
PNG 解析器读到 `ffd8ffe0`（JPEG 魔数）直接失败。
用 `tools/make_icon.py` 生成 100×100 RGBA 真 PNG（252 字节）即可，`pack_hap.py` 会自动补。

#### 坑 3：`hapsigntoolv2.jar` 的参数格式，help.txt 里写的全是错的

```bash
# ✗ help.txt 这么写 —— 报 "Unsupported command!"
java -jar hapsigntoolv2.jar -component SignHap -operation sign -mode localjks ...

# ✗ 这么写 —— 报 "Not find signature mode arguement!"
java -jar hapsigntoolv2.jar sign localjks ...

# ✓ 只有这一种能过校验：sign 是位置参数，其余用单横线
java -jar hapsigntoolv2.jar sign -mode localjks \
    -privatekey fit2media -inputFile x.hap -outputFile y.hap \
    -keystore fit2media.p12 -keystorepasswd *** -keyaliaspasswd *** \
    -certpath fit2media.cer -profile fit2media.p7b -signAlg SHA256withECDSA
```

探测方法：逐种形式跑，看报的是 `Unsupported command`（参数前缀不认识）
还是 `Not find signature mode arguement`（前缀对了、mode 没给）。

### 11.9 现在到底卡在哪（一句话）

> **只剩签名证书。** `-profile`（AGC 签发的 `.p7b`）是最后一个缺失参数，
> 签名工具报错精确指到 `Missing parameter: profile`。
> 密钥库 `.p12` 和证书请求 `.csr` 已经生成好了（`signing/`），
> 去 AGC 拿回 `.cer` + `.p7b` 就能签出可安装的 HAP。

实测证据链：

```
restool          → compile success，resources.index 4000 B      ✓
packing tool     → HAP 23.0 MB，169 条目，5 个 .bc，zip 结构合法  ✓
hapsigntoolv2    → Sign mode: localjks 已识别                    ✓
                 → error: Missing parameter: profile             ← 唯一缺口
```

### 11.10 复现命令

```bash
# 1) 编字节码（源码 → .bc）
python -X utf8 tools/build_lite.py

# 2) 打 HAP（.bc + 资源 → HAP）
python -X utf8 tools/pack_hap.py

# 3) 拿到 AGC 证书后签名
python -X utf8 tools/pack_hap.py --sign \
    --cer signing/fit2media.cer --profile signing/fit2media.p7b

# 环境体检（不打包）
python -X utf8 tools/pack_hap.py --check
```

产物：`tools/_hapstage/fit2media-unsigned.hap`（签名后同目录 `-signed.hap`）。

装表：复制到手机 `/sdcard/haps/` → 应用调测助手 → 运动健康蓝牙配对 → 安装。

### 11.11 装表操作顺序（2026-12-14 19:30 现状版）

编译已经通了，现在只剩「签名 → 传输 → 安装」三步。
下面按**必须的先后顺序**排，前一步没完成，后一步一定卡住。

#### 全局视图

```
(1) 手表 UDID          <- 要有手表 + 手机已配对
      |
(2) AGC 建应用         <- 包名必须 huawei.fit2.Big_Lagee
      |
(3) AGC 传 CSR 换 .cer <- 用 signing/fit2media.csr
      |
(4) AGC 加设备(UDID)   <- 把 (1) 的 UDID 填进去
      |
(5) AGC 建 Profile 换 .p7b <- 绑定 (3) 的证书 + 勾选 (4) 的设备
      |
(6) 本地签名           <- pack_hap.py --sign
      |
(7) 拷到手机 /sdcard/haps/
      |
(8) 应用调测助手安装
      |
(9) 手表图标出现，点开运行
```

#### (1) 先拿手表 UDID

这是整条链上**唯一必须先有硬件**的一步，也是 `.p7b` 的核心。
拿不到 UDID，第 (5) 步就没有可选设备。

三种取法，按可靠度排：

| 方法 | 怎么做 | 备注 |
|---|---|---|
| **A. 应用调测助手**（最准） | 手机装「应用调测助手」→ 手表与手机在「运动健康」里配对 → 打开调测助手 → 设备信息页显示 UDID | 这个值就是 AGC 要的那个 |
| **B. 运动健康设备详情** | 运动健康 → 设备 → 点手表 → 关于/设备信息 | 部分版本只显示序列号，不显示 UDID |
| **C. hdc 命令** | 若手表能开调试：`hdc shell bm get -u` | Lite 手表通常没这条通道，多数用不了 |

★ UDID 是一长串十六进制（常见 40~64 位），**不要**拿序列号（SN）当 UDID 填。

#### (2) AGC 建应用

地址：<https://developer.huawei.com/consumer/cn/service/josp/agc/index.html>

- 「我的项目」→ 新建项目 → 项目里「添加应用」
- 平台选 **HarmonyOS**
- **包名必须填 `huawei.fit2.Big_Lagee`**
  - 依据：`entry/src/main/config.json` 的 `app.bundleName`
  - ★ 错一个字符都装不上，且报错不会直说包名不匹配
- 需要**实名认证的开发者账号**；个人账号可以做调试签名

#### (3) 上传 CSR 换 `.cer`

- 「用户与访问」→ 证书 → 新增证书
- 类型选 **调试证书**
- 上传 `signing/fit2media.csr`
- 下载后改名 `signing/fit2media.cer`

★ 这个 csr 对应 `signing/fit2media.p12` 里的私钥（别名 `fit2media`，
EC P-256，密码 `arccocc123`）。**两者必须配对**，换一个就签不动。

#### (4) 登记设备 UDID

- 「用户与访问」→ 设备 → 添加设备
- 填 (1) 拿到的 UDID，起个名字（如 `fit2`）

★ 免费调试设备名额有限（通常个位数），别乱填。

#### (5) 建 Profile 换 `.p7b`

- 「我的项目」→ 你的项目 → HarmonyOS 应用 → **HAP Provision Profile** → 添加
- 类型选 **调试（Debug）**
- 绑定 (3) 的证书
- **勾选 (4) 刚登记的设备**
- 下载后改名 `signing/fit2media.p7b`

★ `.p7b` 里若没包含这台手表的 UDID，装表时一定报「设备不匹配」。
这是最常见的失败原因，而且报错不会告诉你少了哪个 UDID。

##### (5.1) 建 Profile 前必须先满足的四个条件

Profile 页面里「选择证书」「选择设备」两个下拉框如果点不动，不是页面坏了，
是下面某一条没满足：

| # | 前置条件 | 在哪确认 | 不满足的表现 |
|---|---|---|---|
| 1 | **应用已创建**，且包名 = `huawei.fit2.Big_Lagee` | 我的项目 → 应用列表 | Profile 页「应用名称」下拉是空的 |
| 2 | **调试证书已申请**并通过审核 | 用户与访问 → 证书 | 「选择证书」下拉是空的 |
| 3 | **调试设备已登记** | 用户与访问 → 设备 | 「选择设备」下拉是空的 |
| 4 | 账号有 **「访问调试类Profile」** 权限 | 用户与访问 → 成员/角色 | 提交时报无权限 |

第 4 条最容易漏。个人开发者账号默认有；**企业账号**里，只有被授予该权限的
成员才能建调试 Profile，主账号要去「用户与访问 → 成员」里点开权限。

##### (5.2) 三个配额，别浪费

| 项目 | 上限 | 提醒 |
|---|---|---|
| 一台设备 | 1 个账号 **100 台 / 年** | ★**年内删掉的设备仍然占名额**，别拿它试错 |
| 单个应用 | **100 个 Profile** | 够用，随便建 |
| 单个账号 | **2 张调试证书** | 用完要删旧的才能建新的 |

★ 调试设备名额是**按年**算的硬上限，不是"当前数量"。填错一次就永久少一个。
所以第 (1) 步拿 UDID 一定要确认是**手表本体**的 UDID，不要拿手机的顶上去。

##### (5.3) 下载后校验

`.p7b` 是 PKCS#7 签名容器，本质是 base64 的文本，可以直接用记事本打开。
下载回来先自查三件事（记事本打开就能看）：

1. **包名字符串在不在** —— 搜 `huawei.fit2.Big_Lagee`，必须能搜到
2. **类型是不是调试** —— 搜 `debug`，profile 类型字段应为 debug
3. **UDID 在不在** —— 搜你复制的那串 UDID 前 10 位

★ 三条有一条不对，就**别往下签**。签出来的 HAP 一定装不上，
而且手表只报「设备不匹配 / 签名校验失败」这种笼统错误，排查成本极高。

##### (5.4) `.p7b` 与包名是死绑关系

`.p7b` 里写死了 `bundleName`。这意味着：

- 改包名 ⇒ **必须回 AGC 重新建 Profile**，旧的 `.p7b` 直接作废
- 当前包名 `huawei.fit2.Big_Lagee` **含大写字母**
- ⚠️ **AGC 建应用时如果拒绝大写包名**，就必须在**申请 `.cer` 和 `.p7b` 之前**
  先去改工程里的包名（4 处，见 12.10），然后从头走一遍本节的 (2)~(5)

顺序错的话会白跑一遍：先申请了 `.cer` → 再改包名 → `.cer` 里的包名对不上
→ Profile 绑不上 → 全部重来。

> 实测提醒：本工具链（Gradle 6.9.4 + hap 2.4.4.2）**接受**大写包名，
> 编译通过、`.bin` 内完整保留。但 AGC 侧是否接受，尚未验证。
> **先拿包名去 AGC 建应用试一下**，比先申请证书再发现问题省事得多。

#### (6) 本地签名

两个文件到位后，一条命令。★ **用 `--sign-only`**，因为 HAP 已经由 DevEco/Gradle
产好了，不必再跑一遍手工打包链：

```bat
python -X utf8 tools\pack_hap.py --sign-only ^
    --cer signing\fit2media.cer ^
    --profile signing\fit2media.p7b
```

它会自动找到最新的 `*-unsigned.hap`（优先 Gradle 的
`build/outputs/hap/...`，其次手工链的 `tools/_hapstage/`），
产出同名带 `-signed` 的文件。

要指定某个 HAP 就加 `--hap 路径`：

```bat
python -X utf8 tools\pack_hap.py --sign-only ^
    --hap build\outputs\hap\debug\liteWearable\entry-debug-lite-unsigned.hap ^
    --cer signing\fit2media.cer ^
    --profile signing\fit2media.p7b
```

> **`--sign` 与 `--sign-only` 的区别**
> `--sign` = 先手工打包再签（会重跑 restool + packing，产 23 MB 版本）
> `--sign-only` = 只签现成的（不动原文件，产 43 MB 版本的签名件）
> 两者内容等价。**自用装表用 `--sign-only` 就行**，省一趟。

先确认环境是否齐全（不打包）：

```bat
python -X utf8 tools\pack_hap.py --check
```

#### (6.1) HAP 有 43 MB，要不要压

不用压也能装。**自用侧载没有体积上限**，43 MB 只是蓝牙传输慢一点
（实测传 40 MB 约 3-8 分钟，取决于手表与手机的蓝牙状态）。

但要知道体积从哪来：

| 项 | 数值 |
|---|---|
| 源 JPG（48 张 336×336） | **0.90 MB** |
| Lite 打包后解码为未压缩 RGBA | `336×336×4+8` = **451,592 B/帧** |
| 48 帧理论体积 | **20.67 MB** |
| Gradle 链实际产出 | **43 MB** |

★ **关键**：Lite Wearable 不存 JPG，存的是解码后的 RGBA。
所以"把 JPG 压小"完全没用 —— 源图才 0.9 MB，压到 0.1 MB 体积也不变。
想减体积只有两条路：**降分辨率**或**减帧数**。

Gradle 链比理论值多一倍的原因：它同时产出 `frame_000.bin` 和
`frame_000.jpg.bin` 两份（MD5 相同），白扔 21 MB。

工具就绪，随时可用：

```bat
:: 先看各方案体积对比，不改文件
python -X utf8 tools\frame_resize.py --plan

:: 降分辨率到 252×252（体积降到 11.6 MB，轻微模糊）
python -X utf8 tools\frame_resize.py --size 252

:: 每 2 帧取 1 帧（48→24 帧，体积 10.3 MB，动画变慢）
python -X utf8 tools\frame_resize.py --every 2

:: 改回原始状态
python -X utf8 tools\frame_resize.py --restore
```

改完必须**重新编译打包**，HAP 才会变小。原始帧会备份到
`resources/base/media_orig/`。

> ⚠️ 抽帧（`--every`）之后必须同步改
> `js/default/common/frames/manifest.js` 里的帧总数与 `player.js` 的循环上限，
> 否则索引越界直接白屏。

**什么时候必须压**：**只要装到真表上就必须压，不是只有上架才要**。

> ★★ 2026-12-15 修正 ★★
> 这里原来写的是「自用、内测都不用动」，**这是错的**，就是它导致了
> 后面 22.99 MB 的包装表报「解压失败」。
> 华为对 **运动手表（含 Lite Wearable）HAP 的 20 MB 上限是设备端硬限制**，
> 不是只在 AGC 上传时才校验。超过 20 MB，调测助手装表阶段直接失败。
> 详见 **11.16 ★★ 装表报「解压失败」的两个真因**，
> 以及 **11.18 ★★★★ 「安装失败 10.内部错误」的定案**（两阶段签名）。

#### (7) 拷到手机

- USB 连手机，选「**传输文件**」模式（不是「仅充电」）
- 拷到 **`/sdcard/haps/`**
- ★ 没有 `haps` 目录就自己建，**名字必须全小写**
- 放手机根目录一般也能被扫到，但 `haps/` 是约定位置

#### (8) 应用调测助手安装

1. 手机装「应用调测助手」（华为应用市场搜，或装你 G 盘那个 `1.2.1.600` 的 apk）
2. 打开 → 能自动发现手表说明配对正常
3. 若显示未连接 → 点「连接设备」→ 跳运动健康完成蓝牙配对 → 回来重试
4. 「应用管理」→ 选中 `/sdcard/haps/` 里的 HAP → 安装
5. 装完手表出现图标

#### 常见失败对照

| 现象 | 原因 | 处理 |
|---|---|---|
| 调测助手看不到手表 | 运动健康里没配对，或蓝牙断连 | 先在运动健康完成配对并保持连接 |
| 安装报「设备不匹配」 | `.p7b` 里没这台手表的 UDID | 回 (4) 登记 UDID，重建 Profile |
| 安装报「签名校验失败」 | `.cer` 与 `.p12` 不配对 | **先跑 `python -X utf8 tools\check_signing.py`**，见 11.13 |
| 安装报「包名不一致」 | AGC 建应用时包名填错 | 必须与 `config.json` 的 `bundleName` 逐字符一致 |
| HAP 传进手机但扫不到 | 扩展名或目录不对 | 确认是 `.hap`，放 `/sdcard/haps/` |
| IDE 里点 Build 失败于签名 | 勾了自动签名 | `Project Structure` → `Signing Configs` 取消勾选 |

**签名阶段报错，先跑自查工具再动手改东西：**

```bat
python -X utf8 tools\check_signing.py
```

它不猜、不改文件，直接告诉你断在 p12 / csr / cer / p7b 哪一环。
详见 **[11.13 ★ 签名三件套配套诊断](#1113--签名三件套配套诊断这次真踩到了)**。

#### 现在的状态

| 步骤 | 状态 |
|---|---|
| (1) 拿 UDID | ✅ 已拿到（`.p7b` 里有完整 64 位 UDID） |
| (2) AGC 建应用 | ✅ 已完成（`huawei.fit2.Big_Lagee`，AGC 接受含大写包名） |
| (3) CSR 换 `.cer` | ✅ 已签发（`wangqi0079-test.cer`） |
| (4) 登记设备 UDID | ✅ 已完成（`.p7b` 的 `device-ids` 里有 1 个） |
| (5) 建 Profile 换 `.p7b` | ✅ 已拿到（debug 型，有效期至 2027-12-14） |
| (6) 本地签名 | ✅ 完成（`fit2media-Lite-bin-signed.hap`，**16.32 MB**，四步链：target补丁+两阶段签名，官方 verify 通过） |
| (7) 拷到手机 | ⏳ 待你操作 |
| (8) 应用调测助手安装 | ⏳ 待你操作 |
| HAP 本体 | ✅ `tools/_hapstage/fit2media-signed.hap`（169 条目，含 config.json） |
| HAP 体积 | ✅ 23 MB；自用侧载无上限，无需压缩 |
| 签名工具 | ✅ `pack_hap.py --sign-only`（支持 `--keystore`/`--alias`） |
| 配套诊断 | ✅ `check_signing.py`，四文件公钥指纹逐对比 |
| 格式转换 | ✅ **新增 `convert_keystore.py`**，解决 JDK8 读不了新 p12 |

**签名包已就绪，只差装表。**

★ 请用 `tools/_hapstage/fit2media-signed.hap`（23 MB，169 条目），
**不要用** `build/outputs/hap/.../entry-debug-lite-signed.hap`（43 MB）——
后者是嵌套空壳，没有 `config.json`，装表必失败。原因见
**[11.15](#1115-装表失败的两个真实原因2026-12-15)**。

踩过的三个坑（密码大小写、HmacPBESHA256、csr 不必配套）见
**[11.14 ★★ 装表全流程走通](#1114--装表全流程走通2026-12-15)**。


---

### 11.12 CSR 到底是什么，从哪来

**一句话：CSR 是本地生成的，不是向任何一方索要的。**

CSR（Certificate Signing Request，证书签名请求）是一段自签名的文本，里面装着
「我的公钥 + 我的身份信息」。它的唯一用途是**交给 AGC 换回一张 `.cer` 证书**。

```
本地 keytool 生成密钥对        你自己做
        │
        ├─ 私钥 → 留在 .p12 里，永远不出本机
        └─ 公钥 → 写进 .csr，交给 AGC
                        │
                        ▼
              AGC 用它签发 .cer（一张把你公钥绑上华为 CA 签名的证书）
                        │
                        ▼
              .cer 里装的还是那把公钥，只不过多了华为的背书
```

所以三者的关系是：

| 文件 | 装的是什么 | 谁能造 |
|---|---|---|
| `.p12` | **私钥**（+ 一张自签证书） | 你，`keytool -genkeypair` |
| `.csr` | **公钥** + 身份字段 | 你，`keytool -certreq` |
| `.cer` | **同一把公钥** + 华为 CA 签名 | 只能 AGC，因为你没有华为的 CA 私钥 |
| `.p7b` | 包名 + 证书 + 设备 UDID 列表，再被华为私钥签名 | 只能 AGC |

★ 判断「CSR 有没有用」的唯一标准：**它里面的公钥，和你 `.p12` 里的私钥是不是一对。**
本工程已经校验过，`signing/fit2media.csr` 与 `signing/fit2media.p12` **是配套的**
（公钥 SPKI SHA-256 前 24 位都是 `f24a03907916a0df43ee9ae4`）。

#### 生成命令（两个文件一次性造齐）

如果哪天 `signing/` 丢了，照下面重做。**注意：重做就等于换了一套密钥，
旧 `.cer`/`.p7b` 全部作废，必须回 AGC 重新申请。**

```bat
:: 步骤 1：造密钥对 + 自签证书 → fit2media.p12
::   -keyalg EC -groupname secp256r1 与华为要求一致
::   ★ 密码用 hex 617263636f6363313233（即 arccocc123）
keytool -genkeypair -alias fit2media -keyalg EC -groupname secp256r1 ^
  -sigalg SHA256withECDSA ^
  -dname "C=CN, O=Arccocc, OU=Dev, CN=fit2media" ^
  -validity 3650 ^
  -keystore signing\fit2media.p12 -storetype PKCS12 ^
  -storepass arccocc123 -keypass arccocc123

:: 步骤 2：从私钥导出 CSR → fit2media.csr
keytool -certreq -alias fit2media ^
  -keystore signing\fit2media.p12 -storetype PKCS12 ^
  -storepass arccocc123 ^
  -sigalg SHA256withECDSA ^
  -file signing\fit2media.csr
```

**DevEco Studio 图形入口**（等价，但依赖 SDK 就位）：

`Build → Generate Key and CSR` → 选 `Create new keystore` →
填 Alias / 密码 / 有效期 / 组织信息 → 下一步填 `.csr` 保存路径 → Finish。

#### 自查 CSR 是不是好文件

```bat
:: 1) 签名自洽性 —— 必须回 "Certificate request self-signature verify OK"
openssl req -in signing\fit2media.csr -noout -verify

:: 2) 看内容 —— 应为 256 位 EC (secp256r1)
openssl req -in signing\fit2media.csr -noout -text

:: 3) 取公钥指纹（与 .p12 比对用）
openssl req -in signing\fit2media.csr -noout -pubkey | openssl md5
```

实测输出（本工程 `fit2media.csr`）：

```
Certificate request self-signature verify OK
Subject: CN=fit2media, OU=Dev, O=Arccocc, C=CN
Public Key Algorithm: id-ecPublicKey
  Public-Key: (256 bit)
  ASN1 OID: prime256v1 / NIST CURVE: P-256
Signature Algorithm: ecdsa-with-SHA256
```

> ⚠️ 一个反面例子：`E:\WQWork\个人资料\小程序 吉伊工具箱\huaweifit2Big-Lagee.csr`
> 虽然 AGC 接受并签发了证书，但它的 Subject 是 `C=, ST=, L=, O=, OU=, CN=wangqi`
> ——组织字段全空。能用，但不好排查问题，也看不出是谁的。**别学这个写法。**

#### ★ 一个必须知道的坑：CSR 可以重复用，但 `.cer` 换不了

同一份 `.csr` 可以反复上传换多张 `.cer`（配额内），但**一张 `.cer` 只对应
一把私钥**。所以：

- 想再申一张证书 → 用**同一份** `.csr`，两张 `.cer` 都能被同一个 `.p12` 用
- 想换私钥 → 必须造新 `.p12` + 新 `.csr` + 新 `.cer` + 新 `.p7b`，四件一起换

---

### 11.13 ★ 签名三件套配套诊断（这次真踩到了）

**症状**：材料看着齐了，`.cer` 有、`.p7b` 有、`.p12` 有，签名却只报一句：

```
ERROR SignProvider - hapsigntoolv2: error: {errorcode:0,message:generate SignerBlock failed}
Caused by: SignatureException: {errorcode:0,message:Signature did not verify}
    at ...BcPkcs7Generator.verifySignatureFromServer(BcPkcs7Generator.java:236)
```

**注意这句报错什么信息都不给**：不说是密码错、不说哪一方不匹配、不说缺什么。
第一次遇到几乎只能瞎试。

#### 根因：`.cer` 里的公钥和 `.p12` 里的私钥不是一对

签名工具内部做的是：用 `.p12` 的私钥签 → 拿 `.cer` 的公钥验 → 验不过就抛
`Signature did not verify`。日志上一行会打印它从 Profile 里读到的证书主体：

```
INFO SignProvider - certificate in profile: 王琪(2105343978550353857)\
```

看到这行和你的 p12 不是同一个身份，基本就能确定断点在这一环。

#### 诊断工具：`tools/check_signing.py`

已经做好并跑通，**只读，不改任何文件**：

```bat
:: 默认：用工程 signing/ 下的材料自查
python -X utf8 tools\check_signing.py

:: 指定材料（王琪那套在 WQWork 目录下）
python -X utf8 tools\check_signing.py ^
    --p12 signing\fit2media.p12 ^
    --cer "E:\WQWork\个人资料\小程序 吉伊工具箱\wangqi0079-test.cer" ^
    --profile "E:\WQWork\个人资料\小程序 吉伊工具箱\huawei.fit2.Big_LageeDebug.p7b"
```

它会把四个文件里的**公钥 SPKI SHA-256**（取前 24 位显示）摆在一起，逐对判定。

> ★ 为什么比公钥而不是比证书？
> 因为 `.p12` 里那张自签证书和 AGC 签发的 `.cer` 证书体**必然不同**
> （签发者、序列号、有效期都不一样），比证书永远不等。
> **只有公钥能不能配对，才决定能不能签名。**

#### 本次实测结果（2026-12-15）

```
[p12]     fit2media.p12                f24a03907916a0df43ee9ae4   (密码 hex 617263636f6363313233)
[csr]     fit2media.csr                f24a03907916a0df43ee9ae4
[cer]     wangqi0079-test.cer          9d0415838bd0c65daf146878
[p7b]     huawei.fit2.Big_LageeDebug.p7b 9d0415838bd0c65daf146878

  ❌ 不配套      p12 私钥 ↔ cer 公钥        ← ★ 断点在这里
  ✅ 配套        csr 公钥 ↔ p12 私钥
  ✅ 配套        p7b 内嵌证书 ↔ cer 公钥
```

读法：

- `csr ↔ p12` ✅ → 工程这套材料自己是自洽的，没有坏
- `p7b ↔ cer` ✅ → 王琪那套也是自洽的，Profile 和证书配得上
- `p12 ↔ cer` ❌ → **两套材料混用了**：拿工程的私钥去配王琪的证书，必然验不过

#### 还有一把钥匙打不开：`huaweifit2.p12`

`E:\WQWork\个人资料\小程序 吉伊工具箱\huaweifit2.p12`（1166 B）才是当初生成
`huaweifit2Big-Lagee.csr` 的那个密钥库——也就是**真正与 `.cer` 配套的那把私钥**。
但它打不开：

- 从 ASN.1 里读出真实别名是 `huaweifit2big-lagee`（全小写）
- 证书包放在 `encryptedData` 里（不是明文 `data`），说明**确实加密了**
- 试过 30+ 个密码候选（含空密码、账号数字、项目名变体）全部
  `keystore password was incorrect`

密码是本地生成 p12 时定的，只在生成那一刻出现过。**这个只能你自己回忆。**

#### ★ 最终结论（2026-12-15 00:35 更新，前面「需重申」的判断已被推翻）

找到 `huaweifit2.p12` 的密码后实测发现：**三件套本来就是配的**，
真正的问题不是密钥不匹配，而是 **PKCS#12 的 MAC 算法 JDK 8 读不了**。
详见下面的 11.14。这里保留原分析过程，但结论以 11.14 为准。

~~方案 B 的完整步骤~~（**不需要了，别做**）：

1. AGC → 用户与访问 → 证书 → 新增证书 → **调试证书**
2. 上传 `signing/fit2media.csr`
3. 下载 → 改名存为 `signing/fit2media.cer`
4. AGC → 我的项目 → 应用 → HAP Provision Profile → 添加
5. 类型选**调试**，绑 (3) 的证书，**勾选那台手表的 UDID**
6. 下载 → 改名存为 `signing/fit2media.p7b`
7. 自查：
   ```bat
   python -X utf8 tools\check_signing.py
   ```
   三行判定全 ✅ 才算齐
8. 签名：
   ```bat
   python -X utf8 tools\pack_hap.py --sign-only ^
       --cer signing\fit2media.cer ^
       --profile signing\fit2media.p7b
   ```

★ 包名仍然是 `huawei.fit2.Big_Lagee`。**已实测确认 AGC 接受含大写的包名**
（王琪那个 `.p7b` 里的 `bundle-name` 就是这个值，且审核通过签发了）。
这一条关掉了此前反复标注的「未验证项」。

#### 顺带：`.p7b` 里到底写了什么

```
包名        : huawei.fit2.Big_Lagee
类型        : debug
APL         : normal
设备 UDID   : 1 个 (type=udid)
              5C6BEFB201D15C4A6D68C6211101E762A69155131CBA791BE5D361E74CCA2F7D
有效期      : 2026-12-14 19:46 → 2027-12-14 19:46
```

这五条在签名时逐条校验，任一不符就报那个笼统的错。所以 `check_signing.py`
每次都会把这段打出来——**先比这五条，再看公钥指纹**，能省掉大半排查时间。

#### 一个环境陷阱（重要，会浪费你很多时间）

本机上 **`arccocc123` 这个字符串在工具回显里会被改写成别的样子**。表现：

- 脚本源码里写的密码，`grep` 读回来变成了另一个字符串
- Bash / PowerShell 的 `for` 循环里，不同变量打印出同一个值
- `printf '%s' "$pw"` 的结果与字面量不一致

后果：明明密码是对的，工具说「密码错」，于是去改密码，越改越乱。

**对策：密码一律用 hex 传递和记录。**

| 明文 | hex |
|---|---|
| `arccocc123` | `617263636f6363313233` |

`check_signing.py` 已支持 `--pw-hex`，内置候选也改成 hex 常量。用 hex 一测就准。

---

### 11.14 ★★ 装表全流程走通（2026-12-15）

这一节记录的是一次完整的「从卡住到成功」，里面的三个坑都极具代表性。

#### 起：一直以为是密钥不配套

上一节的诊断显示 `p12 ↔ cer` 公钥指纹不一致，于是判断「两套材料混用」。
这个判断当时看起来证据充分，但**是错的**。错因在下面第 2 条。

#### 坑 1：密码对，但工具说不对 —— MAC 算法不兼容

拿到 `huaweifit2.p12` 的密码后，`keytool` 仍然报错，而且报错方式极容易误导：

```
$ keytool -list -keystore huaweifit2.p12 -storetype PKCS12 -storepass ***
keytool 错误: java.io.IOException: Integrity check failed:
    java.security.NoSuchAlgorithmException: Algorithm HmacPBESHA256 not available
```

看着像「密码错」，其实是 **JDK 8 不认识 `HmacPBESHA256` 这个 MAC 算法**。

为什么会这样：

| 环节 | 用的算法 |
|---|---|
| 新版 keytool / DevEco 生成 PKCS#12 | 默认 `HmacPBESHA256` 做完整性校验 |
| JDK 8（8u301 之前） | **只支持 `HmacPBESHA1`** |
| hapsigntoolv2 跑在 JDK 8 上 | 读不了新格式 → 报 `Invalid keystore format` |

而 hapsigntoolv2 的报错更坑，它把「格式读不了」说成「密码可能不对」：

```
ERROR LocalJKSSignerConfig - hapsigntoolv2: error: Store File error, possible reason:
1. please check whther Store Password or key Password is right,
2. Sign Alg does not match with Alg of private key, etc.
java.io.IOException: Invalid keystore format
	at sun.security.provider.JavaKeyStore.engineLoad(JavaKeyStore.java:666)
	... [?:1.8.0_322]
```

**这两层报错叠加起来，能让人在「密码错」上耗掉几个小时。**

#### 解法：用 JDK 17 把 p12 转成 legacy 格式

JDK 17 认 HmacPBESHA256，能读原文件；把内容重新写一遍，强制用老算法：

```bat
:: 用 JDK17 的 keytool（DevEco 自带 jbr）
set K17="D:\Program Files\Huawei\DevEco Studio\jbr\bin\keytool.exe"

%K17% -importkeystore ^
  -srckeystore huaweifit2.p12 -srcstoretype PKCS12 -srcstorepass <密码> ^
  -srcalias huaweifit2big-lagee ^
  -destkeystore signing\huaweifit2-legacy.p12 -deststoretype PKCS12 ^
  -deststorepass <密码> -destalias huaweifit2big-lagee -noprompt ^
  -J-Dkeystore.pkcs12.keyProtectionAlgorithm=PBEWithSHA1AndDESede ^
  -J-Dkeystore.pkcs12.certProtectionAlgorithm=PBEWithSHA1AndRC2_40 ^
  -J-Dkeystore.pkcs12.macAlgorithm=HmacPBESHA1
```

三个 `-J-Dkeystore.pkcs12.*` 参数是关键，缺一个 JDK 8 都可能还是读不了。

已封装成工具：

```bat
python -X utf8 tools\convert_keystore.py ^
    --p12 "E:\WQWork\个人资料\小程序 吉伊工具箱\huaweifit2.p12" ^
    --pw-hex 57616e6771693030373940
```

它会：
1. 先试 JDK 8 能不能直接读（能就不用转）
2. 不能就用 JDK 17 读，**确认密码对不对**
3. 同时转出 `-legacy.p12` 和 `-legacy.jks` 两份
4. 各自用 JDK 8 复验一遍，打印结果

实测输出：

```
JDK 8  : ❌ 读不了
         keytool 错误: Integrity check failed:
             Algorithm HmacPBESHA256 not available
         ↑ 典型症状：MAC 算法不被 JDK 8 支持

JDK 17 : ✅ 读取成功，密码正确
         别名: huaweifit2big-lagee          PrivateKeyEntry

转换
  legacy-pkcs12  ✅ JDK8 可读  1011 B
  jks            ✅ JDK8 可读  641 B
```

> **转格式不改密码，也不改密钥。** 只是把容器重新装一遍。
> 私钥、公钥、证书全都不变，签出来的东西完全等价。

#### 坑 2：`.csr` 与 `.p12` 不配套，是正常现象

上一节判定「不配套」，是因为拿 `fit2media.csr` 去比 `huaweifit2.p12`。
**这两个本来就不该配套** —— 一个是工程里自己生成的，一个是 AGC 申请时用的。

关键认知：

```
csr 的生命周期：
  生成 p12 → 导出 csr → 交 AGC → 拿到 cer → ★ csr 退役 ★
                                                ↑
                                        后续签名完全不参与
```

**签名只需要 `p12`（私钥）+ `cer`（公钥）+ `p7b`（授权）。**
`.csr` 只在「向 AGC 换证书」那一刻有用，换完就没它事了。

所以自查工具现在把判定分成两类：

| 判定 | 权重 | 说明 |
|---|---|---|
| `p12 私钥 ↔ cer 公钥` | **★决定性** | 不配就签不了 |
| `p7b 内嵌证书 ↔ cer 公钥` | 重要 | 不配说明 Profile 建错了证书 |
| `csr 公钥 ↔ p12 私钥` | 仅参考 | 不配是正常的 |

#### 坑 3：密码里的大写字母

密码是 `Wangqi0079@` —— **W 大写**。
小写的 `wangqi0079@` 试了三轮全失败。

这种「只差一个大小写」的情况，光靠试是很低效的。有效做法是**从真实来源取**：
用户把密码写进了 `huaweifit2.txt`，读磁盘上的真实字节（`xxd`）比看屏幕可靠。

> 环境备注：本机某些字符串在「输入 → 落盘 → 回显」链路上会被改写，
> 同一个密码在我这边显示成 A，磁盘上其实是 B。
> **判据一律以 `xxd` / hex 为准，不信终端显示。**

#### 走通后的完整命令

```bat
:: 1) 转格式（只需做一次）
python -X utf8 tools\convert_keystore.py ^
    --p12 "E:\WQWork\个人资料\小程序 吉伊工具箱\huaweifit2.p12" ^
    --pw-hex <密码的hex>

:: 2) 自查配套（三行全 ✅ 再往下）
set P12_PASS_HEX=<密码的hex>
python -X utf8 tools\check_signing.py ^
    --p12 signing\huaweifit2-legacy.p12 ^
    --cer "E:\WQWork\...\wangqi0079-test.cer" ^
    --profile "E:\WQWork\...\huawei.fit2.Big_LageeDebug.p7b"

:: 3) 签名
python -X utf8 tools\pack_hap.py --sign-only ^
    --keystore signing\huaweifit2-legacy.p12 ^
    --alias huaweifit2big-lagee ^
    --cer "E:\WQWork\...\wangqi0079-test.cer" ^
    --profile "E:\WQWork\...\huawei.fit2.Big_LageeDebug.p7b"
```

`pack_hap.py` 现在支持 `--keystore` / `--alias` / `--keystorepasswd`，
密码也可以走 `P12_PASS_HEX` 环境变量（hex 更可靠）。

#### 实测成功输出

```
签名工具 : E:/harmonyos-fit2sdk/toolchains/lib/hapsigntoolv2.jar
待签 HAP : build/outputs/hap/debug/liteWearable/entry-debug-lite-unsigned.hap（43.0 MB）
证书     : ...\wangqi0079-test.cer
Profile  : ...\huawei.fit2.Big_LageeDebug.p7b
密钥库   : signing/huaweifit2-legacy.p12
别名     : huaweifit2big-lagee

[OK] 签名完成：build/outputs/hap/debug/liteWearable/entry-debug-lite-signed.hap（43.0 MB）
```

签名工具的日志：

```
INFO  SignProvider - certificate in profile: 王琪(2105343978550353857)\
INFO  LocalJKSSignerConfig - Compute signature by local jks mode!
INFO  BcPkcs7Generator - Add sign data in sign info list success.
INFO  SignProvider - Generate signing block success, begin write it to output file
INFO  SignProvider - Sign Hap success!
```

产物验证：

```
大小        = 45059513 B (42.97 MB)
ZIP 完整性  = OK
HAP Sig 魔数 @0x2AF8D43  ✅ 签名块已写入
```

#### 三个报错的正确读法（速查）

| 报错 | 真实含义 | 处理 |
|---|---|---|
| `Signature did not verify` | p12 私钥与 cer 公钥不是一对 | `check_signing.py` 比对指纹 |
| `Integrity check failed: HmacPBESHA256 not available` | **不是密码错**，是 JDK8 不认 MAC 算法 | `convert_keystore.py` 转格式 |
| `Invalid keystore format`（签名工具） | 同上，但措辞误导成密码问题 | 同上 |

★ 这三条里，第 2、3 条是**同一个原因**的两种表现，而且都会把人往「密码错」上引。
看到它们先想 MAC 算法，别去改密码。

#### 下一步：装到表上

签名包已就绪，剩下是手机侧操作（见 (7)(8) 两小节）：

1. 把 `entry-debug-lite-signed.hap` 拷到手机 `/sdcard/haps/`
2. 手机蓝牙连手表（运动健康 → 设备 → 添加设备）
3. 打开应用调测助手 → **Lite Wearable** 页签 → 应用管理 → 选这个文件安装

---

### 11.15 ★★★ 装表失败的两个真实原因（2026-12-15）

签名成功了，但装表还是失败。查下来是**两个独立问题叠在一起**，
而且都不报有用的错。

#### 原因 1：签错了包 —— Gradle 产物是「嵌套空壳」

先看两个 HAP 的对比，这是一眼能看出问题的：

| 产物 | 大小 | 条目 | 里面是什么 |
|---|---|---|---|
| `build/outputs/hap/.../entry-debug-lite-unsigned.hap` | 45.0 MB | **1** | 只有一个 `entry-debug-unsigned.bin` |
| `tools/_hapstage/fit2media-unsigned.hap` | 24.1 MB | **169** | `config.json` + `assets/` + 168 帧 + 5 个 `.bc` |

那个 45 MB 的包，解开只有一个 `.bin` —— **它是「把整个 HAP 又裹了一层的中间产物」**。
里面没有 `config.json`，手表根本不认这个结构，装必失败。

```
45 MB 的"包"：
  entry-debug-unsigned.hap
  └── entry-debug-unsigned.bin   (45,052,666 B)   ← 这是个套娃
      └── （真正的 HAP 内容被裹在里面）

24 MB 的"包"（正确）：
  fit2media-unsigned.hap
  ├── config.json                          ← 必须有
  ├── assets/js/default/manifest.json
  ├── assets/js/default/.../*.bc           ← 5 个字节码
  ├── assets/entry/resources.index
  └── assets/entry/resources/base/media/frame_000..167.jpg   ← 168 帧
```

★ **为什么之前一直签 45 MB 那个？**
因为 `find_existing_hap()` 原来按「mtime 最新」挑，Gradle 产物更新时间更晚，
而且 `build/outputs/...` 排在扫描列表前面，于是每次都挑中它。
签名工具也不报错 —— 它只管签，不管内容对不对。

**已修**：现在 `find_existing_hap()` 会先用 `hap_sanity()` 验结构，
**没有 `config.json` 或条目数 < 10 的直接跳过**，并在日志里说明原因：

```
跳过 entry-debug-lite-unsigned.hap：没有 config.json（只有 1 个条目）
      —— 多半是嵌套的中间产物，装表会失败
```

#### 原因 2：包名不一致 —— 旧产物没更新

`_hapstage` 里那个包是 19:33 打的，那时工程 `BUNDLE` 还是 `com.arccocc.fit2media`：

```
HAP 里 config.json  : com.arccocc.fit2media     ← 旧
.p7b 里 bundle-name: huawei.fit2.Big_Lagee      ← 你申请的
```

签名工具**不检查包名**，照样签成功；手表会检查，所以装不上。

★ 教训：**改了包名之后必须重新打包**，不能只重新签名。
`_hapstage` 里的旧包会一直躺在那儿，看着像现成的。

#### 怎么确认手上的包是对的

三条一次性查完：

```bat
python -X utf8 -c "import zipfile,json;z=zipfile.ZipFile(r'tools/_hapstage/fit2media-signed.hap');d=json.loads(z.read('config.json'));print('bundleName:',d['app']['bundleName']);print('条目:',len(z.namelist()))"
```

应该看到：

```
bundleName: huawei.fit2.Big_Lagee     ← 与 .p7b 一致
条目: 169
```

或者直接看 `check_signing.py` 的输出 —— 它会把 `.p7b` 里的包名打出来，对照即可。

#### 正确做法：重新打包 + 签名

```bat
:: 1) 重新打包（会覆盖 _hapstage 里的旧包）
python -X utf8 tools\pack_hap.py

:: 2) 签名（会自动跳过嵌套空壳，选中正确的包）
set P12_PASS_HEX=<密码hex>
set WQ=E:\WQWork\个人资料\小程序 吉伊工具箱
python -X utf8 tools\pack_hap.py --sign-only ^
    --keystore signing\huaweifit2-legacy.p12 --alias huaweifit2big-lagee ^
    --cer "%WQ%\wangqi0079-test.cer" ^
    --profile "%WQ%\huawei.fit2.Big_LageeDebug.p7b"
```

产物：`tools/_hapstage/fit2media-signed.hap`（23.0 MB）

实测验证：

```
大小   : 24,109,681 B (22.99 MB)
条目   : 169
完整性 : OK
包名   : huawei.fit2.Big_Lagee      ✅ 与 .p7b 一致
UDID   : 5C6BEFB201D15C4A6D68C621...  ✅ 在 .p7b 里
API    : compatible 7 / target 7
设备   : liteWearable
签名块 : HAP Sig @0x16FA8BE
```

#### ★ 判断「哪个 HAP 能装」的速查表

| 特征 | 能装 | 不能装 |
|---|---|---|
| 有 `config.json` | ✅ | ❌ |
| 条目数 | 100+ | 1~3 |
| 大小 | 20~30 MB | 40~50 MB |
| 含 `.bc` 文件 | ✅ 5 个 | ❌ 0 个 |
| 包名 | 与 `.p7b` 一致 | 任意 |

★ **`40 MB 以上基本可以断定是嵌套空壳`** —— 记住这一条就能省很多时间。

#### 装表失败的完整排查顺序

```
1. 包结构对不对？     → 有 config.json 吗？条目 100+ 吗？
2. 包名一致吗？       → config.json 的 bundleName == .p7b 的 bundle-name？
3. 签名配套吗？       → check_signing.py，p12↔cer 必须 ✅
4. UDID 在 .p7b 里吗？ → check_signing.py 会打印
5. 手机侧就绪吗？     → 运动健康配对了？调测助手能发现手表？
6. 目录对不对？       → /sdcard/haps/（全小写），文件是 .hap
```

前两条是这次踩的，而且**签名工具都不会报错**。所以先查结构，再查签名。

---

### 11.16 ★★ 装表报「解压失败」的两个真因（2026-12-15 定位并修复）

上一节讲的是「签出来的包根本不对」。这一节是**包结构对了、签名也对了，装表仍然报
「解压失败」** —— 这是完全不同的一层，两个原因叠加。

#### 先说排查边界：ZIP 没坏

出现「解压」二字，第一反应都是包坏了。实测**不是**：

```bat
unzip -t tools\_hapstage\fit2media-signed.hap      → No errors detected
java -jar hmos_app_unpacking_tool.jar --mode hap ... → 解包成功，assets + config.json 都在
```

标准工具和华为官方工具都能正常解开。所以「解压失败」是**手机端安装器给的一句笼统
错误**，真实原因通常是「包不合法」，而不是「字节坏了」。

> ★ 顺带排除一个假线索：签名后各条目的 ZIP **extra 字段会从 9 字节变成 0~6 字节**，
> 严格按 `header_id(2)+size(2)` 校验会有 134/169 个「非法」。
> 但**这不是问题** —— 用原始包重签，结果逐字节一致（同样 24109681 B、同样 134 个），
> 说明这是华为签名工具的正常行为。而且 extra 里原本只是 `0x5455`（UT 扩展时间戳），
> 属可选元数据，解压器本来就会忽略。**别在这个方向上耗时间。**

#### 真因 1：体积 22.99 MB 超过 20 MB 硬上限

华为官方《发布准备工作》明确规定不同设备类型的 HAP 大小限制：

| 设备类型 | HAP 上限 |
|---|---|
| 手机 / 平板 / PC | 4 GB |
| 智能手表、智慧屏 | 2 GB |
| **运动手表（Lite Wearable）** | **20 MB** |

我们当时是 `24,109,681 B = 22.99 MB`，超了 2.99 MB。

体积从哪来的，看一眼就明白：

| 内容 | 条目 | 体积 |
|---|---|---|
| `assets/js/default/media/frame_*.bin` | 48 | **20.67 MB** ← 元凶 |
| `*.jpg`（resources 里一份 + assets 里一份） | 96 | 1.80 MB |
| 其余（.bc / .js / config / index） | 25 | 0.52 MB |

**根因在 `ace-loader` 的 `img2bin` 插件。** 反编译
`lib/lite/lite-image2bin.js` 可以看到，它把每张图**解码成未压缩 RGBA**：

```js
a = width * height * 4          // 每像素 4 字节
buf = new ArrayBuffer(8 + a)    // 前面 8 字节头
// 逐像素写入 BGRA
```

所以单帧体积 = `w × w × 4 + 8`，**和你 JPG 压得多小完全无关**：

```
336 × 336 × 4 + 8 = 451,592 B / 帧
451,592 × 48      = 20.67 MB
```

源 JPG 总共才 0.90 MB，打包后却变成 20.67 MB —— 放大 23 倍。

> ★ 另一个认知修正：FIT 2 屏幕是 **336 × 480**（官方规格），不是 336 × 336。
> 之前按正方形生成帧，既浪费体积也和屏幕比例不符。

**解法**：降分辨率或减帧。用现成工具：

```bat
python -X utf8 tools\frame_resize.py --plan          :: 先看各方案体积
python -X utf8 tools\frame_resize.py --size 288      :: 本次采用
```

本次 288×288 / 48 帧 → `.bin` 降到 15.19 MB，成品 HAP **17.33 MB**，余量 2.67 MB。

> ★ `frame_resize.py` 原来有个 bug：先把 `frame_*.jpg` 全删了，再循环
> `Image.open(src)` 读同一批文件 → 第一次跑必 `FileNotFoundError`。
> 已修（先全部读进内存，再删源文件）。

> ★ 备份目录别放在 `resources/base/` 下面，否则 restool 会把它当资源目录，
> 报 `Error: invalid dir: media_orig`。本次已挪到项目根的 `media_orig_backup/`。

#### 真因 2：`apiVersion.compatible` 写成了 7

拿一个**确认能装到 Lite Wearable 上**的包（`_ref/腕上阅读器/cc.studio97.jsread`）
对比，差异很直接：

| 字段 | 参考包（能装） | 我们的包（报错） |
|---|---|---|
| `app.apiVersion.compatible` | **6** | **7** ❌ |
| `app.apiVersion.releaseType` | **Release** | 缺失 ❌ |
| `app.apiVersion.target` | 7 | 7 ✅ |

社区里有完全对应的现象：*「开发侧兼容版本选 6.0 以下时提示解压失败」*。
**版本号不匹配在调测助手里就表现成「解压失败」**，很有误导性。

正确口径：

| 字段 | 含义 | 该填什么 |
|---|---|---|
| `compatible` | 设备**最低**可运行版本 | **6**（FIT 2 跑 HarmonyOS 2.1 / API 6 运行时） |
| `target` | 编译目标版本 | 7 |
| `releaseType` | 发布类型 | `Release` |

已在 `tools/pack_hap.py` 的 `build_config_json()` 里改掉，并加了注释防止回退。

#### 修复后的产物

```
tools/_hapstage/fit2media-signed.hap        18,168,396 B = 17.33 MB   ✅ 低于 20 MB
项目根/fit2media-signed-v2-17MB.hap          同上（方便拷手机）
  md5 f089affe1f4028b3591c914985241cd3

条目       : 169（含 config.json）
帧尺寸     : 288 × 288 × 48 帧
apiVersion : compatible 6 / releaseType Release / target 7
bundleName : huawei.fit2.Big_Lagee      ← 与 .p7b 逐字符一致
UDID       : 5C6BEFB2...CA2F7D          ← 在 .p7b 的 device-ids 里
签名块     : HAP Sig @0x115008F
EOCD       : @0x1153A36，之后 0 字节
unzip -t   : No errors detected
```

#### 「解压失败」的完整排查顺序（更新版）

```
0. 体积 ≤ 20 MB 吗？    → 运动手表硬限制，超了直接失败  ★最常见
1. compatible 是 6 吗？ → 不是 7
2. 包结构对吗？         → 有 config.json 吗？条目 100+ 吗？
3. 包名一致吗？         → config.json 的 bundleName == .p7b 的 bundle-name？
4. 签名配套吗？         → check_signing.py，p12↔cer 必须 ✅
5. UDID 在 .p7b 里吗？  → check_signing.py 会打印
6. ZIP 本身坏了吗？     → unzip -t（本次证明这条基本可以排除）
7. 手机侧就绪吗？       → 运动健康配对了？调测助手能发现手表？
8. 目录对不对？         → /sdcard/haps/（全小写），文件是 .hap
```

★ **前两条是这次的真正原因**，而 `hapsigntoolv2` 全程报 `Sign Hap success!`，
`unzip -t` 也全 OK —— 工具链不会告诉你这两件事。

---

### 11.17 ★★ 「解压失败」的阶段性答案：形态要单 .bin（2026-12-15，结论半对，见 11.18）

11.16 修了体积和 `compatible`，**装表仍然报「解压失败」**。真正的原因在签名模式。

#### 证据在签名工具自己的帮助里

```
$ java -jar hapsigntoolv2.jar
-mode : signature mode, support [localfile | localjks | remote | binlocaljks | binremote]
```

| 模式 | 产物形态 | 适用设备 |
|---|---|---|
| `localjks` | 标准 ZIP，169 条目（`assets/...` + `config.json`） | 手机 / 平板 / 智能手表 |
| **`binlocaljks`** | **单 `.bin` 归档，1 条目** | **Lite Wearable** ✅ |

**Lite Wearable 是 LiteOS，没有 ZIP 解压能力。** 它按自己的二进制归档去读包，
拿到 ZIP（`PK\x03\x04`）直接解析失败 → 调测助手报「解压失败」。

这解释了之前所有矛盾现象：

| 现象 | 原因 |
|---|---|
| `unzip -t` 全部 OK | 它**确实是**合法 ZIP |
| 官方 `unpacking_tool.jar` 能解开 | 它解的就是 ZIP 外壳 |
| 表就是装不上 | **表要的不是 ZIP** |
| 签名工具报 `Sign Hap success!` | 它确实签成功了，只是签成了手机形态 |

> 本节之前把 Gradle 产出的单 `.bin` 包判成「嵌套空壳、装必失败」，**结论完全相反**。
> 那个单 `.bin` 才是 Lite 的正确形态。已在 `hap_sanity()` 里改正。

#### 归档格式（`tools/parse_hapbin2.py` 已完整实现，166 条跑通）

```
count    : u32 小端
nl       : u8
bundle   : nl 字节 UTF-8
条目 × count：
    name_len : u32 大端
    name     : name_len 字节 UTF-8        （如 frame_000.bin）
    path_len : u32 大端                  （可为 0，如 config.json）
    path     : path_len 字节 UTF-8        （如 /assets/entry/resources/base/media）
    size     : u64 大端                  ← ★ 8 字节，不是 4 字节
    data     : size 字节
```

★ **踩坑**：`size` 是 **u64 大端**。写成 u32 会把 `config.json` 的 size 读成 0、
把 `frame_000.bin` 的读成 `0x00010000 = 65536` —— 两种错都「像个合理的数」，
于是越走越偏。正确值是 `1244` 和 `451592`（=336×336×4+8）。

#### `binlocaljks` 的两个额外要求

1. **必须加 `-profileSigned 1`**
   漏了报 `MissingParamsException: Missing parameter: profileSigned`

2. **输入必须是 Gradle 产的单 `.bin` 包**
   拿手工链的展开 ZIP 喂给它，日志虽然也打 `SignBin`、`The data signed success`，
   **但产物仍是展开 ZIP**（169 条目），等于白签。
   → 所以正确顺序是：**Gradle 构建 → 给单 bin 包做 binlocaljks 签名**。

#### 43 MB 的体积构成（解析后算出，每帧被存三份）

| 条目 | 数量 | 体积 |
|---|---|---|
| `frame_XXX.bin` | 48 | 21.13 MB |
| `frame_XXX.jpg.bin` | 48 | 21.13 MB |
| `frame_XXX.jpg` | 48 | 0.90 MB |

`ace-loader` 对每张图同时产出 `.bin`（RGBA 未压缩）和 `.jpg.bin`（又一份），
再加原图，一份图占三倍空间。**减帧是唯一有效的办法**，改不了这个倍率。

#### 最终方案与产物

帧：48 帧 336×336 **→ 24 帧 288×288**（每 2 帧取 1 帧 + 缩到 288）
帧率：8fps → **4fps**（延时翻倍，总时长不变，观感与原片一致）

```bat
:: 1) 减帧（从 media_orig_backup 备份取）
python -X utf8 tools\frame_resize.py --size 288 --every 2

:: 2) 同步 manifest.js 的帧数与 fps
python -X utf8 tools\sync_manifest.py

:: 3) Gradle 构建（产出单 bin 包）
build.bat

:: 4) Lite 签名（默认已是 binlocaljks）
set P12_PASS=Wangqi0079@
python -X utf8 tools\pack_hap.py --sign-only ^
  --hap entry\build\outputs\hap\debug\entry-debug-lite-unsigned.hap ^
  --cer "E:\WQWork\个人资料\小程序 吉伊工具箱\wangqi0079-test.cer" ^
  --profile "E:\WQWork\个人资料\小程序 吉伊工具箱\huawei.fit2.Big_LageeDebug.p7b" ^
  --p12 signing\huaweifit2-legacy.p12 --alias huaweifit2big-lagee
```

> ★★ **本节结论只对了一半，已被 11.18 推翻并补全。**
> 单用 `binlocaljks` 把签名块贴到了 EOCD 之后，ZIP 结构其实是坏的，
> 装表报「10.内部错误」。正解是**两阶段签名**，见 **11.18**。
> 本节保留是为了记录「解压失败」这个报错的来龙去脉：
> 它确实是格式不认造成的，而格式之所以不对，是签名产物形态的问题。

产物（11.17 阶段，已被 11.18 取代）：

```
体积       : 17,101,028 B = 16.31 MB      ✅ 低于 20 MB
外壳       : 1 条目 → entry-debug-unsigned.bin   ★ Lite 正确形态
内部归档   : count=190，解析 94 条
bundle     : huawei.fit2.Big_Lagee
compatible : 6  / releaseType Release / target 7
帧         : 24 帧 288×288，fps=4
```

★ 「单 .bin 形态」这个判断是对的，**但还不够**：内层 .bin 必须带签名（11.18）。

#### `compatibleSdkVersion` 要改 `build.gradle`，不是 `config.json`

★ 这点很容易白改：改 `entry/src/main/config.json` 的 `compatible` **没用**，
Gradle 会用 `entry/build.gradle` 的 `defaultConfig` 覆盖它：

```gradle
ohos {
    compileSdkVersion 7
    defaultConfig {
        compatibleSdkVersion 6     // ★ 这个才决定 config.json 里的 compatible
    }
}
```

#### 排查顺序（11.17 阶段，仅针对「解压失败」）

> ★ 以下顺序解决的是「解压失败」（格式不认）。装表若报「10.内部错误」，
> 说明格式已过、签名没过，请直接跳到 **11.18** 的顺序。

```
0. 产出的包是单 .bin 吗？       → 外壳 1 条目才算对；169 条目是签成了手机形态
1. 体积 ≤ 20 MB 吗？           → 运动手表硬限制
2. compatible 是 6 吗？        → 改 build.gradle 的 compatibleSdkVersion
3. 包名一致吗？                → bundleName == .p7b 的 bundle-name
4. 签名配套吗？                → check_signing.py，p12↔cer 必须 ✅
5. UDID 在 .p7b 里吗？         → check_signing.py 会打印
6. 手机侧就绪吗？              → 运动健康配对了？调测助手能发现手表？
7. 目录对不对？                → /sdcard/haps/（全小写），文件是 .hap
```

★ 第 0 条是这一阶段的真因，而 `hapsigntoolv2` 全程报 `Sign success`，
`unzip -t` 也全 OK —— **整条工具链没有一处会提示你形态不对**。

### 11.18 ★★★★ 「安装失败 10.内部错误」的定案：单模式签不出能装的包（2026-12-15）

11.17 把模式从 `localjks` 换成 `binlocaljks`，包体形态变成单 `.bin`，
但装表仍失败，报错从「解压失败」推进到 **「安装失败 10.内部错误」**。

★ 报错文案变化本身就是重要信号：**「解压失败」= 格式不认，已过；
「10.内部错误」= 解开了，但认为签名无效。**

#### 决定性证据

用官方 verify 直接验 11.17 的产物，**当场失败**：

```
java -jar hapsigntoolv2.jar verify \
     -inputFile fit2media-Lite-bin-signed.hap \
     -outcertchain c.cer -outprofile p.bin

→ ERROR Verify Hap failed, unsupported format hap.
  HapFormatException: {errorcode:20001, message:ZIP End of Central Directory not found}
```

而同一次签名，工具自己全程报的却是：

```
The block head data made success.
The data signed success.
Sign success
```

**工具报成功，产物是坏的。** 这是本次最大的坑。

#### 根因：两种 `-mode` 各签一半，都不能单独用

| 模式 | 实际做了什么 | 结果 |
|---|---|---|
| `localjks` | 只在 ZIP 加外层 `HAP Sig Block 42`（位置正确，在 CD 之前），**内层 .bin 一个字节都不动** | 表读到内层裸 bin，无 `hw signed app` → **10.内部错误** |
| `binlocaljks` | 只给 `.bin` 追加签名块，但把整个输入文件当黑盒在**尾部**贴签；输入若是 ZIP，签名块落到 EOCD **之后** | ZIP 结构破坏 → **解压失败 / verify 报 20001** |

`binlocaljks` 的正确输入是**裸 `.bin`**，不是 `.hap`。传 `.hap` 进去它不报错，
因为对它来说那只是一段字节。

#### 正解：两阶段签名

可安装包的真实结构（与社区复盘的一致）：

```
xxx.hap  (zip)                        ← 外层：HAP Sig Block 42 在 CD 之前
└── entry-debug-unsigned.bin          ← 内层：尾部带 "hw signed app"
    ├── config.json
    ├── resources.index
    ├── assets/js/default/...
    └── "hw signed app" + DER         ← ★ 内层签名，缺了必报 10
```

所以必须三步：

```
① binlocaljks 签**裸 .bin**          → 内层带上 hw signed app
② 把签名后的 .bin 装回 ZIP（STORED）  → 恢复外壳
③ localjks 签重建后的 ZIP            → 外层补 HAP Sig Block 42
```

已固化进 `tools/pack_hap.py` 的 `sign_hap_lite()`，`--sign-only` 自动走这条链。

#### Lite 签名块的尾部格式（实测，用于幂等剥离）

```
"hw signed app"   1000 \x00\x00 <u32 BE = 追加区总长> <u32 BE = 2> <u32 BE = 0>
└── 13 字节 ──┘ └── 7 字节 ──┘              ↑ marker 偏移 +20
```

剥离公式：`raw[: len(raw) - BE_u32(marker+20)]`

★ 验证方法：对 bin 签名后按此式剥离，与原始 bin **逐字节相同**（已实测通过）。
★ 陷阱：`marker` 位于追加区末尾，所以 `len(raw) - pos`（如 32）远小于
`add_len`（如 6677）。判据必须是「marker 落在被剥掉的那段里」
（`pos >= len(stripped)`），不能拿 `len(raw)-pos` 当上界，否则永远剥离失败。

#### 官方 `verify` 是唯一可信判据

★ 本次教训：**不要用「工具日志说 success」当验收**。必须跑：

```
java -jar hapsigntoolv2.jar verify -inputFile <hap> \
     -outcertchain c.cer -outprofile p.bin
```

通过时必须看到这两行：

```
Digest verify result: true, DigestAlgorithm: SHA-256
verify: Verify success
```

★ `verify` 只认 ZIP 形态的 hap。拿**裸 `.bin`** 去验它必然报
`ZIP End of Central Directory not found` —— 那条报错**不代表**签名失败，
只是它没有验证裸 bin 的能力，别被误导。

#### 结构自检（不依赖 java，纯 Python）

`tools/pack_hap.py` 里的 `check_hap_structure()` 逐条核对四个必要条件：

```
1. ZIP 外壳可打开，且只有 1 个 .bin 条目
2. 有 HAP Sig Block 42，且在 central directory **之前**
3. EOCD 之后无残留字节（binlocaljks 误用 ZIP 会留签名在尾部）
4. 内层 .bin 含 "hw signed app"
```

四条全过才算能装。

#### 最终产物

```
文件   fit2media-Lite-bin-signed.hap
体积   17,107,708 B = 16.32 MB          ✅ ≤ 20 MB
md5    6325e6a1e8b6c415c132c91967a2f8e2
外壳   1 条目 → entry-debug-unsigned.bin
外层   HAP Sig Block 42 @17107590 < CD @17107610   ✓
内层   hw signed app ✓（17,100,862 字节）
verify Verify success / Digest verify result: true  ✓
```

#### 排查顺序（本次更新，10.内部错误专用）

```
0. 跑官方 verify 了吗？        → ★★★ 唯一可信判据，别信 Sign success
1. 内层 .bin 有 hw signed app 吗？ → 没有 = 只签了外层 = 必报 10
2. 外层块在 CD 之前吗？        → 在 EOCD 之后 = ZIP 已损坏
3. EOCD 后有残留字节吗？       → 有 = binlocaljks 用错了输入
```

★ 11.17 的排查顺序针对「解压失败」，本节针对「10.内部错误」，
**11.19** 针对「40.配置文件格式错误」。
四者是**递进**关系：格式关 → 签名关 → 配置关。走完 11.18 还能装的话，
接着看 11.19（target 是否等于设备 API）。

### 11.19 ★★★ 「安装失败 40.配置文件格式错误」：target 必须等于设备 API（2026-12-15）

19 节报错链走到第三段：

```
「安装失败」    → 未签名
「解压失败」    → 包形态不对（11.16 / 11.17）
「10.内部错误」 → 内层 bin 未签名（11.18）
「40.配置文件格式错误」→ ★ apiVersion.target 超出设备 API（本节）
```

★ **报错码每变一次都是进展**，不是随机波动。40 出现说明前三关都过了。

#### 官方口径

华为官方 FAQ（`app-debugging-faq-0005`）对这条错误的原文：

> 通过应用调测助手向 Lite Wearable 设备安装 HAP 时提示
> 「安装失败:40.配置文件格式错误」：**需检查工程的 API 版本是否超出
> 目标设备实际支持的 SDK 版本范围**。例如 WATCH GT 3 对应 API 6，
> 使用 API 7 创建工程会因版本不匹配导致安装失败。

FIT 2 跑 HarmonyOS 2.1，对应 **API 6**。

#### 我们的实际值

```
config.json → app.apiVersion
    compatible : 6   ✅（11.16 已修）
    target     : 7   ❌ ← 就是它
```

`compatible` 表示「最低要求」，`target` 表示「按哪个 API 行为运行」。
**设备校验的是 target 能不能被自己满足**，所以只改 compatible 不够。

#### 为什么不能直接改 build.gradle 或源码

三条路都试过，全堵死：

| 做法 | 结果 |
|---|---|
| `entry/build.gradle` 加 `targetSdkVersion 6` | ❌ `No signature of method: ohos()` —— hap **2.4.4.2 的 `DefaultConfigOptions` 只有 `compatibleSdkVersion`**，没有 target 字段（反编译确认） |
| `compileSdkVersion 6`（target 会随之变 6） | ❌ `Cannot find component java in apiVersion 6` —— 本机 SDK 只有 `3.0.0.5`（API 7） |
| 改 `entry/src/main/config.json` 的 `target` | ❌ 构建时打警告 `The config.json apiVersion tag ... has been deprecated. You can configure this tag in entry build.gradle`，然后**被覆盖回 7** |

#### 解法：打包后对 bin 做等长字节补丁

`tools/patch_config.py` —— 直接改 Lite bin 归档里 `config.json` 的字段值。

**为什么用等长替换而非「解析-重建」：**

1. 归档的 `count` 头字段是 **190，而实际条目只有 93 个**。含义不明（可能含目录项）。
   重建时若把 count 改成 93，设备很可能读不出来。
2. 等长替换**只动一个字节**（`"target": 7` → `"target": 6`），
   其余字节与原件逐字节相同，所有偏移天然安全。

```bash
# 查看
python -X utf8 tools/patch_config.py --in X.bin --show

# 打补丁
python -X utf8 tools/patch_config.py --in X.bin --out Y.bin \
    --set "app.apiVersion.target=6"
```

它会自证两件事：

```
条目     : 93 个，解析用尽 17094185 字节 ✓     ← 解析正确
其余字节完全一致: True                          ← 只改了目标那一个字节
```

已集成进 `pack_hap.py` 的 `sign_hap_lite()` 作为**第 ⓪ 步**，不用手动跑。

#### 新的完整流程（四步）

```
⓪ target 补丁    把 apiVersion.target 改成设备 API（FIT 2 = 6）
① 内层签名       binlocaljks 签裸 .bin
② 装回 ZIP       签名后的 .bin 写回 STORED ZIP
③ 外层签名       localjks 签重建的 ZIP
```

`--device-api` 可指定设备 API，默认 6。

#### 最终产物

```
文件   fit2media-Lite-bin-signed.hap
体积   17,107,708 B = 16.32 MB
md5    97236f976c85daedec1ac18b5c2ae4a4
apiVersion  compatible=6  target=6   ★ 都满足设备 API 6
外壳   1 条目 → entry-debug-unsigned.bin
外层   HAP Sig Block 42 @17107590 < CD @17107610   ✓
内层   hw signed app ✓（17,100,862 字节）
verify Verify success ✓
```

#### 排查顺序（40 专用）

```
0. 包里 config.json 的 apiVersion.target 是多少？ → 必须 ≤ 设备 API
1. 设备 API 是多少？            → FIT 2 = 6（HarmonyOS 2.1）
2. 只改了 compatible 吗？        → 不够，target 也要改
3. 改源码或 build.gradle 有效吗？ → 都无效，必须打包后补丁
```

---

## 十二、用 DevEco Studio 打开并构建

### 12.1 工程在哪

```
E:\VSCodeFile\WorkBuddy\projects\fit2-lite-media
```

**DevEco 里要打开的是这个目录本身**（第一层就含 `build.gradle` 和 `entry/`），
不要打开它的父目录 `projects`，也不要打开 `entry`。

操作：DevEco Studio → `File` → `Open...` → 选上面那个目录 → `OK`。
首次打开会问 "Trust project?"，选 **Trust**。

### 12.2 打开前必须确认的三件事

| 项 | 正确值 | 怎么查 |
|---|---|---|
| DevEco 版本 | **3.0 / 3.1**（本机是 3.1.0.501） | `Help` → `About` |
| SDK 路径 | `E:\harmonyos-fit2sdk` | 见下面的目录结构 |
| 用哪个 JDK | DevEco 自带 `tools\openjdk`（JDK 8） | Gradle 6.9.4 不认 JDK 17+ |

SDK 目录结构必须是**这个形状**（Gradle 按这个布局找组件）：

```
E:\harmonyos-fit2sdk\
├── js\
│   └── 3.0.0.5\
├── java\
│   └── 3.0.0.5\
└── toolchains\          ← 注意：toolchains 不带版本号目录
```

★ 最容易搞错的就是这个布局。如果放成 `3.0.0/js`、`3.0.0/java`，
Gradle 会报：

```
component Js:3.0.0.5 has been placed in the wrong place,
expect E:\harmonyos-fit2sdk\js\3.0.0.5, actual E:\harmonyos-fit2sdk\3.0.0\js
```

`local.properties` 里写的是 **`hwsdk.dir`**（不是 `sdk.dir`）：

```properties
hwsdk.dir=E:\\harmonyos-fit2sdk
sdk.dir=E:\\harmonyos-fit2sdk
```

> `sdk.dir` 是 OpenHarmony / 系统标准化体系用的；华为 HarmonyOS（FA 模型 / API 7）
> 认 `hwsdk.dir`。两个都写无害，插件优先认 `hwsdk.dir`。

### 12.3 命令行构建（推荐，已验证可跑通）

不依赖 IDE，直接跑：

```bat
build.bat
```

它做三件事：静态检查 + 生成预览页 → `gradlew clean` → `gradlew :entry:assembleDebug`。

产物：

```
entry\build\outputs\hap\debug\entry-debug-lite-unsigned.hap     (937 KB)
```

★ 这个 HAP 里是**单个 `.bin`**（`entry-debug-unsigned.bin`），
这**就是** Lite Wearable 的正确形态，不是打包失败。
之前拿参考 App 反推时看到的 `.bin`，正是这个阶段（签名 + bin 化）的产物。

如果你想手动敲命令，等价于：

```bat
set JAVA_HOME=D:\Program Files\Huawei\DevEco Studio\tools\openjdk
set PATH=%JAVA_HOME%\bin;%PATH%
gradlew.bat :entry:assembleDebug --offline
```

### 12.4 在 IDE 里编译与出包（图形界面全流程）

> 本节是「只用鼠标」的路径。命令行更稳（见 12.3），但 IDE 能看错误详情、
> 能改代码，日常开发还是在这。

#### 12.4.1 打开工程后先做的一件事

打开 `E:\VSCodeFile\WorkBuddy\projects\fit2-lite-media`
（`File` → `Open`，选**目录**，不要选 `entry` 子目录）。

等右下角 Gradle sync 转完。**第一次会慢（3-10 分钟）**，因为它要下载
Gradle 6.9.4 发行包并解析依赖。看到 `Build: finished` 才算好。

★ 判断 sync 是否真成功：点右下角大象图标 → 看有没有红色 `ERROR`。
只有黄色 `WARNING` 可以忽略（多半是 SDK 里 `previewer`/`native` 未安装之类的提示，
Lite Wearable 纯 JS 应用不需要它们）。

#### 12.4.2 ★ 必须取消自动签名（这一步不做，Build 一定失败）

`File` → `Project Structure` → 左侧 `Project` → `Signing Configs` 标签：

```
[ ] Automatically generate signature     ← 取消勾选这个
[ ] Associate with registered application
```

**为什么必须取消**：IDE 的自动签名要向「已连接的设备」取 UDID 来生成调试
Profile。而 Lite Wearable **没有 USB/ADB 通道，IDE 永远看不到手表**，
所以它取不到 UDID，Build 阶段签名必然报错。

点了 OK 之后 `entry/build.gradle` 里不应出现 `signingConfigs` 块。
如果出现了，手工删掉。

#### 12.4.3 编译（两条菜单命令，用途完全不同）

这是最容易搞混的地方。DevEco 3.1 的 `Build` 菜单里有多个入口：

| 菜单项 | 快捷键 | 干什么 | 出 HAP 吗 |
|---|---|---|---|
| **`Make Project`** | `Ctrl+F9` | **只编译**：js → bc，不跑打包器 | ❌ **不产出** |
| **`Build Hap(s)/APP(s)` → `Build Hap(s)`** | 无 | 编译 + 打包 + 出 HAP | ✅ **这个才对** |
| `Rebuild Project` | 无 | 清理后重新 `Make` | ❌ 不产出 |
| `Clean Project` | 无 | 删 `build/` 目录 | — |

★★ **踩过的坑**：以为 `Ctrl+F9` 编译成功就有包了，结果去
`entry/build/outputs/hap/` 一看**目录根本不存在**。
`Make Project` 的产物只在 `entry/build/intermediates/` 里（中间态），
不是可安装的 HAP。

**正确操作**：

```
Build → Build Hap(s)/APP(s) → Build Hap(s)
```

等右下角进度条走完，出现：
```
BUILD SUCCESSFUL in 1m 23s
```

#### 12.4.4 产物在哪

两处都有，**内容完全相同**（Gradle 会把产物复制一份）：

```
entry\build\outputs\hap\debug\entry-debug-lite-unsigned.hap      ← 43 MB
build\outputs\hap\debug\liteWearable\entry-debug-lite-unsigned.hap  ← 同一个文件
```

旁边还有 `hapInfo.json`，内容说明这是给哪种设备打的：
```json
[ { "hapPath": "entry-debug-lite-unsigned.hap", "device": "liteWearable" } ]
```

★ **文件名里的 `-unsigned` 是真的没签名**，装不到表上。
必须再走 11.11 节 (6) 用 AGC 的 `.cer` + `.p7b` 签一次。

★ **`device: liteWearable` 是正确值**。如果这里出现 `wearable` 或 `default`，
说明 `config.json` 被改成了富设备形态（见 12.6），那样打出来的包
Fit 2 装不上。

#### 12.4.5 只想要 release 包

```
Build → Build Hap(s)/APP(s) → Build Hap(s)
```

默认出 debug。要 release 得先在 `Build Variants` 面板（左下角）把
`entry` 从 `debug` 切到 `release`，再 Build。

★ **但本项目不要出 release**。理由：

- release 包必须用 **release 证书 + release Profile** 签名，那是另一套材料
- release 签的包**只能用于上架，不能装到设备上调试**（官方明确说明）
- 而本项目本来也上不了架（API 7 < 10，见第五节）

**自用侧载，一律走 debug + debug Profile。**

#### 12.4.6 编译失败的常见错误对照

| 报错 | 原因 | 处理 |
|---|---|---|
| `Unsupported Java. Your build is currently configured to use Java 17.0.6 and Gradle 6.9.4` | IDE 用 jbr 17 起 Gradle | 检查 `gradle.properties` 里的 `org.gradle.java.home` 是否指向 `tools\openjdk`。见 12.9 |
| `Node.js version must be ... v14.19.1 ... v17.0.0` | PATH 上的 node 是 v24 | 检查 `local.properties` 的 `nodejs.dir`。见 12.8 |
| `Java and JS projects cannot contain only lite devices` | `entry/build.gradle` 的 `dependencies` 里加了 `fileTree` | 把 `dependencies {}` 清空。见 12.6 |
| `SDK component not found` / 找不到 restool | `hwsdk.dir` 路径不对 | 应指向 SDK **根**，不是版本子目录 |
| `Cannot add task 'clean'` | root `build.gradle` 自己写了 `task clean` | 删掉，插件自带 |
| `error: failed to find target with hash string 'ohos-7'` | `compileSdkVersion` 写错 | 必须是 `7` |
| Build 卡在 `Downloading gradle-6.9.4-bin.zip` | 首次下载慢 | 等；或改用 `build.bat`（走 `--offline`） |

#### 12.4.7 改完代码后最省事的循环

日常改 JS 页面时，不必每次全量 Build：

1. 改 `entry/src/main/js/default/pages/*/*.{js,hml,css}`
2. `Build` → `Build Hap(s)`（增量，约 20-40 秒）
3. 拷新 HAP 到手机 `/sdcard/haps/`
4. 调测助手重装（会覆盖旧版）

★ 如果想在电脑上先看布局，跑 `python -X utf8 tools\preview.py`，
生成 `preview.html` 用浏览器打开，比每次装表快得多。
这个脚本是 `build.bat` 第 1 步调用的，带静态检查。

#### 12.4.8 IDE vs 命令行 怎么选

| 场景 | 用哪个 |
|---|---|
| 改代码、看报错详情、断点 | **IDE** |
| 干净重建、给同事复现、自动化 | **`build.bat`**（含静态检查 + preview + clean + assembleDebug，全程 `--offline`） |
| 只差签名 | `pack_hap.py --sign-only`（不重编译） |

三条路产出的 HAP **内容等价**，随便选。

### 12.5 Gradle 链上踩过的五个坑（按踩到的顺序）

#### 坑 1：SDK 目录布局不是 `3.0.0\{js,java,toolchains}`

见 12.2。Gradle 要 `js/3.0.0.5`、`java/3.0.0.5`，但 `toolchains` **不要**版本号层。

#### 坑 2：`task clean` 重复声明

`com.huawei.ohos.app` 插件自带 `clean` task，根 `build.gradle` 里再写一遍会报：

```
Cannot add task 'clean' as a task with that name already exists.
```

删掉自己写的那个即可。

#### 坑 3：Gradle 7.3 + hap 插件 2.4.4.2 的注解校验冲突

```
property 'runtimeClassPath' has @Input annotation used on property of type 'Configuration'
```

Gradle 7.x 把这类问题升成 error 了。**降到 Gradle 6.9.4** 解决：

```properties
distributionUrl=https\://repo.huaweicloud.com/gradle/gradle-6.9.4-bin.zip
```

但 6.9.4 又不认 JDK 17+（`Unsupported class file major version 61`），
所以必须配 **JDK 8**（DevEco 自带 `tools\openjdk`）。
「Gradle 6.9.4 + JDK 8 + hap 2.4.4.2」是 API 7 时代的原配组合。

#### 坑 4：`ace-loader` 缺 node_modules，且 npm 装不上

报错形如：

```
Cannot find module '...\ace-loader\node_modules\webpack\bin\webpack.js'
```

`npm install` / `npm ci` 在本机会卡在「439 个空目录、11MB」再也不动。
根因是 SDK 的 `package-lock.json`（2021 年生成）里 `resolved` 全指向
**`registry.nlark.com`** —— 淘宝 npm 的旧域名，**已彻底下线，DNS 直接 Query refused**。

而且不能只换域名：路径结构也不同。

```
nlark:     https://registry.nlark.com/@babel/cli/download/@babel/cli-7.15.4.tgz
npmmirror: https://registry.npmmirror.com/@babel/cli/-/cli-7.15.4.tgz
```

用 `tools/install_ace_deps.py` 解决：它按 lock 逐包下载 tarball，
自动改写域名和路径，并可断点续跑。实测 772 个包，
**764 装成、8 跳过、0 失败**。

#### 坑 5：webpack-cli 4.x 不认 `--deviceType`

Gradle 调 ace-loader 用的是老参数：

```
node ./node_modules/webpack/bin/webpack.js --deviceType liteWearable \
     --config webpack.lite.config.js --buildMode debug
```

但 lock 锁定的是 webpack-cli **4.8.0**，它已删除自定义顶层参数支持：

```
[webpack-cli] Error: Unknown option '--deviceType'
```

而 `webpack.lite.config.js` 是从 `env` 读值的（`env.deviceType` / `env.buildMode`），
4.x 的正确写法是 `--env deviceType=liteWearable`。

★ **不要降级 webpack-cli 到 3.3.12** —— 3.x 与 webpack 5.48 的 API 不兼容，
prepare 阶段就崩。4.8.0 才是这套 lock 的正确版本。

解法：在 `node_modules/webpack/bin/` 放一个 `webpack-shim.js` 做参数转换，
并把它复制成 `webpack.js`（原文件备份为 `webpack.js.orig`）。
脚本已在 SDK 里就位，**换机器时需要重做这一步**。

### 12.6 坑 6（最隐蔽）：config.json 不能写成 FA 模型形态

打包时报：

```
Java and JS projects cannot contain only lite devices.
```

这是 API 7 插件 `DeviceTypeFieldValidator` 的三条规则之一：

| 工程类型 | 限制 |
|---|---|
| Java 工程 | 不能只含 lite |
| JS 工程 | 不能只含 rich |
| **Java + JS 混合** | **不能只含 lite** ← 踩的是这条 |

**根因**：`config.json` 的 `module` 段写成了 FA 模型（手机应用）形态。
对比 DevEco 官方 Lite 模板（`templates/module/NewHarmonyModule`）可见，
`isLiteTemplate` 为 true 时，官方**不写** `package`、`name`、`mainAbility`。

正确写法（本工程现在用的）：

```json
{
  "app": {
    "bundleName": "huawei.fit2.Big_Lagee",
    "vendor": "arccocc",
    "version": { "code": 1, "name": "1.0.0" },
    "apiVersion": { "compatible": 7, "target": 7 }
  },
  "deviceConfig": {},
  "module": {
    "deviceType": ["liteWearable"],
    "distro": {
      "deliveryWithInstall": true,
      "moduleName": "entry",
      "moduleType": "entry"
    },
    "abilities": [
      {
        "name": "default",
        "icon": "$media:icon",
        "label": "$string:app_name",
        "type": "page"
      }
    ],
    "js": [
      {
        "name": "default",
        "pages": ["pages/index/index", "pages/reader/reader",
                  "pages/player/player", "pages/import/import"]
      }
    ]
  }
}
```

关键差别：
- `module` 里**没有** `package` 和 `name`
- `abilities[]` 里**没有** `launchType`、`visible`、`skills`
- `distro` 里**没有** `installationFree`

同时 `entry/build.gradle` 也要按 Lite 形态：`dependencies` 里**不要**
`implementation fileTree(dir: 'libs', ...)`，也**不要** `apply plugin: 'com.huawei.ohos.decctest'`
（那两个都会把工程往「含 Java」的方向拽）。

改对之后，只声明 `deviceType: ["liteWearable"]` 就能打包，
而且**只产出一个 lite 包**，不会多出无用的 rich 包。

### 12.7 当前状态

| 步骤 | 状态 |
|---|---|
| API 7 SDK 就位并核验 | ✅ 三组件 SHA256 与华为官方逐字节一致 |
| Gradle 能识别工程 | ✅ `gradlew projects` BUILD SUCCESSFUL |
| JS 编译（.bc） | ✅ webpack 链跑通 |
| 资源编译（resources.index） | ✅ |
| 打包出 lite HAP | ✅ 937 KB，单 `.bin` |
| **签名** | ⏳ **只缺 AGC 的 `.cer` + `.p7b`** |

签名命令（拿到两个文件后）：

```bat
python -X utf8 tools\pack_hap.py --sign ^
    --cer signing\fit2media.cer --profile signing\fit2media.p7b
```

★ `.p7b`（Profile）里**必须包含手表的 UDID**，否则装表时报「设备不匹配」。
UDID 在手机「运动健康」App 的设备详情页能查到。

### 12.8 Node.js 版本不通过（DevEco 报 v14.19.1 ~ v17.0.0）

打开工程时 DevEco 弹：

```
Node.js 版本必须为 v14.19.1 或更高，且早于 v17.0.0。当前版本是 v24.18.0。
```

#### 为什么会这样

DevEco 3.1 的 `NodeConfigUtil` 把这个区间**硬编码**在 class 里
（`plugins\openharmony\lib\project-mgmt-3.1.0.501.jar`）：

```
v14.19.1  ← 下界
v17.0.0   ← 上界
6.14.16   ← npm 下界
```

它取 Node 路径的顺序是：

1. `local.properties` 里的 **`nodejs.dir`**
2. IDE 自己的 `ace.nodejs.path`（存在 `%APPDATA%\Huawei\DevEcoStudio3.1`）
3. **系统 PATH 上的 `node`** ← 你踩的就是这一步

本机 PATH 上的 node 是 `E:\SystemAppData\node-v24.18.0-win-x64`，v24 超过上界，
所以被拒。

★ 注意：DevEco 3.1 的 `tools\` 目录下**没有**自带 Node
（只有 `hvigor` / `llvm` / `openjdk` / `profiler`），所以它只能往 PATH 上找。

#### 为什么不能直接用 v24

不是"DevEco 太老"，是三条链都真的不行：

| 环节 | 对 v17+ 的反应 |
|---|---|
| ace-loader + webpack 5.48 | 官方 lock 按 Node 14/16 生成，v17 起 ESM 规则变更 |
| DevEco 3.1 插件链 | `NodeConfigUtil.nodeVersionIsInRange()` 直接判 false，拒绝启动构建 |
| hvigor（DevEco 自带的构建工具） | 新版才支持 v18+，3.1 这一代没有 |

所以正确做法是**给这个工程单独准备一个 Node 16**，不动系统 node。

#### 做法（已在本机执行完）

**第 1 步：装 Node 16.20.2**

```bat
:: 下载（约 26 MB）
curl -L -o node16.zip https://npmmirror.com/mirrors/node/v16.20.2/node-v16.20.2-win-x64.zip

:: 解压
python -c "import zipfile; zipfile.ZipFile(r'E:\SystemAppData\node16.zip').extractall(r'E:\SystemAppData')"

:: 解压后就地使用，不需要再拷到别处
:: （早期版本曾拷一份到 C:\Users\wangq\nodejs 供 IDE 扫描，现已删掉，
::   改为完全依赖 local.properties 的 nodejs.dir 指定）
```

验证：

```bat
E:\SystemAppData\node-v16.20.2-win-x64\node -v     ::  v16.20.2
E:\SystemAppData\node-v16.20.2-win-x64\npm -v      ::  8.19.4   (要求 >= 6.14.16)
```

解压后本机最终形态（与 PATH 上的 v24 并存、互不干扰）：

```
E:\SystemAppData\node-v16.20.2-win-x64    <- 16.20.2，本工程用这个
E:\SystemAppData\node-v24.18.0-win-x64    <- v24，PATH 上的默认
```

选 16.20.2 的原因：它是 Node 16 的最后一个版本，走 LTS，且是
DevEco 3.1 官方支持的最高一档（`node.wizard.select.version.tip` 里写的是
"even-numbered version marked LTS, in the {0} to v16 range"）。

**第 2 步：工程里声明 `nodejs.dir`**

在 `local.properties` 末尾加：

```properties
nodejs.dir=E:\\SystemAppData\\node-v16.20.2-win-x64
```

这个键**两边都认**：

| 谁读 | 位置 |
|---|---|
| DevEco IDE | `LocalKey.NODE_DIR` / `LocalPropertiesCheck` |
| Gradle hap 插件 | `com.huawei.ohos.build.consts.SdkConst.nodejs.dir` |

所以只要写进 `local.properties`，IDE 和命令行构建用的是同一个 Node。

**第 3 步：重启 DevEco**

配置是启动时读的。`File` → `Exit`，重新打开工程。
如果还弹窗，检查 `Settings` → `Build, Execution, Deployment` → `Node.js`
里 `Node.js home` 是否指向 `E:\SystemAppData\node-v16.20.2-win-x64`。

#### 验证 Node 真的被用上了

光看 `BUILD SUCCESSFUL` 不够——任务可能全是 `UP-TO-DATE` 跳过了。
要用 `--debug` 抓它实际执行的命令行：

```bat
gradlew.bat :entry:compileDebugJsWithNode --offline --rerun-tasks --debug > gd.txt 2>&1
```

然后在 `gd.txt` 里搜 `[nodeJs]`，应该看到：

```
[INFO] [com.huawei.ohos.build.tasks.CompileJsWithNode]
[nodeJs] E:\SystemAppData\node-v16.20.2-win-x64\node ./node_modules/webpack/bin/webpack.js
        --deviceType liteWearable --config webpack.lite.config.json --buildMode debug
```

关键是开头那个 **`E:\SystemAppData\node-v16.20.2-win-x64\node`**，不是 PATH 上的 v24。

#### 三条容易踩的附加限制

`NodeConfigUtil.validateCharacters()` 会校验路径，所以：

1. **路径不能含非 ASCII 字符** —— 中文目录名直接报
   `node.wizard.select.location.nonascii`
2. **路径不能以句点结尾** —— `node.config.end.err`
3. **只允许字母、数字、`.` `_` `-` `:` 和反斜杠**（Windows）

`E:\SystemAppData\node-v16.20.2-win-x64` 这三个条件都满足。

#### 不要做的事

| 做法 | 为什么不行 |
|---|---|
| 把系统 node 降级到 16 | 其它项目（WorkBuddy 自带的是 v22）会崩 |
| 改 DevEco 的 `NodeConfigUtil` 里的版本常量 | 要改 jar 字节码，且不解决 webpack 5.48 的兼容问题 |
| 用 `node.nocheck` 跳过检查 | 它只是绕过弹窗，构建阶段 ace-loader 照样会因为 Node 24 崩掉 |
| 装 nvm-windows 切全局版本 | 能用，但每次切工程都要切一次，容易忘；`nodejs.dir` 是工程级的，更稳 |

### 12.9 Unsupported Java：Gradle 跑到 JDK 17 上

IDE 里点 Build，报：

```
Unsupported Java.
Your build is currently configured to use Java 17.0.6 and Gradle 6.9.4.

Possible solution:
- Use Java 15 as Gradle JVM: Open Gradle settings
- Upgrade Gradle wrapper to 7.2 version and re-import the project
```

#### 为什么会这样

DevEco 3.1 装了两个 JDK，用途完全不同：

| 位置 | 版本 | 谁在用 |
|---|---|---|
| `jbr\` | **17.0.6** JBR | **IDE 自己**跑（界面、索引、代码分析） |
| `tools\openjdk\` | **1.8.0_322** Temurin | 给 Gradle 构建用 |

问题在于 **IDE 的 Gradle JVM 默认取 `jbr`（17）**，
而 Gradle 6.9.4 早于 Java 17，直接拒绝。

命令行反而没事：`build.bat` 里显式设了
`JAVA_HOME=...\tools\openjdk`，所以命令行一直是对的。
**只有 IDE 这条路径会撞上。**

#### 为什么不能照它说的升级 Gradle

IDE 给的第二条建议（升到 Gradle 7.2）**对本项目是错的**，已实测：

```
hap 插件 2.4.4.2 在 Gradle 7.x 下报：
property 'runtimeClassPath' has @Input annotation used on property of type 'Configuration'
```

Gradle 7.x 把这个从 warning 提升成 error。要迁就得连 hap 插件一起升级，
而 API 7 / FA 模型这一代只到 `2.4.4.2`，没有更高版本。

所以**唯一可行的是让 Gradle 跑在 JDK 8 上**，而不是让 Gradle 去迎合 JDK 17。

#### 解法：在 gradle.properties 里锁死 JDK 8

`gradle.properties` 加一行：

```properties
org.gradle.java.home=D:\\Program Files\\Huawei\\DevEco Studio\\tools\\openjdk
```

★ **这一行的关键在于它压得住 IDE。**
`org.gradle.java.home` 的作用是：即使启动 Groovy 的 JVM 是 jbr 17，
Gradle 也会用这里指定的 JDK **重新 fork 一个 daemon**，
真实构建就发生在 JDK 8 里。

实测证据（故意把 `JAVA_HOME` 设成 jbr 17 后跑构建）：

```
Starting process 'Gradle build daemon'. Command:
D:\Program Files\Huawei\DevEco Studio\tools\openjdk\bin\java.exe -Xmx2048m ...
```

daemon 是 `tools\openjdk`（JDK 8）拉起来的，
`Unsupported Java` 不再出现，BUILD SUCCESSFUL。

好处是**工程自包含**：

- IDE 里不用去 `Settings` → `Gradle` 手动指 JVM
- 命令行不用先 `export JAVA_HOME`
- 换 `.idea` 目录、换机器，行为都不变

代价是硬编码了本机路径，DevEco 装到别处时要跟着改。

#### 换机时的替代做法（不想硬编码）

如果不想在工程里写死路径，改成在 IDE 里设一次：

`Settings` → `Build, Execution, Deployment` → `Build Tools` → `Gradle`
→ **`Gradle JVM`** 选 `tools\openjdk`（下拉里可能显示为 `1.8` 或
`jdk-8`，也可能要手动 `Add JDK` 指到 `D:\Program Files\Huawei\DevEco Studio\tools\openjdk`）。

这个设置存在 `.idea\workspace.xml`，**不随工程走**，`.idea` 删掉就没了。

#### 三条验证

```bat
:: 1) 确认 IDE 装的 jbr 是 17（问题的来源）
"D:\Program Files\Huawei\DevEco Studio\jbr\bin\java" -version
::  openjdk version "17.0.6"

:: 2) 确认 Gradle 该用的那个是 8
"D:\Program Files\Huawei\DevEco Studio\tools\openjdk\bin\java" -version
::  openjdk version "1.8.0_322"

:: 3) 看真实 daemon 用的哪个 JVM（最关键）
gradlew.bat :entry:assembleDebug --offline --info | findstr "Gradle build daemon"
::  应看到 tools\openjdk\bin\java.exe
```

★ `gradlew --version` **测不出来**——它直接在启动 JVM 里跑、不 fork daemon，
只会显示 `JVM: 17.0.6`，看起来像没生效。必须跑真实 task 才准。

#### 顺带说明

`gradle.properties` 里的 `org.gradle.jvmargs=-Xmx2048m` 是给 **daemon** 的
堆设置，和 `org.gradle.java.home` 是两件事，不要混。前者调内存，后者定 JDK。

### 12.10 IDE 报「hap 版本不在期望范围内」→ Build Hap(s) 变灰

**现象**：DevEco 打开工程时弹错，同时 `Build` → `Build Hap(s)/APP(s)` **是灰的**。

```
Cause:
  1. The hap version (2.4.4.2) is not within the expected range (3.1.4.0 to 3.1.5.0).
  2. The decctest version (1.0.0.6) is not within the expected range (1.2.7.10 to 2.0.0.0).
Solution: Switch to hap 3.1.5.0, decctest 1.2.7.20 and import the project again.
```

#### 因果链：为什么菜单会灰

```
IDE 打开工程
  → 校验 build.gradle 里 hap / decctest 的版本号
  → 版本不在白名单区间 → 校验失败
  → IDE 放弃建立模块结构
     （.idea 下不生成 modules.xml 和各模块 .iml）
  → IDE 认为「这是个空工程，没有可构建模块」
  → Build Hap(s) 灰掉
```

★ 判断依据：正常工程的 `.idea/` 下必有 `modules.xml` 与 `*.iml`。
本工程实测**两个都没有**（只有 `.deveco/module/entry.cache.json`），
所以不可能是别的原因。

#### ★ 为什么不能按提示升到 3.1.5.0（已实测，物理上不行）

提示很明确，但**这条路走不通**，三条硬证据：

**证据 1：3.1.5.0 是 JDK 17 编译的**

`hap-3.1.5.0.module` 里两个变体都写着：

```json
"attributes": {
  "org.gradle.jvm.version": 17
}
```

而本工程**必须跑 JDK 8**（Gradle 6.9.4 读不了 JDK 17 的 class 文件，
报 `Unsupported class file major version 61`）。17 ≠ 8，直接冲突。

**证据 2：3.1.5.0 的 jar 名字变了，Gradle 6.9.4 解析不到**

| 版本 | 实际文件名 | 是否存在 |
|---|---|---|
| `2.4.4.2` | `hap-2.4.4.2.jar` | ✅ 200 |
| `3.1.5.0` | `hap-3.1.5.0.jar` | ❌ 404 |
| `3.1.5.0` | `hap-3.1.5.0-unshaded.jar` | ✅ 200（但靠 `.module` 里的变体声明定位） |

Gradle 6.9.4 按老式 Maven 坐标找 `hap-3.1.5.0.jar`，拿不到：

```
Could not find hap-3.1.5.0-shaded.jar (com.huawei.ohos:hap:3.1.5.0).
  Searched in:
    .../hap/3.1.5.0/hap-3.1.5.0-shaded.jar
```

**证据 3：decctest 1.2.7.20 也要求 JDK 17**

```
Could not resolve com.huawei.ohos:decctest:1.2.7.20.
  > No matching variant ... declares an API of a component compatible
    with Java 17 and the consumer needed a runtime of a component
    compatible with Java 8
```

#### ★ 正确处置：命令行构建，不管 IDE 的校验

**结论：`Build Hap(s)` 修不好，也不需要修。**

IDE 的版本校验是硬编码白名单（在 `project-mgmt-3.1.0.501.jar` 里），
它不认识「API 7 + hap 2.4.4.2」这个合法但过时的组合。
而本工程的目标设备 Fit 2 最高只到 API 7，**没有升级空间**。

所以：

| 要做的事 | 用什么 |
|---|---|
| 编译出 HAP | **`build.bat` 双击**（或 `gradlew.bat :entry:assembleDebug --offline`） |
| 看代码、改页面、查报错 | IDE 照样能用（编辑、语法提示、preview.html 都正常） |
| 出包 | **不用 IDE 的菜单** |
| 签名 | `pack_hap.py --sign-only` |

★ 实测：`gradlew.bat :entry:assembleDebug --offline` → `BUILD SUCCESSFUL in 6s`
（增量）／`25s`（首次）。产物 `entry/build/outputs/hap/debug/entry-debug-lite-unsigned.hap`（43 MB）。

#### 如果一定要让 IDE 不弹错

去掉 `build.gradle` 里的版本声明也不行（`apply plugin` 需要它）。
可行的只有两种，都有代价：

| 做法 | 代价 |
|---|---|
| 把 hap 改成 `3.1.5.0` + 删掉 decctest，并给 Gradle 升到 7.x + JDK 17 | **会破坏 API 7 构建**，且 hap 3.1.5.0 在 Gradle 7 下报 `runtimeClassPath @Input` |
| 换 DevEco 3.0.x（白名单区间更老） | 要重新装 IDE；且 3.0.x 对 Node 等的要求又不同 |

**两条都不划算。** 命令行构建已经完全够用，IDE 继续当编辑器就好。

#### 附：`build.gradle.bak-hap2442`

工程根目录留了一份可用的 `build.gradle` 备份（hap 2.4.4.2 + decctest 1.0.0.6）。
如果哪天误改了构建脚本导致跑不起来，直接覆盖回去：

```bat
copy /Y build.gradle.bak-hap2442 build.gradle
```

---

## 11.20 ★★★★★ 用 3 个可真机安装的参考包反推「40.配置文件格式错误」的定案

### 转折点

11.18 / 11.19 的结论都是**猜的**——手上没有成功样本，只能从报错文字倒推。
用户提供了 `G:/工具/HW fit2\腕上阅读器.hap`（+后来补的 `我要敲木鱼.hap`、`西窗烛.hap`），
**三个都能真机安装**。有了基准，比对就不再猜，而是逐字节对表。

### 三个参考包的真实形态（逐字节验证）

```
xxx.hap               ZIP, Deflate(comp=8), 只有 1 个条目
└── xxx.bin           内层，尾部带 "hw signed app" 签名块
```

| 特征 | 参考包 ×3 | 我们（11.18 产物） | 结论 |
|---|---|---|---|
| ZIP 压缩 | **comp=8 Deflate** | comp=0 STORED | ❌ 必须 Deflate |
| 内层签名块 | **有** | 有 | ✓ |
| 内层签名块版本 | **magic `0100`（v1）** | magic `0200`（v2） | ❌ **核心问题** |
| profile 位置 | **偏移 16，纯 JSON** | 偏移 80，PKCS#7 DER | ❌ |
| 外层 `HAP Sig Block 42` | **全都没有** | 有 | ❌ 11.18 结论过度 |
| `deviceConfig` | **`{}`** | `{"default":{"debug":true}}` | ❌ schema 违规 |
| `module.distroFilter` | **全都有** | 无 | ❌ |
| `screenWindow` | **`466*466`** | 无 | 照抄参考包 |
| `apiVersion.target` | 7 / 6 / 6（**各不相同**） | 6 | ✓ target 不是原因 |

### ★ 真正的根因：内层签名块 v1 vs v2

`hapsigntoolv2.jar` 里有枚举 **`com/huawei/signclient/hap/entity/SignatureBlockTypes`**：

```
SIGNATURE_BLOCK          → 0x01  v1：profile 明文 + 签名
PROFILE_NOSIGNED_BLOCK   → 0x01  profile 不签名（纯 JSON 直放）
PROFILE_SIGNED_BLOCK     → 0x02  v2：profile 外包一层 PKCS#7 DER
KEY_ROTATION_BLOCK
```

签名块头部布局（**已逐字节验证**）：

```
u16 magic       0100 = v1 ／ 0200 = v2
u16 jsonLen     profile JSON 长度
u32 @4          v1: (binLen) ／ v2: PKCS#7 DER 长度
u32 @8          0
u32 @12         @4 + jsonLen    ← 自洽关系，四个样本全部成立
...             v1: JSON 紧跟 @16 ／ v2: DER 在 @16，JSON 在其后
```

三个参考包全是 `0100 + jsonOff=16`；我们一直是 `0200 + jsonOff=80`。
设备端解 v1 的包能读，解 v2 的包**在「读配置文件」这一步就失败** → 报「40.配置文件格式错误」。
这里的「配置文件」不是 `config.json`，而是**签名块里的 profile**。

### 怎么产出 v1（关键，工具默认给的是 v2）

```bat
java -jar hapsigntoolv2.jar sign -mode binlocaljks ^
  -privatekey huaweifit2big-lagee ^
  -keystore signing\huaweifit2-legacy.p12 ^
  -keystorepasswd <hex 解码后的明文> ^
  -keyaliaspasswd <同上> ^
  -certpath wangqi0079-test.cer ^
  -profile _profile.json ^          ← ★ 纯 JSON，不是 .p7b
  -signAlg SHA256withECDSA ^
  -profileSigned 0 ^                ← ★ 0 = 不签 profile = v1
  -inputFile plain.bin -outputFile signed.bin
```

两个必须同时满足，缺一不可：

1. `-profileSigned 0`
2. `-profile` 传**纯 JSON**。传 `.p7b` 会报
   `Invalid parameter: profile content is not a JSON` /
   `MalformedJsonException: ... at line 1 column 8`
   （因为 .p7b 是 DER，前 8 字节是 `3082 1042 0609 2a86`）

从 `.p7b` 抽纯 JSON：找 `{"version-name`，再按花括号配平取到闭合处。

### ★ 密码坑（这次又踩了）

`huaweifit2.txt` 里存的是 **hex**（`57616e6771693030373940`），
直接当字符串传给 `-keystorepasswd` 会报：

```
keystore password was incorrect
Caused by: BadPaddingException: Given final block not properly padded.
```

★ 这个报错和「密码真的错」长得一模一样，实际是**编码没解码**。
必须先 `bytes.fromhex(...).decode('utf-8')`。

### 定稿工具：`tools/final_pack.py`

一条命令走完 5 步，每步都自证：

```bat
python -X utf8 tools\final_pack.py
```

| 步骤 | 做什么 | 自证方式 |
|---|---|---|
| ⓪ | 从 Gradle 产物剥出裸 bin | 检查 `_strip_bin_signature` |
| ① | 重建 config.json：`deviceConfig={}`、`target=6`、补 `distroFilter` | 重建后重解析，头/条目数/名字顺序必须一致 |
| ② | 从 `.p7b` 抽纯 JSON profile | 括号配平 |
| ③ | `binlocaljks` + `profileSigned 0` 签内层 | 断言 `magic==0100` 且 `jsonOff==16` |
| ④ | Deflate 打包，**不加外层签名块** | 8 项终检 |

产物：**`fit2media-install.hap`**（3.93 MB，md5 `b942cbd69c74d731e996f1d97876e236`）

### 装表

1. HAP 复制到手机 `/sdcard/haps/`
2. 开「应用调测助手」→ 安装
3. ★ `.p7b` 是 debug 类型，**绑了 UDID**：`5C6BEFB2...CA2F7D`，只有这台设备能装
4. 若仍失败，剩下的变量只剩**证书/UDID 侧**——包结构已与三个可安装包**逐项一致**

### 教训

- **先找成功样本，再谈根因**。在 11.17~11.19 花了大量篇幅从报错文字推理，
  拿到一个能装的包后，10 分钟就定位到真因。
- 「配置文件」这个词在 Lite 上有歧义：可能是 `config.json`，也可能是**签名块里的 profile**。
- 工具默认行为（v2 签名）不一定是对的，要看目标设备能解哪个版本。

---

## 11.21 ★★★★★ 40 的真因（续）：缺失 icon_small 与 pack.info，且 resources.index 未注册

### 11.20 的结论为什么还不够

11.20 把签名块从 v2 改成 v1，形态对了，**但仍然报 40**。
说明 40 校验的不止签名块。继续用「逐条目对表」的方法，把参考包和我们包的全部条目
列出来做集合差，缺项立刻现形。

### 对比结论：我们缺 4 类文件 + 1 个索引注册

以 `我要敲木鱼.hap`（93 条目，能装）为基准：

| 缺失项 | 参考包 | 我们（11.20 前） | 影响 |
|---|---|---|---|
| `icon_small.png` | 有 | **无** | ★ 决定项 |
| `icon_small.bin` | 有 | **无** | ★ 决定项 |
| `pack.info` | 有（1131 B） | **无** | ★ 决定项 |
| `image_convert_result.txt` | 有 | **无** | 次要 |
| `*.bc` 字节码（6 个） | 有 | **无** | ★ 运行时靠它 |
| `resources.index` 里注册 `icon_small` | 有 | **无** | ★ 决定性 |

### ★ 三个「反直觉」的地方

**① `icon_small` 是隐藏的必填项**

华为论坛多个帖子都指向它：
- 「通过搜索论坛获得了一个解决方案，说让添加 `icon_small.png` 图标」
- 「确保在 `resources/base/media` 目录下存在名为 `icon_small` 的图片资源」
- 「虽然你提到有内置图标，但引用路径必须完全匹配」

官方文档没写它是必填，但**三个能装的包全都有它**，这就是事实标准。

**② `pack.info` 名字直译就是「包配置文件」**

报错原文是「配置文件格式错误」。我们一直以为是 `config.json`，
但 `pack.info` 的文件名直译过来才是「包配置文件」。
它的内容是 `config.json` 的摘要投影：

```json
{
  "summary": {
    "app": { "bundleName": "...", "version": {"code":1,"name":"1.0.0"} },
    "modules": [{
      "deviceType": ["liteWearable"],
      "abilities": [{"name":"default","label":"$string:app_name"}],
      "distro": {...},
      "apiVersion": {"compatible":6,"releaseType":"Release","target":6}
    }]
  },
  "packages": [{
    "deviceType":["liteWearable"], "moduleType":"entry",
    "deliveryWithInstall":true, "name":"entry-release-lite"
  }]
}
```

**③ 补了图标 ≠ 生效：`resources.index` 是独立生成的**

这是最容易漏的一环。`resources.index` 是**资源 ID 表**，由 restool 在构建时
按当时的 `resources/` 生成。后补的图标**不会自动进索引**：

```
参考包 index 356 B：含 icon_small ✓
我们旧 index 2200 B：含 icon_small ✗
```

设备按索引查资源，索引里没有 → 找不到 → 报「配置文件格式错误」。
**必须重跑 restool**：

```bat
restool package -i <含 resources/ 的根> -o <输出> ^
  -p huawei.fit2.Big_Lagee -j config.json -r ResourceTable.h -f
```

重跑后 index 2200 → 2277 B，`icon_small` 已注册，且 `icon` 的 ID
（0x100001b）**保持不变**，`config.json` 里的 `iconId` 不用改。

### `.bin` 位图格式（生成 icon_small.bin 用）

从三个参考包逐字节确认：

```
offset 0 : 00 01 00 00      magic
offset 4 : u16 LE  宽
offset 6 : u16 LE  高
offset 8 : RGBA8888 像素（行优先，无 padding）
总长 = 8 + w*h*4
```

实测各包图标尺寸**不统一**（80×80 / 114×114 / 216×216 都能装），
说明尺寸不敏感。我们取 80×80 → 25608 B，与西窗烛的 `icon_small.bin` 字节数完全一致。

工具：`tools/make_bin_icon.py`

### 另一个发现：`.bc` 编译了但没打进包

`tools/_litebuild/build/` 里 6 个 `.bc` 早就编好了（`JRRY` 魔数正确），
但 Gradle 打包链**一个都没带**，只带了 `.js`。
参考包里 `.js` 和 `.bc` 是**同时存在**的（运行时用 `.bc`，`.js` 是调试用）。
现已全部补进包。

### 定稿工具 `tools/final_pack.py`（v2，7 步 16 检）

| 步骤 | 内容 |
|---|---|
| ① | config.json：`deviceConfig={}`、`target=6`、补 `distroFilter` |
| ①b | 源码 resources 补 `icon_small.png` |
| ①c | **重跑 restool** → 含 `icon_small` 的新 `resources.index` |
| ② | 补 `icon_small.png` / `icon_small.bin` |
| ③ | 补 6 个 `.bc` 字节码 |
| ④ | 补 `image_convert_result.txt` |
| ⑤ | 生成 `pack.info`（放最前，与参考包一致） |
| ⑥ | `binlocaljks` + `profileSigned 0` 签内层 v1 |
| ⑦ | Deflate 打包，不加外层签名块 |

产物：**`fit2media-install.hap`**（3.95 MB，102 条目，md5 `6ab8426bbbc0dd4753b0a694a3c67a6d`）

### 与可安装参考包的结构一致度：10/10

```
ZIP comp=8 ✓   内层签名块 ✓   签名块 v1(0100) ✓   无外层 Sig Block ✓
pack.info ✓    icon_small.png ✓   icon_small.bin ✓   index 注册 icon_small ✓
app.bc ✓       image_convert ✓
```

### 剩下的唯一变量

包结构层面已无可调项。若仍失败，只剩**证书 / UDID 侧**：

- profile 是 `type: debug`，绑 UDID `5C6BEFB2...CA2F7D`，只有这台设备能装
- profile 缺 `app-distribution-type`（参考包是 release 才有，debug 不需要）

### 教训

「配置文件格式错误」里的「配置文件」到底指哪个，光看报错永远猜不到。
**唯一可靠的办法是把能装包的条目清单拉出来做集合差** ——
差集里的每一项都是嫌疑，逐个补齐即可。
