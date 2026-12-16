import router from '@system.router';

/**
 * 诊断页：一次性定位 Lite 穿戴的真实渲染能力。
 * 每个测试项都用编号前缀，用户只需回报"哪些编号显示正常"。
 *
 * 分组（page 字段切换，避免一屏塞不下）：
 *   1 = 文字：静态/动态/单行整段 vs 单字拆分
 *   2 = 单字定位：flex 平铺 vs left 绝对定位（测行尾丢字）
 *   3 = 图片：静态 PNG / 静态 JPG / 动态 src
 */
export default {
  data: {
    grp: 1,
    // 分组1：文字
    tStatic: 'S1静态字',          // 静态 data（模板里也测纯字面量）
    tDyn: 'D2动态字',             // 动态绑定
    tLine: '一二三四五六七八九十一二',  // 一个 text 放整行 12 字
    // 12 个单字（flex 平铺，不用 left）
    c: ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '甲', '乙'],
    // 分组2：单字 left 定位（12 个，复刻参考包 t1~t12）
    c2: ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '甲', '乙'],
    // 分组3：图片（只用确定在包内的帧路径）
    imgStatic: '/common/frames/frame_000.png',
    imgDyn: '/common/frames/frame_000.png'
  },

  g1() { this.grp = 1; },
  g2() { this.grp = 2; },
  g3() { this.grp = 3; },

  goHome() { router.replace({ uri: 'pages/index/index' }); }
}
