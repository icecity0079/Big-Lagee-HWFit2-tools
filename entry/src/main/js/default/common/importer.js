/**
 * importer.js —— 接收手机端分片文本并落盘
 *
 * 设计要点：
 *   1. 本模块【不 import 任何平台 API】，file / storage 全部由外部注入。
 *      这样同一份代码既能跑在手表上（注入 @system.file / @system.storage），
 *      也能跑在 Node 里（注入假实现）做协议验证。
 *   2. 注入的 dep 必须与 HarmonyOS 原生 API 【同名同参】，
 *      即 file.mkdir({uri, recursive, success, fail}) 这种选项对象式，
 *      不做二次包装 —— 少一层适配就少一处对不上的风险。
 *   3. 协议与《腕上阅读器》兼容（首字符指令），但状态机做了简化，
 *      去掉了原作者那套 breath 心跳计数（改用页面侧看门狗）。
 *   4. 落盘结构与原版一致：
 *        internal://app/n{id}{check}/{高位5位}/{低位2位}.txt
 *      storage 里记：
 *        dyn_index  = [{d:目录名, t:书名, n:段数}]   书库索引（见下方说明）
 *        {dir}      = 书名
 *        {dir}end   = 已接收段数
 *
 * 为什么需要 dyn_index：
 *   Lite Wearable 的 @system.storage 只有 get/set/delete/clear，
 *   【没有列出所有 key 的接口】，@system.file 虽有 list 但拿不到书名。
 *   所以必须自己维护一份索引，否则阅读器根本无法发现导入的书。
 *
 * 协议（手机 → 手表）：
 *   '='                        开始一次传输
 *   '^' id(6) seg(7) check(7) title   分片头，声明下一片落在哪
 *   '%' + 正文                  正文分片（追加到缓冲）
 *   '&'                        提交：mkdir + writeText
 *   '*'                        全部结束
 *
 * 手表 → 手机：
 *   '=' 已就绪    '&' 本片已落盘    '!' 全部完成
 */

export const APP_DIR = 'internal://app/';
export const CHUNK_CHARS = 800;      // 单条消息正文上限（保守，P2P 单消息 4096 字节）
export const SEG_PER_DIR = 100;      // 每个高位子目录放 100 片

/* ---------- 小工具 ---------- */

function pad(n, w) {
  let s = String(n);
  while (s.length < w) s = '0' + s;
  return s;
}

/** 第 seg 段（1 起）落在哪个文件 */
export function segPath(dir, seg) {
  const high = Math.floor((seg - 1) / SEG_PER_DIR);
  const low = (seg - 1) % SEG_PER_DIR;
  return APP_DIR + dir + '/' + pad(high, 5) + '/' + pad(low, 2) + '.txt';
}

/** 第 seg 段的目录（用于 mkdir） */
export function segDir(dir, seg) {
  const high = Math.floor((seg - 1) / SEG_PER_DIR);
  return APP_DIR + dir + '/' + pad(high, 5);
}

/** 由 id / check 拼出书名目录：n + 6 位 id + 7 位 check */
export function makeDirName(id, check) {
  return 'n' + id + check;
}

/**
 * 计算 7 位校验串。手机端与手表端用同一算法，
 * 用途只是给目录名加后缀区分同名书，不做安全校验。
 */
export function makeCheck(textLen, segCount) {
  let v = (textLen * 31 + segCount * 17) % 10000000;
  if (v < 0) v = -v;
  return pad(v, 7);
}

/* ---------- 动态书库索引 ---------- */

export const INDEX_KEY = 'dyn_index';

function parseIndex(raw) {
  let arr = [];
  if (raw) {
    try {
      arr = JSON.parse(raw);
    } catch (e) {
      arr = [];
    }
  }
  if (!arr || typeof arr.length !== 'number') arr = [];
  return arr;
}

/** 写入 / 更新一本书的索引项（按目录名去重） */
export function upsertIndex(storage, dir, title, segCount) {
  storage.get({
    key: INDEX_KEY,
    success: function (raw) {
      const arr = parseIndex(raw);
      let hit = false;
      for (let i = 0; i < arr.length; i++) {
        if (arr[i] && arr[i].d === dir) {
          arr[i].t = title;
          arr[i].n = segCount;
          hit = true;
          break;
        }
      }
      if (!hit) arr.push({ d: dir, t: title, n: segCount });
      storage.set({ key: INDEX_KEY, value: JSON.stringify(arr) });
    },
    fail: function () {
      storage.set({
        key: INDEX_KEY,
        value: JSON.stringify([{ d: dir, t: title, n: segCount }])
      });
    }
  });
}

/** 从索引里移除一本书（阅读器删除用） */
export function removeFromIndex(storage, dir) {
  storage.get({
    key: INDEX_KEY,
    success: function (raw) {
      const arr = parseIndex(raw);
      const out = [];
      for (let i = 0; i < arr.length; i++) {
        if (arr[i] && arr[i].d !== dir) out.push(arr[i]);
      }
      storage.set({ key: INDEX_KEY, value: JSON.stringify(out) });
    }
  });
}

/** 读出全部动态书，cb([{id,title,segCount}]) */
export function listDynamic(storage, cb) {
  storage.get({
    key: INDEX_KEY,
    success: function (raw) {
      const arr = parseIndex(raw);
      const out = [];
      for (let i = 0; i < arr.length; i++) {
        const it = arr[i];
        if (it && it.d && it.t) {
          out.push({
            id: it.d,
            title: it.t,
            segCount: parseInt(it.n, 10) || 0
          });
        }
      }
      cb(out);
    },
    fail: function () {
      cb([]);
    }
  });
}

/* ---------- 接收器 ---------- */

/**
 * @param {Object} deps
 * @param {Object} deps.file      @system.file 本体（或同签名假实现）
 * @param {Object} deps.storage   @system.storage 本体（或同签名假实现）
 * @param {Function} deps.respond (text) => void，把回执发回手机
 * @param {Function} deps.onState (state) 状态变化回调，给 UI 用
 * @param {Function} [deps.onTick] 每收到一条消息调用一次，供页面喂看门狗
 */
export function createImporter(deps) {
  const file = deps.file;
  const storage = deps.storage;
  const respond = deps.respond || function () {};
  const onState = deps.onState || function () {};
  const onTick = deps.onTick || function () {};

  const st = {
    phase: 'idle',     // idle | receiving | done | error
    dir: '',
    title: '',
    seg: 0,
    buf: '',
    gotSeg: 0,
    chars: 0,
    msg: ''
  };

  function emit(patch) {
    if (patch) {
      for (const k in patch) {
        if (Object.prototype.hasOwnProperty.call(patch, k)) st[k] = patch[k];
      }
    }
    onState(st);
  }

  /** '=' 开始 */
  function onStart() {
    st.dir = '';
    st.title = '';
    st.seg = 0;
    st.buf = '';
    st.gotSeg = 0;
    st.chars = 0;
    emit({ phase: 'receiving', msg: '已就绪，等待数据' });
    respond('=');
  }

  /** '^' 分片头 */
  function onHeader(msg) {
    const id = msg.slice(1, 7);
    const seg = parseInt(msg.slice(7, 14), 10);
    const check = msg.slice(14, 21);
    let title = msg.slice(21);

    if (!id || !check || isNaN(seg) || seg < 1) {
      emit({ phase: 'error', msg: '分片头格式错误' });
      return;
    }
    if (title === '0' || title === '') title = '未命名';

    const dir = makeDirName(id, check);
    if (dir !== st.dir) {
      st.dir = dir;
      st.gotSeg = 0;
      emit({ title: title });
      // 先记书名，让阅读器即使传一半也能看到这本书（完成时才进索引）
      storage.set({ key: dir, value: title });
    }
    st.seg = seg;
    st.title = title;
    st.buf = '';
    emit({ msg: title + ' 第 ' + seg + ' 段' });
  }

  /** '%' 正文分片 */
  function onChunk(msg) {
    st.buf = st.buf + msg.slice(1);
    st.chars = st.chars + (msg.length - 1);
    emit({});
  }

  /** '&' 提交落盘 */
  function onCommit() {
    if (!st.dir || !st.seg) {
      emit({ phase: 'error', msg: '未收到分片头' });
      return;
    }
    const path = segPath(st.dir, st.seg);
    const dirUri = segDir(st.dir, st.seg);
    const text = st.buf;
    const seg = st.seg;
    const self = st;

    file.mkdir({
      uri: dirUri,
      recursive: true,
      success: function () {
        file.writeText({
          uri: path,
          text: text,
          success: function () {
            self.buf = '';
            self.gotSeg = seg;
            storage.set({ key: self.dir + 'end', value: String(seg) });
            emit({ msg: '已写入第 ' + seg + ' 段' });
            respond('&');
          },
          fail: function () {
            emit({ phase: 'error', msg: '第 ' + seg + ' 段写入失败' });
          }
        });
      },
      fail: function () {
        emit({ phase: 'error', msg: '创建目录失败' });
      }
    });
  }

  /** '*' 结束 */
  function onFinish() {
    const dir = st.dir;
    const title = st.title;
    const n = st.gotSeg;
    emit({ phase: 'done', msg: '传输完成，共 ' + n + ' 段 / ' + st.chars + ' 字' });
    respond('!');
    // 收完才写索引：中途断掉的书不进书库，避免读到半本书
    if (dir && n > 0) {
      upsertIndex(storage, dir, title, n);
      storage.set({ key: dir + 'end', value: String(n) });
    }
  }

  /** 主入口：吃一条消息 */
  function handle(msg) {
    if (!msg || typeof msg !== 'string') return;
    onTick();
    const head = msg.charAt(0);
    switch (head) {
      case '=': onStart(); break;
      case '^': onHeader(msg); break;
      case '%': onChunk(msg); break;
      case '&': onCommit(); break;
      case '*': onFinish(); break;
      default:
        emit({ msg: '未知指令 ' + head });
    }
  }

  return {
    handle: handle,
    state: function () { return st; },
    reset: function () {
      st.buf = '';
      st.seg = 0;
      emit({ phase: 'idle', msg: '' });
    }
  };
}

/* ---------- 读取器（阅读器侧复用） ---------- */

/**
 * 依次读出 dir 下的所有段，拼成整篇文本。
 * 逐段读而不是一次读完：Fit 2 内存小，132000 字一次性读会爆。
 * @param {Object} file   @system.file
 * @param {String} dir    目录名
 * @param {Number} segCount 段数
 * @param {Function} cb    (text)
 * @param {Function} [fail] (segIndex) 某段读失败
 */
export function readSegments(file, dir, segCount, cb, fail) {
  const parts = [];
  let i = 1;

  function next() {
    if (i > segCount) {
      cb(parts.join(''));
      return;
    }
    const seg = i;
    file.readText({
      uri: segPath(dir, seg),
      success: function (data) {
        parts.push(data || '');
        i += 1;
        next();
      },
      fail: function () {
        if (fail) fail(seg);
      }
    });
  }
  next();
}
