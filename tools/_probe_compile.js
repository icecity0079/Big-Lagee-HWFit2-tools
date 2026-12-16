process.env.DEVICE_LEVEL='lite'; process.env.DEVICE_TYPE='liteWearable';
const path=require('path'), fs=require('fs');
const ace=path.resolve('tools/_ace-loader/ace-loader');
const parser=require(path.join(ace,'lib/parser'));
const cases={
  '数组索引':'<div class="root"><text class="t">{{chars[0]}}</text><text class="t">{{chars[1]}}</text></div>',
  '静态多text':'<div class="root"><text class="t">{{c0}}</text><text class="t">{{c1}}</text><text class="t">{{c2}}</text></div>',
  '单层for':'<div class="root"><text class="t" for="{{ch in chars}}">{{ch}}</text></div>',
};
for(const name of Object.keys(cases)){
  const r=parser.parseTemplate(cases[name],{fileName:(Object.keys(cases).indexOf(name))+'.hml'},{});
  let code='';
  for(const k of Object.keys(r)) if(typeof r[k]==='string'&&r[k].includes('_c(')) code=r[k];
  console.log('\n==='+name+'=== logs='+(r.log||[]).length);
  console.log('产物片段:', code.slice(0,500)||JSON.stringify(Object.keys(r)));
}
