/**
 * _domcheck.mjs —— 用 jsdom 真正执行 preview.html，验证渲染与交互
 *
 * 目的：preview.py 只做静态字符串检查，看不到「JS 报错导致白屏」这类问题。
 * 这里把 HTML 真正跑一遍：
 *   1) 页面脚本能不能无异常执行
 *   2) 书库是否渲染出「内置 3 本 + 模拟沙箱 4 本」
 *   3) 点「模拟收到一本」后书库是否增长、状态是否变 done
 *   4) 打开动态书能否翻页
 */
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

// ESM 不认 NODE_PATH，jsdom 装在 node 公共工作区里，必须走绝对路径
const JSDOM_HOME = process.env.JSDOM_HOME
  || 'C:/Users/wangq/.workbuddy/binaries/node/workspace/node_modules';
const jsdomUrl = pathToFileURL(path.join(JSDOM_HOME, 'jsdom', 'lib', 'api.js')).href;
const { JSDOM, VirtualConsole } = await import(jsdomUrl);

const HTML = process.argv[2] || 'preview.html';
const html = fs.readFileSync(HTML, 'utf8');

const errors = [];
const warns = [];
const vc = new VirtualConsole();
vc.on('jsdomError', (e) => errors.push('jsdomError: ' + e.message));
vc.on('error', (...a) => errors.push('console.error: ' + a.join(' ')));
vc.on('warn', (...a) => warns.push(a.join(' ')));

const dom = new JSDOM(html, {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  virtualConsole: vc,
  url: 'http://localhost/preview.html'
});

const { window } = dom;
const doc = window.document;
const $ = (id) => doc.getElementById(id);

// 给定时器一点时间跑
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

let fail = 0;
function check(name, cond, detail) {
  if (!cond) fail++;
  console.log(`  ${cond ? '✅' : '❌'} ${name}${detail ? '  ' + detail : ''}`);
}

await wait(200);

console.log('=== 1. 脚本执行 ===');
check('无脚本异常', errors.length === 0, errors.join(' | '));

console.log('\n=== 2. 首页 ===');
check('书名数已填充', $('bk-count').textContent.includes('篇'),
      $('bk-count').textContent);
check('帧数已填充', $('fr-count').textContent.includes('帧'),
      $('fr-count').textContent);

console.log('\n=== 3. 书库（内置 + 动态） ===');
const items = doc.querySelectorAll('#r-books .li');
console.log(`  渲染条目: ${items.length}`);
check('条目数 = 内置3 + 动态4 = 7', items.length === 7, `实际 ${items.length}`);
check('书库标题已填充', $('r-len').textContent === '7 篇', $('r-len').textContent);

const titles = Array.from(items).map((el) =>
  el.querySelector('.li-t').textContent);
console.log('  书名: ' + titles.join(' / '));
check('包含动态书「超长文本」', titles.includes('超长文本'));
check('包含动态书「English Sample」', titles.includes('English Sample'));

const dynMarks = Array.from(items).filter((el) =>
  el.querySelector('.li-a').textContent === '+').length;
check('动态书被标 +', dynMarks === 4, `实际 ${dynMarks}`);

console.log('\n=== 4. 接收页初始态 ===');
check('阶段文案', $('im-phase').textContent === '待接收', $('im-phase').textContent);
check('书库计数', $('im-bc').textContent === '4', $('im-bc').textContent);
check('进度 0%', $('im-pct').textContent === '0%', $('im-pct').textContent);

console.log('\n=== 5. 打开动态书并翻页 ===');
// 「超长文本」是 132000 字，页数应远超 100
const bigIdx = titles.indexOf('超长文本');
window.openBook(bigIdx);
check('进入阅读态', !$('r-read').classList.contains('hidden'));
const totalTxt = $('r-idx2').textContent;
const total = parseInt(totalTxt.split('/')[1], 10);
console.log(`  超长文本总页数: ${total}`);
check('页数 > 100（132000 字 / 192 字每页 ≈ 688）', total > 100, `${total} 页`);
check('首屏有文字', $('r-text').textContent.length > 100,
      `${$('r-text').textContent.length} 字`);

// ★ 注意：样例正文是「长文本测试。」重复，相邻页的字符内容会完全一样，
//   直接比对文本会误报「翻页无效」。这里改比对页码，并额外用一本
//   内容有区分度的书（English Sample，逐句不同）验证正文真的换页。
const firstPage = $('r-text').textContent;
window.nextPage();
check('页码递增到 2', $('r-idx').textContent === '2/' + total, $('r-idx').textContent);
check('第 2 页有内容', $('r-text').textContent.length > 0);
window.prevPage();
check('回退到第 1 页', $('r-idx').textContent === '1/' + total, $('r-idx').textContent);
check('回退后正文与首页一致', $('r-text').textContent === firstPage);

// 用 English Sample 验证「正文确实换页」（该文本每句都不同）
const enIdx = titles.indexOf('English Sample');
window.openBook(enIdx);
const enFirst = $('r-text').textContent;
window.nextPage();
const enSecond = $('r-text').textContent;
check('有区分度文本翻页后内容变化', enFirst !== enSecond,
      `${JSON.stringify(enFirst.slice(0, 18))} -> ${JSON.stringify(enSecond.slice(0, 18))}`);

console.log('\n=== 6. 模拟接收一本 ===');
window.backList();
window.mockReceive();
await wait(600);
const midPhase = $('im-phase').textContent;
const midPct = $('im-pct').textContent;
console.log(`  接收中阶段文案: ${midPhase} / ${midPct}`);
check('中途处于接收中（非瞬完）', midPhase === '接收中', midPhase);
await wait(3000);
console.log(`  完成阶段文案: ${$('im-phase').textContent}`);
check('状态变已完成', $('im-phase').textContent === '已完成',
      $('im-phase').textContent);
check('进度 100%', $('im-pct').textContent === '100%', $('im-pct').textContent);
check('接收页书库数 +1', $('im-bc').textContent === '5', $('im-bc').textContent);
check('阅读器书库数 +1', $('r-len').textContent === '8 篇', $('r-len').textContent);
const items2 = doc.querySelectorAll('#r-books .li').length;
check('书库条目变 8', items2 === 8, `实际 ${items2}`);

console.log('\n=== 7. 重置 ===');
window.mockReset();
check('回到待接收', $('im-phase').textContent === '待接收', $('im-phase').textContent);
check('进度归零', $('im-pct').textContent === '0%', $('im-pct').textContent);

if (warns.length) {
  console.log('\n--- 页面 warning ---');
  warns.slice(0, 10).forEach((w) => console.log('  ' + w));
}
if (errors.length) {
  console.log('\n--- 页面 error ---');
  errors.slice(0, 10).forEach((e) => console.log('  ' + e));
}

console.log(`\n${fail === 0 ? '✅ DOM 检查全部通过' : '❌ ' + fail + ' 项失败'}`);
window.close();
process.exit(fail === 0 ? 0 : 1);
