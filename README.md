# FIT 2 腕上媒体（Lite Wearable JS 工程）

> 仓库：`icecity0079/Big-Lagee-HWFit2-tools`
> 目标设备：**HUAWEI WATCH FIT 2 Lite**（Lite Wearable，336×480）
> 当前版本：**v42**（`fit2media-install-v42.hap`，可真机安装运行）
> bundleName：`huawei.fit2.Big_Lagee`

在手表上实现三件事：**文本阅读 + 帧序列播放 + 手机传文**。

---

## 1. 一句话理解这个工程

Fit 2 属于轻量级智能穿戴（Lite Wearable），**没有视频解码器、没有网络栈、沙箱不可写**。
所以：

- “播放视频” = 离线把视频拆成 JPG 帧 → 打进 HAP → 运行时定时器逐帧切 `<image>`。无声、低帧率、短时长。
- “传文本进手表” = 两条路：①编译进 HAP（改文需重打包）；②手机经 `FeatureAbility` 点对点通道分片传入（见 §7）。
- 文本不走 `@system.file` 读文件——Fit 系列上极不稳定（`internal://app/` 常返回 301）。

真正的工作量和经验，集中在 **Lite HML 渲染的隐性规则** 和 **可安装 HAP 的打包形态** 这两件事上（§5、§6）。

---

## 2. 当前状态

| 环节 | 状态 |
|---|---|
| 源码（HML/CSS/JS/JSON） | ✅ 全量校验通过，五页 lint log=0（含诊断页） |
| 字节码 `.bc` | ✅ 用开源 `ace-loader` 真编，5 个页面全齐 |
| 可安装 HAP | ✅ `tools/final_pack.py` 产出，结构与可安装参考包一致度 10/10 |
| 真机安装 | ✅ 走通（配合 AGC debug profile + 应用调测助手，绑定设备 UDID） |
| 首页 / 书单 | ✅ 真机显示与点击正常（v33 / v34 起） |
| 阅读正文 | 🔧 v42 正文改为「8 个独立变量 + text-align:left + 去空格」，真机复验中（详见 §5 v42） |
| 序列播放 | ✅ v41 起动画 + 按钮文字真机均正常（PNG+.bin 帧 + value 字间空格） |
| 接收文本 | 🔧 v36 压缩为 5 个平铺按钮，待真机复验 |
| 手机传文真实收发 | ⏳ 协议两端自检通过；真机需 Wear Engine 侧配合 |

> 版本沿革中多页反复出现“按钮有框无字 / 文字截断 / 安装卡住”，根因均已定位并写入 §5、§6。
> 完整踩坑流水见仓库内 `README-FULL.md`（145 KB，3448 行）。

---

## 3. 目录结构

```
fit2-lite-media/
├── entry/src/main/
│   ├── config.json                  # API 6，deviceType = liteWearable，五个页面
│   ├── js/default/
│   │   ├── app.js
│   │   ├── common/
│   │   │   ├── books/books.js       # 内置文本
│   │   │   ├── frames/manifest.js   # 帧清单（自动生成）
│   │   │   ├── paginator.js         # 分页
│   │   │   ├── packer.js            # 文本 → 协议消息流（JS 侧）
│   │   │   └── importer.js          # 分片 → 落盘 → 索引 → 回读
│   │   └── pages/
│   │       ├── index/               # 首页：四个入口按钮（含 D诊断页）
│   │       ├── reader/              # 书单 + 分页阅读（96 单字 flex 平铺）
│   │       ├── player/              # 帧序列播放器
│   │       ├── import/              # 本机自检 / 手机传文接收
│   │       └── diag/                # 渲染能力诊断页（v39 引入）
│   └── resources/base/
│       ├── element/string.json
│       └── media/                   # icon.png / icon_small.png + frame_NNN.png/.bin
├── tools/
│   ├── build_lite.py                # 开源 ace-loader 编译 JS → .bc
│   ├── final_pack.py                # ★ 定稿打包：补资源/签名/生成 pack.info → HAP
│   ├── pack_hap.py / rebuild_bin.py # ZIP/签名块底层操作
│   ├── video2frames.py              # 视频/图片 → 帧序列 + 写清单
│   ├── protocol.py / mock_sender.py # 协议（Python 侧）/ 模拟手机发送
│   ├── crosscheck.py                # JS ↔ Python 消息流一致性校验
│   ├── preview.py                   # 静态检查 + 生成浏览器预览页
│   ├── allcheck.bat                 # 一键跑完自检
│   └── _*.py / _*.js / _*.mjs       # 各阶段的诊断与探针脚本
├── report/
│   ├── AI-Passport玩法全景与Fit2可行性.md
│   ├── 腕上阅读器-收费与传输机制分析.md
│   └── 玩法分类全量清单.csv
└── fit2media-install-v40.hap        # 当前可安装产物（本仓库不含，见说明）
```

> 说明：`signing/` 下的 `.p12/.jks/.pem` 证书私钥、构建产物 `build/`、大体积 `.bin`/`.hap`
> 按安全与体积考虑**未入库**，需本地自备或从 AGC 重新申请。

---

## 4. 四个页面

**首页 `pages/index`** — 单层 `div.container` + 三个平铺 `<input type=button>`，带 `background-color`，尺寸用 `fp`：
`A文本阅读` / `B接收文本` / `C序列播放`。顶部绿条作版本锚点（确认新包装上）。

**阅读 `pages/reader`**
- 书单：`list-item` 带背景 + 单层 `<text>`（v34 起真机正常）。
- 正文：8 行 `div.rowline`（`flex-direction:row`），每行 12 个 `<text class="t">{{chars[i]}}</text>`，共 **96 槽位**，`.t{width:8%}` flex 均分；不足补 `""`。**零 for 循环、零 left 定位**。

**播放 `pages/player`** — 平铺按钮 + `<image class="frame">`，动态 `src="{{curSrc}}"` + setInterval 逐帧切换。帧资源为 **PNG + 同名 `.bin` 成对**（8B 头 + BGRA 像素，128×128）。

**接收 `pages/import`** — 5 个平铺按钮，合并状态/标题/消息/动作/书单字段，避免纵向溢出。

---

## 5. Lite Wearable 渲染踩坑（核心经验）

这些是反复装表才验证出来的规则，`COMPILE RESULT:SUCCESS` **不代表页面能渲染**：

1. **任一 HML 模板 log → 整页变 `return {}` → 空白页**。语法检查过不算数，要过 `tools/_hml_lint.js`（用真实 ace-loader parser 查四页 log=0）。
2. **`<text>` 必须写文本内容**：`<text>{{x}}</text>` ✅；`<text value="{{x}}"/>` 或自闭合写法 ❌（触发 log，整页空白）。
3. **按钮要带 `background-color`**，否则渲染成灰色圆点/无字。尺寸用 `fp`，避免 `px`/纯数字。
4. **布局宁浅勿深**：单层 container + 平铺 input 最稳；多层嵌套 + 大 padding 会把元素挤出屏幕（“完全看不到文字”就是总高超屏）。
5. **JerryScript profile 不支持字面量正则**：出现一次会让整页 `.bc` 静默缺失，日志只有 `Failed to convert ...`。必须用 `build_lite.py` 真编才能发现。
6. **正文用 flex 平铺，别用 left 定位**：参考包 `readzh.js` 的 `t1~t12{left:0..330}` 在 90% 宽容器上会把第 11、12 个字推出边界裁掉。v39 诊断包实测 F4（flex 平铺）12 字全齐、P6/P7（left 定位）行尾缺字。这是「每行后几个字丢失」的真根因。
7. **image 资源必须 PNG + `.bin` 成对**：参考包每张被 src 引用的 png 都配同名 `.bin`（8B 头 + 逐像素 BGRA），Lite 设备实际读 `.bin`。只有 `.jpg`/只有 `.png` 都会「静态与动态 src 都无图像」。动态 src 本身可用，绑定不是病根。
8. **资源体积**：HAP ≤3 MB。288×288 的 24 个 `.bin` 共 7.59MB 会卡安装；缩到 128×128 后共 1.50MB，叠加 PNG 0.41MB，内层 2.33MB 可正常安装。

9. **正文「间隔丢字」= text-align:center + 数组下标绑定 + 空格挤占**（v42 定案）：这是与第 6 条（行尾裁字）不同的另一种丢字。
   - 唯一真机全齐的样本是诊断页 **L3**：一个 `<text>` 放整行 12 字、`text-align:left`、`padding-left:8`、`font-size:26fp`、绑定**简单变量** `{{tLine}}`。
   - v41 正文看似同配方，但用了 `text-align:center` + 数组下标 `{{lines[n]}}`，且正文文本含半角空格（如“屏幕只有 1.74 英寸”）——真机即「间隔丢字」。
   - 参考包 `readzh.js` 的 `loadTxt()` 专门**折叠空格**（空格不占槽位），侧面印证空格在 Lite 上会挤占字宽、把后面的字顶出容器。
   - **v42 修复**：正文改 8 个独立变量 `{{l0}}`…`{{l7}}`（照抄 L3 的简单变量绑定）+ `text-align:left`/`padding-left:8` + JS 侧 `row.split(' ').join('')` 去空格 + 移除透明 mask 热区 stack（减少布局干扰）。
   - ★ 结论：Lite 上「一行多字」要用**简单变量 + left 对齐 + 去空格**，不要用数组下标 + center + 带空格。

---

## 6. 打包与签名（从 `.bc` 到可安装 HAP）

定稿命令：

```bash
python -X utf8 tools/final_pack.py
```

该脚本一条命令完成：剥裸 bin → 重建 `config.json` → 抽 profile → 补 `icon_small.png/.bin` → 补 `.bc` → 补 `image_convert_result.txt` → 生成 `pack.info` → `binlocaljks` + `profileSigned 0` 签内层 v1 → Deflate 打包（无外层签名块）。

**四个决定性细节**（缺一就报 `40.配置文件格式错误` 或 `10.内部错误`）：

- 内层签名块必须是 **v1**（`magic==0100`、`jsonOff==16`），工具默认给的 v2 装不上；
- `icon_small.png` + `icon_small.bin` 是隐藏必填项，且必须在 `resources.index` 里注册（补图后要**重跑 restool**）；
- `pack.info` 要放包内最前（“配置文件格式错误”里的“配置文件”指的就是它，不是 `config.json`）；
- `config.json` 的 `target` 必须等于设备 API（6），`deviceConfig={}`。

另有硬拦截：`final_pack.py` 会比对源码与 `.bc` 的 mtime，源码更新但没重编会直接报错——防止“覆盖安装后没变化”（实为拷贝了旧 `.bc`）。

装表：HAP 推到手机 `/sdcard/haps/` → 应用调测助手安装。debug profile 绑 UDID，仅授权设备安装。

---

## 7. 手机传文协议（`pages/import`）

Fit 2 上可用的原语不是 `@system.wearengine`（那是全智能穿戴的 SDK），而是全局对象 `FeatureAbility` 的四个方法：`detect` / `subscribeMsg` / `sendMsg` / `unsubscribeMsg`。单条消息上限 **4096 字节**，长文本必须分片。

协议要点：`SEQ` 分片序号 + `dyn_index` 动态索引（应对跨目录长文本，如 132000 字 / 100 片）。JS 侧 `packer.js` 与 Python 侧 `protocol.py` 对等实现，由 `crosscheck.py` 逐条比对；`_selftest.mjs` / `mock_sender.py --selftest` 做两端独立自检（含 emoji 代理对不被切断）。

---

## 8. 工具脚本速查

```bash
tools\allcheck.bat                    # 一键六项自检
python tools/build_lite.py            # 源码 → .bc（首次自动下载 ace-loader）
python tools/final_pack.py            # 打包成可安装 HAP
python tools/video2frames.py <素材> -o entry/src/main/resources/base/media --title "标题"
python tools/preview.py               # 生成可交互的浏览器预览页 preview.html
```

`report/腕上阅读器-收费与传输机制分析.md`：逆向参考包，结论是它**没有做收费功能**，“收费后传文件”是把两件独立的事误看成一件——其显示方案（96 单字槽位）是本工程正文实现的蓝本。
`report/AI-Passport玩法全景与Fit2可行性.md`：2795 个社区玩法按 23 类判定 Fit 2 可行性，瓶颈在 Lite Wearable 只开放 16 个 SysCap（音频/蓝牙/网络全关）。

---

## 9. 已知边界

- `@system.storage` 持久化、`onBackPress` 拦截、`text` 行高、`setInterval` 精度需在真机逐一确认。
- 序列播放的动画仍待真机复验：v40 已具备可显示的成对帧资源，动态 src 逐帧切换是否有效需装表确认。
- debug profile 绑定设备 UDID，换设备需重新申请匹配 profile。

> 完整历史、每条错误号的定位过程、签名 CSR/P12 的生成细节、Gradle 链踩坑，见 `README-FULL.md`。
