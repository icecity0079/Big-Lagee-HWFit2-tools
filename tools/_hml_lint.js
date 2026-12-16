// 用真实的 ace-loader 解析器检查每个 HML 会产生多少 log。
// ★ 关键：lib/template.js 里
//     t = i ? "function () { return {} }" : compiler.transformTemplate(t)
//   i 是 logWarn 的返回值 —— **只要有 log（含 WARNING），整页模板直接变空**。
process.env.DEVICE_LEVEL = 'lite';
process.env.DEVICE_TYPE = 'liteWearable';

const path = require('path');
const ace = path.resolve('tools/_ace-loader/ace-loader');
const parser = require(path.join(ace, 'lib/parser'));
const fs = require('fs');
process.chdir('tools/_litebuild');
const SRC = path.resolve('..', '..', 'entry', 'src', 'main', 'js', 'default', 'pages');

const pages = ['index', 'reader', 'player', 'import', 'diag'];
let i = 0;

function next() {
  if (i >= pages.length) return;
  const p = pages[i++];
  const f = path.join(SRC, p, p + '.hml');
  if (!fs.existsSync(f)) { console.log(p + ' 文件不存在'); return next(); }
  const src = fs.readFileSync(f, 'utf8');
  parser.parseTemplate(src, f).then(function (r) {
    const logs = r.log || [];
    console.log('='.repeat(60));
    console.log(p + '.hml : log ' + logs.length + ' 条' +
      (logs.length ? '  ★★ 整页模板会变成空 return {}' : '  ✓ 正常'));
    logs.slice(0, 12).forEach(function (x) {
      console.log('    line ' + x.line + '  ' + x.reason);
    });
    next();
  }).catch(function (e) {
    console.log(p + ' ERR ' + e.message);
    next();
  });
}
next();
