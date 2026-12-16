/**
 * 帧序列清单 —— 由 tools/video2frames.py 自动生成，也可手写。
 *
 * 用法：
 *   1) 把帧图放进 entry/src/main/resources/base/media/，命名 frame_000.jpg ...
 *   2) 下面 FRAMES 数组按顺序列出，用**路径字符串**引用（见下方 ★）
 *   3) CLIP 里写标题与帧率
 *
 * ★★★ 为什么用路径字符串而不是资源宏（2026-12-15 黑屏根因）★★★
 *   本项目用的 ace-loader 缺 lib/resource-reference-script.js 这个 loader，
 *   导致资源宏 **不会被编译期展开**，原样留在 .bc 里。运行时它是未定义
 *   标识符 → 模块顶层执行到这一行就抛异常 → 整个 pages/index/index 模块
 *   加载失败 → 入口页从未渲染 → **黑屏**（图标也因此退回占位色）。
 *   逐包实测对照（整包内字面量出现次数）：
 *       我们(v4)   资源宏 × 50   资源名 × 100    ← 未展开，错的
 *       敲木鱼     资源宏 × 0    资源名 × 0      ← 已展开/用路径
 *       腕上阅读器 资源宏 × 0    资源名 × 0
 *   参考包的写法（bc 里原样可见）：
 *       _c("image",{attrs:{src:"/common/images/icon_set.jpg"}, ...})
 *   即**相对工程根的路径字符串**，不经过资源宏。本文件照此改写。
 *   路径前缀 /common/frames/ 对应 tools/build_lite.py 把 media/ 摊平到
 *   工程根后的位置；帧图在编译产物里位于 build/media/frame_NNN.jpg。
 *
 * 资源预算（FIT 2 实测建议）：
 *   单帧 168x240 ~ 336x480，PNG/JPG，单帧 <= 30KB
 *   帧数 <= 150，HAP 总体积 <= 3MB
 *   超过这个量，安装会慢、播放会卡。
 */

export const CLIP = {
  title: '呼吸演示',
  fps: 4,          // 默认播放帧率
  loop: true       // 是否循环
};

// 由 tools/video2frames.py 生成时会自动替换这一段。
// 手写时按 /common/frames/frame_NNN.jpg 路径逐个列出，写法见下方。
export const FRAMES = [
  '/common/frames/frame_000.jpg',
  '/common/frames/frame_001.jpg',
  '/common/frames/frame_002.jpg',
  '/common/frames/frame_003.jpg',
  '/common/frames/frame_004.jpg',
  '/common/frames/frame_005.jpg',
  '/common/frames/frame_006.jpg',
  '/common/frames/frame_007.jpg',
  '/common/frames/frame_008.jpg',
  '/common/frames/frame_009.jpg',
  '/common/frames/frame_010.jpg',
  '/common/frames/frame_011.jpg',
  '/common/frames/frame_012.jpg',
  '/common/frames/frame_013.jpg',
  '/common/frames/frame_014.jpg',
  '/common/frames/frame_015.jpg',
  '/common/frames/frame_016.jpg',
  '/common/frames/frame_017.jpg',
  '/common/frames/frame_018.jpg',
  '/common/frames/frame_019.jpg',
  '/common/frames/frame_020.jpg',
  '/common/frames/frame_021.jpg',
  '/common/frames/frame_022.jpg',
  '/common/frames/frame_023.jpg'
];

/** 无素材时的兜底提示 */
export const EMPTY_HINT = '还没有帧素材。请把图片放到 resources/base/media/ 目录，然后在 common/frames/manifest.js 里登记，或用 tools/video2frames.py 从视频批量生成。';
