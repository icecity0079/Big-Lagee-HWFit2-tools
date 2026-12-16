/**
 * _selftest.mjs —— 用 Node 直接跑 importer.js + packer.js 的真实代码
 *
 * 为什么必须做这一步：
 *   tools/protocol.py 只是 importer.js 的「镜像」，
 *   镜像对了不代表本体对。这里把 importer.js 的源码真正加载进来，
 *   用意写的 file / storage 假实现替代 @system.file / @system.storage，
 *   验证「打包 → 分片 → 落盘 → 索引 → 回读」全链路。
 *
 * 用法：
 *   node tools/_selftest.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname).replace(/^\/([A-Za-z]:)/, '$1'), '..');
const COMMON = path.join(ROOT, 'entry', 'src', 'main', 'js', 'default', 'common');

const importer = await import(pathToFileURL(path.join(COMMON, 'importer.js')).href);
const packer = await import(pathToFileURL(path.join(COMMON, 'packer.js')).href);

/* ---------- 假沙箱：把 internal://app/ 映射到临时目录 ---------- */

function makeSandbox() {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fit2-'));
  // 与真机一致：internal://app/ 是应用私有根
  const appRoot = path.join(tmp, 'app');
  fs.mkdirSync(appRoot, { recursive: true });

  const toDisk = (uri) => path.join(appRoot, uri.replace('internal://app/', ''));
  const store = {};

  const file = {
    mkdir({ uri, recursive, success, fail }) {
      try {
        fs.mkdirSync(toDisk(uri), { recursive: !!recursive });
        success && success();
      } catch (e) {
        fail && fail('mkdir failed: ' + e.message);
      }
    },
    writeText({ uri, text, success, fail }) {
      try {
        fs.writeFileSync(toDisk(uri), text, 'utf8');
        success && success();
      } catch (e) {
        fail && fail('write failed: ' + e.message);
      }
    },
    readText({ uri, success, fail }) {
      try {
        success && success(fs.readFileSync(toDisk(uri), 'utf8'));
      } catch (e) {
        fail && fail('read failed: ' + e.message);
      }
    },
    rmdir({ uri, success, fail }) {
      try {
        fs.rmSync(toDisk(uri), { recursive: true, force: true });
        success && success();
      } catch (e) {
        fail && fail('rmdir failed: ' + e.message);
      }
    }
  };

  const storage = {
    get({ key, success, fail }) {
      if (Object.prototype.hasOwnProperty.call(store, key)) {
        success && success(store[key]);
      } else {
        fail && fail('not found');
      }
    },
    set({ key, value, success }) {
      store[key] = value;
      success && success();
    },
    delete({ key, success }) {
      delete store[key];
      success && success();
    }
  };

  return { tmp, appRoot, file, storage, store, toDisk };
}

/* ---------- 一次完整传输 ---------- */

function transfer(sb, title, text) {
  const st = { phase: 'idle', gotSeg: 0, chars: 0, title: '', msg: '' };
  const replies = [];
  const p = packer.pack(title, text);

  const imp = importer.createImporter({
    file: sb.file,
    storage: sb.storage,
    respond: (t) => replies.push(t),
    onState: (s) => {
      st.phase = s.phase;
      st.gotSeg = s.gotSeg;
      st.chars = s.chars;
      st.title = s.title || st.title;
      st.msg = s.msg;
    }
  });

  for (const m of p.messages) imp.handle(m);
  return { plan: p, st, replies };
}

function listDyn(sb) {
  return new Promise((resolve) => {
    importer.listDynamic(sb.storage, resolve);
  });
}

function readBack(sb, dir, segCount) {
  return new Promise((resolve, reject) => {
    importer.readSegments(sb.file, dir, segCount, resolve, reject);
  });
}

/* ---------- 用例 ---------- */

const CASES = [
  {
    name: '中等篇幅（多片）',
    title: '腕上阅读',
    text: '屏幕只有 1.74 英寸。' + '这是一段用于填充的测试文字，重复出现以制造足够长的内容。'.repeat(40)
  },
  { name: '空文本', title: '空文档', text: '' },
  {
    name: '超长（跨 100 片目录）',
    title: '超长文本',
    text: '长文本测试。'.repeat(22000)
  },
  {
    name: '纯 ASCII',
    title: 'English Sample',
    text: 'The quick brown fox jumps over the lazy dog. '.repeat(200)
  },
  {
    name: 'emoji（代理对不被切断）',
    title: '表情测试',
    text: '😀🚀🎉'.repeat(600)
  }
];

let failed = 0;

for (const c of CASES) {
  const sb = makeSandbox();
  const { plan, st, replies } = transfer(sb, c.title, c.text);

  const back = await readBack(sb, plan.dir, plan.segCount);
  const roundTrip = back === c.text;
  const idx = await listDyn(sb);
  const inIndex = idx.length === 1 && idx[0].id === plan.dir && idx[0].title === c.title;
  const phaseOk = st.phase === 'done';
  const replyOk = replies[0] === '=' && replies[replies.length - 1] === '!'
                  && replies.filter((r) => r === '&').length === plan.segCount;

  const ok = roundTrip && inIndex && phaseOk && replyOk;
  if (!ok) failed++;

  console.log(`\n=== ${c.name} ===`);
  console.log(`  正文长度  : ${c.text.length} 字`);
  console.log(`  分片数    : ${plan.segCount} 片`);
  console.log(`  书名目录  : ${plan.dir}`);
  console.log(`  末片路径  : ${importer.segPath(plan.dir, plan.segCount).replace('internal://app/', '')}`);
  console.log(`  状态机    : ${st.phase}（期望 done） ${phaseOk ? '✅' : '❌'}`);
  console.log(`  回执序列  : ${replies[0]}…${replies[replies.length - 1]}，共 ${plan.segCount} 个 & ${replyOk ? '✅' : '❌'}`);
  console.log(`  索引登记  : ${inIndex ? '✅ ' + idx[0].title + ' / ' + idx[0].segCount + ' 段' : '❌ ' + JSON.stringify(idx)}`);
  console.log(`  往返一致  : ${roundTrip ? '✅ 是' : '❌ 否'}`);
  if (!roundTrip) {
    console.log(`    原文 ${c.text.length} 字 / 回读 ${back.length} 字`);
    for (let k = 0; k < Math.min(c.text.length, back.length); k++) {
      if (c.text[k] !== back[k]) {
        console.log(`    首个差异位置 ${k}: ${JSON.stringify(c.text.slice(k, k + 12))} vs ${JSON.stringify(back.slice(k, k + 12))}`);
        break;
      }
    }
  }
  fs.rmSync(sb.tmp, { recursive: true, force: true });
}

/* ---------- 交叉校验：JS 打包 vs Python 打包必须逐字节相同 ---------- */

function crossCheck() {
  console.log('\n=== 交叉校验：JS packer 与 Python protocol 是否一致 ===');
  // 刻意选 1300 字：跨越分片边界（800 一片，会切成 2 片），
  // 且含中英混排，能同时验证 UTF-16 切片与 check 串计算
  const title = '交叉校验';
  const text = ('同一段文字交给两端分别打包，消息流必须逐条相同。'
                + 'Mixed ASCII content 12345. ').repeat(30);
  const p = packer.pack(title, text);
  fs.mkdirSync(path.join(ROOT, '_mock'), { recursive: true });
  const out = path.join(ROOT, '_mock', '_crosscheck.json');
  fs.writeFileSync(out, JSON.stringify({
    title, text, dir: p.dir, segCount: p.segCount,
    messages: p.messages
  }, null, 0), 'utf8');
  console.log(`  样本长度  : ${text.length} 字`);
  console.log(`  分片数    : ${p.segCount} 片`);
  console.log(`  消息条数  : ${p.messages.length} 条`);
  return out;
}

const crossFile = crossCheck();
console.log('  JS 侧已导出: ' + crossFile);

console.log(`\n总计 ${CASES.length} 个用例，${failed === 0 ? '✅ 全部通过' : '❌ ' + failed + ' 个失败'}`);
process.exit(failed === 0 ? 0 : 1);
