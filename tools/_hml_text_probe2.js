// 确认 text 文本内容写法编译后的产物（attrs / children）
process.env.DEVICE_LEVEL = 'lite';
process.env.DEVICE_TYPE = 'liteWearable';

const path = require('path');
const ace = path.resolve('tools/_ace-loader/ace-loader');
const parser = require(path.join(ace, 'lib/parser'));

const CASES = [
  ['静态文本',   '<text class="a">静态文字</text>'],
  ['绑定文本',   '<text class="a">{{x}}</text>'],
  ['混合文本',   '<text class="t t1">{{item}}</text>'],
  ['text在row中', '<div class="row"><text class="s">A</text><text class="b">{{v}}</text></div>'],
  ['for循环text','<div class="col"><text class="l" for="{{i in lines}}">{{i}}</text></div>'],
];

let i = 0;
function next() {
  if (i >= CASES.length) return;
  const [name, body] = CASES[i++];
  const src = `<div class="root">${body}</div>`;
  parser.parseTemplate(src, 'test.hml').then(function (r) {
    console.log('\n' + '='.repeat(70));
    console.log('%s   log=%d', name, (r.log || []).length);
    console.log('  返回对象字段: ' + Object.keys(r).join(', '));
    let s = '';
    try {
      if (typeof r.result === 'string') s = r.result;
      else if (typeof r.code === 'string') s = r.code;
      else if (r.result) s = JSON.stringify(r.result);
      else s = JSON.stringify(r);
    } catch (e) { s = 'ERR ' + e.message; }
    // 只打印含 _c( 的片段
    const idx = s.indexOf('_c(');
    console.log('  产物片段:');
    console.log('  ' + (idx >= 0 ? s.slice(idx, idx + 420) : s.slice(0, 420)).replace(/\s+/g, ' '));
    next();
  }).catch(function (e) {
    console.log('\n%s  ERR %s', name, e.message);
    next();
  });
}
next();
