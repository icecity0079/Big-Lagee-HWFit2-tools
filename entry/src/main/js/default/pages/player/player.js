import router from '@system.router';
import { CLIP, FRAMES, EMPTY_HINT } from '../../common/frames/manifest.js';

const SPEEDS = [4, 8, 12, 16, 24];
const BAR_W = 312;   // 进度条可绘制宽度

export default {
  data: {
    hasFrames: false,
    frameCount: 0,
    clipTitle: '',
    curSrc: '',
    frameIdx: 0,
    fps: 8,
    playing: false,
    progressW: 0,
    emptyHint: EMPTY_HINT,
    playLabel: '播 放',         // ★ 预置字符串，避免模板里用三元（Lite 对三元 value 支持不稳）
    statusText: '0/0 · 0fps'   // ★ 合并帧数与帧率到一个字段，减少纵向元素数
  },

  // 非响应式变量
  _timer: null,
  _frames: [],
  _loop: true,

  onInit() {
    this._frames = FRAMES;
    this._loop = (CLIP.loop !== false);
    this.frameCount = FRAMES.length;
    this.hasFrames = FRAMES.length > 0;
    this.clipTitle = CLIP.title;
    this.fps = CLIP.fps || 8;

    if (this.hasFrames) {
      this.frameIdx = 0;
      this.curSrc = FRAMES[0];
      this.updateProgress();
      this.start();
    }
  },

  onShow() {
    if (this.hasFrames && !this.playing) this.start();
  },

  onHide() {
    this.stop();
  },

  onDestroy() {
    this.stop();
  },

  // ---------------- 定时器驱动 ----------------
  start() {
    this.stop();
    this.playing = true;
    this.playLabel = '暂 停';
    const self = this;
    const interval = Math.max(40, Math.round(1000 / this.fps));
    this._timer = setInterval(function () {
      self.advance();
    }, interval);
  },

  stop() {
    if (this._timer !== null) {
      clearInterval(this._timer);
      this._timer = null;
    }
    this.playing = false;
    this.playLabel = '播 放';
  },

  advance() {
    let next = this.frameIdx + 1;
    if (next >= this.frameCount) {
      if (this._loop) {
        next = 0;
      } else {
        this.stop();
        return;
      }
    }
    this.frameIdx = next;
    this.curSrc = this._frames[next];
    this.updateProgress();
  },

  updateProgress() {
    // 状态文字统一在这里更新：帧号、总帧数、帧率合成一个字段，
    // 避免模板里用多个插值/三元（Lite 对复杂 value 绑定支持不稳）。
    this.statusText = (this.frameIdx + 1) + '/' + this.frameCount + ' · ' + this.fps + 'fps';
    if (this.frameCount <= 1) {
      this.progressW = BAR_W;
      return;
    }
    this.progressW = Math.round(BAR_W * this.frameIdx / (this.frameCount - 1));
  },

  // ---------------- 交互 ----------------
  togglePlay() {
    if (this.playing) {
      this.stop();
    } else {
      this.start();
    }
  },

  restart() {
    this.stop();
    this.frameIdx = 0;
    this.curSrc = this._frames[0];
    this.updateProgress();
    this.start();
  },

  goHome() {
    router.replace({ uri: 'pages/index/index' });
  },

  speedToggle() {
    let i = SPEEDS.indexOf(this.fps);
    i = (i + 1) % SPEEDS.length;
    this.fps = SPEEDS[i];
    this.updateProgress();   // 同步刷新 statusText
    if (this.playing) {
      this.start();   // 用新间隔重启
    }
  },

  onBackPress() {
    this.stop();
    return false;   // 交回系统，正常退出
  }
}
