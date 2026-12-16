import router from '@system.router';
import file from '@system.file';
import storage from '@system.storage';
import { createImporter, listDynamic, INDEX_KEY } from '../../common/importer.js';
import { pack } from '../../common/packer.js';

/* ---------------------------------------------------------------------------
 * 关于 P2P 通道的现实约束（2026-12 核实）
 *
 * 手表上唯一的点对点原语是全局对象 FeatureAbility（不是 @system.wearengine，
 * 那是全智能穿戴的 SDK）。但要用它，前提是：
 *   1. 手机侧有配套 App，且在 config.json 的 supportLists 里登记包名+证书指纹
 *   2. 该项目在华为 AGC 上申请到「点对点消息/文件传输」权限（个人开发者
 *      仅开放设备基础信息+消息通知，P2P 需单独申请，约 1~2 周）
 *
 * 在没有权限的阶段，本页的主线是【本机自检】：
 * 用 packer 造一段文本 → 喂给 importer 的同一套解析/落盘/索引逻辑，
 * 验证除「真实通道」之外的全部环节。等权限下来，把 demoTransfer()
 * 换成真实的 FeatureAbility 收发即可，其余代码一行不用改。
 * ------------------------------------------------------------------------- */

const PEER = 'huawei.fit2.Big_Lagee.phone';   // 手机 App 包名（需 AGC 配套）
const WATCHDOG_MS = 8000;

/** Lite 不支持 max-lines / text-overflow，超长文本会顶出容器，只能在 JS 里截 */
function clip(s, n) {
  const t = String(s == null ? '' : s);
  return t.length > n ? t.slice(0, n - 1) + '…' : t;
}

export default {
  data: {
    phase: 'idle',           // idle | receiving | done | error
    phaseText: '待自检',
    phaseIcon: '✓',
    peerText: '无通道',
    title: '—',
    seg: 0,
    chars: 0,
    pct: 0,
    msg: '点「开始自检」验证读写链路',
    peerOk: false,
    bookCount: 0,
    actionLabel: '自检',       // ★ 预置字符串，避免模板三元
    statusLine: '待自检 · 0段 · 0字',  // ★ 合并字段，减少纵向元素
    bookLine: '书库 0 本'               // ★ 合并字段，点击进书库
  },

  // 非响应式
  _imp: null,
  _timer: null,
  _declSeg: 0,
  _subscribed: false,

  onInit() {
    this.initImporter();
    this.refreshCount();
    this.detectPeer();
  },

  onShow() {
    this.refreshCount();
  },

  onDestroy() {
    this.stopWatchdog();
    this.unsubscribe();
  },

  /* ---------- 接收器 ---------- */

  initImporter() {
    const self = this;
    this._imp = createImporter({
      file: file,
      storage: storage,
      respond: function (t) {
        self.sendBack(t);
      },
      onTick: function () {
        self.feedWatchdog();
      },
      onState: function (s) {
        self.phase = s.phase;
        self.title = clip(s.title || self.title, 14);
        self.seg = s.gotSeg;
        self.chars = s.chars;
        if (s.msg) self.msg = clip(s.msg, 30);
        self.syncPhaseUI();
        self.pct = self.calcPct(s.gotSeg);
        self.refreshLines();
        if (s.phase === 'done') {
          self.stopWatchdog();
          self.refreshCount();
        }
      }
    });
  },

  /** 把 phase 翻成界面用的文案与图标 */
  syncPhaseUI() {
    const p = this.phase;
    if (p === 'waiting') {
      this.phaseText = '等待连接';
      this.phaseIcon = '⋯';
    } else if (p === 'receiving') {
      this.phaseText = '接收中';
      this.phaseIcon = '↓';
    } else if (p === 'done') {
      this.phaseText = '已完成';
      this.phaseIcon = '✓';
    } else if (p === 'error') {
      this.phaseText = '出错了';
      this.phaseIcon = '!';
    } else {
      this.phaseText = '待自检';
      this.phaseIcon = '✓';
    }
    this.refreshLines();
  },

  /**
   * 协议里没有「总片数」字段（沿用原版设计），
   * 所以进度只能估算：首片前 0%，之后按每片 100/预计片数 递增，
   * 收到 '*' 直接给 100%。这里用一个软上限，避免一直停在 0。
   */
  calcPct(gotSeg) {
    if (this.phase === 'done') return 100;
    if (!gotSeg) return 0;
    const guess = this._declSeg || 20;
    const p = Math.round((gotSeg / guess) * 100);
    return p > 95 ? 95 : p;
  },

  /* ---------- P2P（无权限时自动降级） ---------- */

  detectPeer() {
    const self = this;
    if (typeof FeatureAbility === 'undefined' || !FeatureAbility.detect) {
      this.peerOk = false;
      this.peerText = '无通道';
      this.actionLabel = '自检';
      return;
    }
    FeatureAbility.detect({
      bundleName: PEER,
      success: function () {
        self.peerOk = true;
        self.peerText = '已连接';
        self.actionLabel = '接收';
      },
      fail: function () {
        self.peerOk = false;
        self.peerText = '未连接';
        self.actionLabel = '自检';
      }
    });
  },

  subscribe() {
    if (this._subscribed) return;
    const self = this;
    if (typeof FeatureAbility === 'undefined' || !FeatureAbility.subscribeMsg) return;
    FeatureAbility.subscribeMsg({
      success: function (ret) {
        if (ret && ret.message) self._imp.handle(ret.message);
      },
      fail: function () {
        self.phase = 'error';
        self.msg = '订阅通道失败';
        self.syncPhaseUI();
      }
    });
    this._subscribed = true;
  },

  unsubscribe() {
    if (!this._subscribed) return;
    if (typeof FeatureAbility !== 'undefined' && FeatureAbility.unsubscribeMsg) {
      FeatureAbility.unsubscribeMsg();
    }
    this._subscribed = false;
  },

  sendBack(text) {
    if (!this.peerOk) return;
    if (typeof FeatureAbility === 'undefined' || !FeatureAbility.sendMsg) return;
    FeatureAbility.sendMsg({
      deviceId: 'remote',
      bundleName: PEER,
      abilityName: '',
      message: text,
      success: function () {},
      fail: function () {}
    });
  },

  /* ---------- 看门狗 ---------- */

  feedWatchdog() {
    const self = this;
    this.stopWatchdog();
    this._timer = setTimeout(function () {
      if (self.phase === 'receiving' || self.phase === 'waiting') {
        self.phase = 'error';
        self.msg = '超时未收到数据';
        self.syncPhaseUI();
      }
    }, WATCHDOG_MS);
  },

  stopWatchdog() {
    if (this._timer) {
      clearTimeout(this._timer);
      this._timer = null;
    }
  },

  /* ---------- 本机自检 ---------- */

  /**
   * 造一段文本 → packer 打包 → 逐条喂给 importer。
   * 走的是和真机【完全相同】的解析 / 路径拼装 / 分段写入 / 索引维护 / 回读，
   * 唯一不同的是「谁来投递消息」——这里是本机循环，真机是 P2P 通道。
   *
   * 所以它验证得到的结论是：除通道外全部正确。
   */
  selfTest() {
    const demo = this.buildDemo();
    const p = pack('自检样例', demo);
    this._declSeg = p.segCount;
    this.phase = 'receiving';
    this.msg = '本机自检中…';
    this.syncPhaseUI();

    const imp = this._imp;
    for (let i = 0; i < p.messages.length; i++) {
      imp.handle(p.messages[i]);
    }
    this.refreshCount();
  },

  /** 造一段足够长、能跨多片的样例文本 */
  buildDemo() {
    return '自检样例\n\n'
      + ('这段文字由手表本机生成，不经过手机。它走的是与真机完全相同的一条链路：'
         + '打包 → 分片 → 校验 → 落盘 → 写索引 → 回读。\n\n'
         + '如果你能在书库里看到这本书并正常翻页，说明接收端的解析、'
         + '路径拼装、分段写入、索引维护全部正确。\n\n'
         + '剩下的不确定性就只有真实点对点通道本身。\n\n').repeat(3)
      + '第四片开始是用来跨分片边界的填充内容，确保分片数大于 3。';
  },

  /* ---------- 真实接收（需 P2P 权限，权限下来后才可用） ---------- */

  startReceive() {
    if (!this.peerOk) {
      // 无通道时不给死路，直接引导到自检
      this.selfTest();
      return;
    }
    this.phase = 'waiting';
    this.title = '—';
    this.seg = 0;
    this.chars = 0;
    this.pct = 0;
    this.msg = '等待手机发送…';
    this.syncPhaseUI();
    this.subscribe();
    this.feedWatchdog();
    this.sendBack('=');
  },

  /* ---------- 书库 ---------- */

  refreshCount() {
    const self = this;
    listDynamic(storage, function (arr) {
      self.bookCount = arr.length;
      self.bookLine = '书库 ' + arr.length + ' 本';
    });
  },

  /** 把状态/进度/统计合成一个字段，减少 HML 里的插值与纵向元素数 */
  refreshLines() {
    this.statusLine = this.phaseText + ' · ' + this.seg + '段 · ' + this.chars + '字 · ' + this.pct + '%';
  },

  goReader() {
    router.replace({ uri: 'pages/reader/reader' });
  },

  goBack() {
    router.back();
  },

  onBackPress() {
    return false;
  }
}
