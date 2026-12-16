// 逐个测试 text 组件的各种写法，找出「log=0 且能产出 attrs.value」的写法。
// ★ 背景：template.js 里只要 r.log 非空，整页模板就被换成 return {}，
//   编译依然 SUCCESS。所以 log 必须为 0 才可用。
process.env.DEVICE_LEVEL = 'lite';
process.env.DEVICE_TYPE = 'liteWearable';

const path = require('path');
const ace = path.resolve('tools/_ace-loader/ace-loader');
const parser = require(path.join(ace, 'lib/parser'));

const CASES = [
  ['A 静态文本内容',        '<text class="a">静态</text>'],
  ['B value属性-静态',      '<text class="a" value="静态"></text>'],
  ['C 双括号文本内容',      '<text class="a">{{x}}</text>'],
  ['D value属性-绑定',      '<text class="a" value="{{x}}"></text>'],
  ['E 自闭合-静态',         '<text class="a" value="静态" />'],
  ['F 自闭合仅class',       '<text class="a" />'],
  ['G 文本内容+style',      '<text class="a" style="font-size:20px">静态</text>'],
  ['H input-btn-value绑定', '<input class="a" type="button" value="{{x}}" />'],
];

const tpl = (body) => `<div class="root">${body}</div>`;

let i = 0;
function next() {
  if (i >= CASES.length) { console.log('\n===== 结束 ====='); return; }
  const [name, body] = CASES[i++];
  const src = tpl(body);
  parser.parseTemplate(src, 'test.hml').then(function (r) {
    const logs = r.log || [];
    const ok = logs.length === 0;
    console.log('\n' + '='.repeat(66));
    console.log('%s  →  log %d 条  %s', name, logs.length, ok ? '✓ 可用' : '✗ 模板会被清空');
    logs.forEach(function (x) { console.log('      L%d %s', x.line, x.reason); });
    if (ok) {
      try {
        const out = r.result || r.code || r;
        const s = typeof out === 'string' ? out : JSON.stringify(out);
        const m = s.match(/_c\(\s*["']text["'][\s\S]{0,220}/);
        console.log('      产物: ' + (m ? m[0].replace(/\s+/g, ' ') : '(未捕获)'));
      } catch (e) { console.log('      产物解析失败: ' + e.message); }
    }
    next();
  }).catch(function (e) {
    console.log('\n%s  →  ERR %s', name, e.message);
    next();
  });
}
next();
