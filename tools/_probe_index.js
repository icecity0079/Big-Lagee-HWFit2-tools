/* 验证 ace-loader 是否支持 {{chars[0]}} 数组索引 + 嵌套 for 生成单字符 text */
process.env.DEVICE_LEVEL = 'lite';
process.env.DEVICE_TYPE = 'liteWearable';
const path = require('path');
const fs = require('fs');
const ace = path.resolve('tools/_ace-loader/ace-loader');
const parser = require(path.join(ace, 'lib/parser'));

const cases = {
  '索引访问 {{chars[0]}}': '<div class="root"><text class="t">{{chars[0]}}</text></div>',
  '嵌套for char in row': '<div class="root"><div class="row" for="{{row in rows}}"><text class="t" for="{{ch in row}}">{{ch}}</text></div></div>',
  '扁平for in chars': '<div class="root"><text class="t" for="{{ch in chars}}">{{ch}}</text></div>',
};

for (const name of Object.keys(cases)) {
  const r = parser.parseTemplate(cases[name], { fileName: 'probe.hml' }, {});
  const logs = r.log || [];
  console.log('\n=== ' + name + ' ===');
  console.log('log 数:', logs.length);
  logs.forEach(l => console.log('   ', l));
  if (logs.length === 0) {
    // 打印编译产物
    try {
      const compiler = require(path.join(ace, 'lib/template'));
      const out = compiler.transformTemplate ? compiler.transformTemplate(cases[name]) : '(no transformTemplate)';
      console.log('产物:', String(out).slice(0, 400));
    } catch (e) {
      console.log('产物获取失败:', e.message);
    }
  }
}
