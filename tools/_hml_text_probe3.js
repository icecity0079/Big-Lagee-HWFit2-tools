// 验证 text 使用「文本内容」写法的各种表达式，以及 style 属性内联写法
process.env.DEVICE_LEVEL = 'lite';
process.env.DEVICE_TYPE = 'liteWearable';

const path = require('path');
const ace = path.resolve('tools/_ace-loader/ace-loader');
const parser = require(path.join(ace, 'lib/parser'));

const CASES = [
  ['混合 插值+中文', '{{bookCount}} 篇 · 分页渲染'],
  ['纯中文',         '腕上媒体'],
  ['纯插值',         '{{t}}'],
  ['两个插值+中文',  '{{a}} 帧 · {{b}} fps'],
  ['含空格前后',     ' 上下滑动 '],
];

let i = 0;
function next() {
  if (i >= CASES.length) {
    testStyle();
    return;
  }
  const [name, inner] = CASES[i++];
  const src = `<div class="root"><text class="a">${inner}</text></div>`;
  parser.parseTemplate(src, 'test.hml').then(function (r) {
    const logs = r.log || [];
    console.log('\n' + '-'.repeat(64));
    console.log('%s   log=%d  %s', name, logs.length, logs.length ? '✗' : '✓');
    logs.forEach(x => console.log('     L%d %s', x.line, x.reason));
    const p = r.parsed || '';
    const m = p.match(/"value":\s*([^\n]+)/);
    console.log('     value → %s', m ? m[1].trim() : '(无)');
    next();
  }).catch(e => { console.log('%s ERR %s', name, e.message); next(); });
}

function testStyle() {
  console.log('\n' + '='.repeat(64));
  console.log('内联 style 属性测试');
  const src = '<div class="root"><text class="a" style="font-size: 20px; color: #ffffff">{{x}}</text></div>';
  parser.parseTemplate(src, 'test.hml').then(function (r) {
    console.log('  log=%d', (r.log || []).length);
    (r.log || []).forEach(x => console.log('     L%d %s', x.line, x.reason));
    console.log('  parsed: %s', (r.parsed || '').replace(/\s+/g, ' ').slice(0, 400));
  }).catch(e => console.log('  ERR ' + e.message));
}
next();
