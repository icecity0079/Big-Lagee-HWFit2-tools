import router from '@system.router';
import storage from '@system.storage';
import file from '@system.file';
import { BOOKS, getBook } from '../../common/books/books.js';
import { paginate, CHARS_PER_LINE, LINES_PER_PAGE } from '../../common/paginator.js';

import { listDynamic, readSegments } from '../../common/importer.js';

const STORE_LAST_BOOK = 'last_book_id';
const STORE_PREFIX = 'pos_';      // pos_<bookId> = 页码

/** Lite 不支持 max-lines / text-overflow，书单里的长书名只能在 JS 里截断。
 *  18px 字号 + 240px 可用宽 ≈ 13 个汉字，取 12。 */
function clip(s, n) {
  const t = String(s == null ? '' : s);
  return t.length > n ? t.slice(0, n - 1) + '…' : t;
}

/**
 * ★★★ 2026-12-16 第十二轮：正文必须「一个字一个 text」★★★
 *
 * 真机实测：一个 <text> 里放多个中文字会「行内缺字、不连续」——
 * 这是 Lite 穿戴上单节点承载长中文的渲染缺陷，缩短行长也无效。
 *
 * 唯一在本机被真机验证能完整显示长中文正文的样本是参考包
 * 腕上阅读器 readzh.js：101 个 <text>，每个只放一个字符
 *   _c("text",{attrs:{value:function(){return s.txts[0]}}...})  // 单字
 * 本函数照此把每行拆成字符数组，HML 侧嵌套 for，一个字符一个 text。
 * 空位补 ' '，保证槽位高度不塌。
 */
/* ★★★ 2026-12-16 第十二轮：严格照抄参考包 readzh.js 的 loadTxt() ★★★
   参考包把每页文本填进 96 个槽位（8行×12列），每个槽位一个字符，
   不足补空字符串 ""（不是空格！空格在 Lite 上会占位/影响布局）。
   HML 侧静态写死 96 个 text（零 for 循环）+ t1~t12 left 定位。
   这是本机唯一真机验证能完整显示长中文正文的方案。 */
const TEXT_SLOTS = 96;   // 8 行 × 12 列，与参考包一致
const LINE_COLS = 12;    // 每行 12 个字，对应 t1~t12
/**
 * ★ v38：严格按「行 → 列」映射到 96 槽位。
 *   pageText 是 8 行、行间 \n 分隔、每行最多 12 字。
 *   第 r 行的第 c 个字 → chars[r*12 + c]，与 HML 的 96 个静态 text 一一对应。
 *   这样既保留换行边界，也不再出现「144 字塞 96 槽」的丢字。
 */
function toLines(pageText) {
  const rows = String(pageText == null ? '' : pageText).split('\n');
  const out = [];
  for (let r = 0; r < 8; r++) {
    const row = r < rows.length ? rows[r] : '';
    for (let c = 0; c < LINE_COLS; c++) {
      out.push(c < row.length ? row.charAt(c) : '');
    }
  }
  return out;
}

/**
 * ★ v41：每行一个 text 放 12 字（诊断页 L3 真机全齐的配方）。
 *   v40 把每行拆成 12 个 8% 宽单字，8%×336=26.9px 刚好塞 26fp 字，
 *   无余量 → 真机「间隔丢字」。改为每行一个 text 占满 100% 宽，
 *   12 字×26fp=312px < 336px，留 24px 余量，一次渲染整行不丢字。
 *   返回 8 行字符串，空行补 ''。
 */
function toRowStrings(pageText) {
  const rows = String(pageText == null ? '' : pageText).split('\n');
  const out = [];
  for (let r = 0; r < 8; r++) {
    var row = r < rows.length ? rows[r] : '';
    // ★ v42：参考包 loadTxt 对空格折叠(空格不占槽位)。Lite 上 text 里的空格会挤占字宽，
    //   把后面的字顶出容器 → 真机表现为『间隔丢字』。这里统一去掉半角空格。
    row = row.split(' ').join('');
    out.push(row);
  }
  return out;
}

export default {
  data: {
    mode: 'list',
    books: [],
    curText: '',
    chars: ['', '', '', '', '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '', '', '', '', '',
            '', '', '', '', '', '', '', '', '', '', '', '', ''],  // ★ 96 槽位，照抄参考包初始 txts
    lines: ['', '', '', '', '', '', '', ''],  // 兼容保留
    l0: '', l1: '', l2: '', l3: '', l4: '', l5: '', l6: '', l7: '',  // ★ v42：8 个独立变量（照抄诊断页 L3 的简单变量绑定）
    page: 0,
    total: 1,
    curTitle: '',
    curAuthor: '',
    curId: '',
    loading: false,
    loadMsg: ''
  },

  // 非响应式
  _pages: [],
  _dyn: [],            // 动态书索引 [{id,title,segCount}]

  onInit() {
    this.buildList();
  },

  onShow() {
    // 从接收页回来时刷新，让新导入的书立刻出现
    this.buildList();
  },

  /**
   * 书单 = 内置书 + 动态书。
   *
   * 内置书的页数可以立刻算（正文就在 JS 里）；
   * 动态书的正文在磁盘上，必须读出来才能算页数 ——
   * 但一次读全部动态书会撑爆内存，所以先按「段数 × 平均每段字数」估页数，
   * 打开时才真正读盘并重新分页。
   */
  buildList() {
    const self = this;
    const list = [];

    for (let i = 0; i < BOOKS.length; i++) {
      const b = BOOKS[i];
      const p = paginate(b.text, CHARS_PER_LINE, LINES_PER_PAGE);
      const _t = clip(b.title, 12);
      list.push({
        id: b.id,
        title: _t,
        show: _t + ' · ' + b.author,   // ★ 单行显示，参考包同构：list-item 里只放一个 text
        author: b.author,
        pages: p.length,
        dyn: false,
        segCount: 0
      });
    }

    listDynamic(storage, function (arr) {
      self._dyn = arr;
      for (let i = 0; i < arr.length; i++) {
        const d = arr[i];
        const _t = clip(d.title, 12);
        list.push({
          id: d.id,
          title: _t,
          show: _t + ' · 手机导入',    // ★ 单行显示
          author: '手机导入',
          // 估算页数：段数 × 段均字数 / 每页字数，向上取整
          pages: estPages(d.segCount),
          dyn: true,
          segCount: d.segCount
        });
      }
      self.books = list;
    });
  },

  // ---------- 打开某本书 ----------
  openBook(idx) {
    const meta = this.books[idx];
    if (!meta) return;

    if (meta.dyn) {
      this.openDynamic(meta);
      return;
    }

    const book = getBook(meta.id);
    if (!book) return;
    this.applyText(book.id, book.title, book.author, book.text);
  },

  /** 动态书：先从磁盘按段读回全文，再分页 */
  openDynamic(meta) {
    const self = this;
    if (!meta.segCount) {
      this.loadMsg = '这本书没有有效内容';
      return;
    }
    this.loading = true;
    this.loadMsg = '正在读取 ' + meta.segCount + ' 段…';

    readSegments(file, meta.id, meta.segCount, function (text) {
      self.loading = false;
      self.loadMsg = '';
      self.applyText(meta.id, meta.title, '手机导入', text);
    }, function (seg) {
      self.loading = false;
      self.loadMsg = '第 ' + seg + ' 段读取失败，书可能不完整';
    });
  },

  /** 拿到全文后：分页 + 恢复进度 + 切到阅读态 */
  applyText(id, title, author, text) {
    const pages = paginate(text, CHARS_PER_LINE, LINES_PER_PAGE);
    if (!pages.length) return;

    this._pages = pages;
    this.curId = id;
    this.curTitle = title;
    this.curAuthor = author;
    this.total = pages.length;
    this.setPage(0);

    const self = this;
    storage.get({
      key: STORE_PREFIX + id,
      success: function (v) {
        const n = parseInt(v, 10);
        if (!isNaN(n) && n >= 0 && n < pages.length) {
          self.setPage(n);
        }
        self.mode = 'read';
        self.saveLast(id);
      },
      fail: function () {
        self.mode = 'read';
        self.saveLast(id);
      }
    });
  },

  /**
   * ★ 唯一的翻页入口：页码和正文行必须一起改。
   *   以前 page / curText 在 5 处各自赋值，很容易漏一个
   *   → 页码变了正文不变。现在只从这里改。
   */
  setPage(n) {
    const p = parseInt(n, 10) || 0;
    if (p < 0 || (this._pages.length && p >= this._pages.length)) return;
    this.page = p;
    this.curText = this._pages[p] == null ? '' : this._pages[p];
    this.lines = toRowStrings(this.curText);
    // ★ v42：诊断页 L3 用 {{tLine}} 简单变量真机全齐；数组下标 {{lines[n]}} 会间隔丢字。
    var _ls = this.lines;
    this.l0=_ls[0]; this.l1=_ls[1]; this.l2=_ls[2]; this.l3=_ls[3];
    this.l4=_ls[4]; this.l5=_ls[5]; this.l6=_ls[6]; this.l7=_ls[7];
    this.chars = toLines(this.curText);        // 保留兼容
  },

  saveLast(id) {
    storage.set({ key: STORE_LAST_BOOK, value: id });
  },

  savePos() {
    if (!this.curId) return;
    storage.set({ key: STORE_PREFIX + this.curId, value: String(this.page) });
  },

  // ---------- 翻页 ----------
  nextPage() {
    if (this.page < this.total - 1) {
      this.setPage(this.page + 1);
      this.savePos();
    }
  },

  prevPage() {
    if (this.page > 0) {
      this.setPage(this.page - 1);
      this.savePos();
    } else {
      this.backToList();
    }
  },

  backToList() {
    this.mode = 'list';
    this._pages = [];
    this.curText = '';
    this.lines = ['', '', '', '', '', '', '', ''];
    this.l0=this.l1=this.l2=this.l3=this.l4=this.l5=this.l6=this.l7='';
    this.chars = toLines('');
    this.page = 0;
  },

  goHome() {
    router.replace({ uri: 'pages/index/index' });
  },

  goImport() {
    router.replace({ uri: 'pages/import/import' });
  },

  // 侧边返回：在正文里退到书单，不直接退出应用
  onBackPress() {
    if (this.mode === 'read') {
      this.backToList();
      return true;
    }
    return false;
  }
}

/** 动态书页数估算：每段上限 800 字，每页 224 字 */
function estPages(segCount) {
  const n = parseInt(segCount, 10) || 0;
  if (!n) return 0;
  const chars = n * 800;
  const p = Math.ceil(chars / (CHARS_PER_LINE * LINES_PER_PAGE));
  return p < 1 ? 1 : p;
}
