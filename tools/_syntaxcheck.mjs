/**
 * _syntaxcheck.mjs —— 校验所有页面 / 模块 JS 的语法
 *
 * 用手表的页面文件是 ES module 写法（import/export），且依赖 @system.* 平台模块，
 * 本机 node 无法解析这些说明符，但**语法**可以单独检查：
 * 把 .js 临时复制成 .mjs，交给 `node --check`（它按 ESM 解析，不执行、不解析依赖）。
 *
 * 用法：node tools/_syntaxcheck.mjs
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const ROOT = process.argv[2] || 'entry/src/main/js/default';
const files = [];

function walk(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) walk(p);
    else if (e.name.endsWith('.js')) files.push(p);
  }
}
walk(ROOT);

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'syntax-'));
let fail = 0;

for (const f of files.sort()) {
  const base = f.replace(/[\\/]/g, '_').replace(/\.js$/, '.mjs');
  const dst = path.join(tmp, base);
  fs.copyFileSync(f, dst);
  try {
    execFileSync(process.execPath, ['--check', dst], { stdio: 'pipe' });
    console.log(`✅ ${f}`);
  } catch (e) {
    fail++;
    console.log(`❌ ${f}`);
    const msg = (e.stderr || e.stdout || '').toString().split('\n')
      .filter((l) => l.trim() && !/^\s*at\s/.test(l) && !/^Node\.js/.test(l))
      .slice(0, 6);
    msg.forEach((l) => console.log('   ' + l.trim()));
  }
}

fs.rmSync(tmp, { recursive: true, force: true });
console.log(`\n共 ${files.length} 个文件，${fail === 0 ? '✅ 语法全部通过' : '❌ ' + fail + ' 个失败'}`);
process.exit(fail === 0 ? 0 : 1);
