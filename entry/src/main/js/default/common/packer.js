/**
 * packer.js —— 发送端打包器（手机侧的 JS 镜像）
 *
 * 两个用途：
 *   1. 手表本机自检：不接手机也能造出一串协议消息，喂给 importer.js
 *      验证「解析 → 落盘 → 回读」整条链路。
 *   2. 将来做真实手机端时，这段逻辑可直接搬过去，
 *      只需把 messages() 的返回逐条交给 Wear Engine 的 sendMsg。
 *
 * 与 tools/protocol.py 的 Sender 严格对齐，改一处必须改两处。
 */

import { CHUNK_CHARS, makeCheck, makeDirName } from './importer.js';

function pad(n, w) {
  let s = String(n);
  while (s.length < w) s = '0' + s;
  return s;
}

/**
 * 按字符切分。JS 里 slice 按 UTF-16 code unit 切，
 * 中文与 ASCII 都在 BMP 内，不会被切坏；
 * 但 emoji（代理对）可能被切断，所以切点做一次保护。
 */
export function splitText(text, chunk) {
  const size = chunk || CHUNK_CHARS;
  const out = [];
  let i = 0;
  while (i < text.length) {
    let end = i + size;
    if (end >= text.length) {
      out.push(text.slice(i));
      break;
    }
    // 若切点落在代理对中间，往回让一位
    const code = text.charCodeAt(end - 1);
    if (code >= 0xD800 && code <= 0xDBFF) end -= 1;
    out.push(text.slice(i, end));
    i = end;
  }
  if (!out.length) out.push('');
  return out;
}

/** 稳定的 6 位书号：同一书名永远得到同一个 id */
export function bookId(title) {
  let h = 0;
  for (let i = 0; i < title.length; i++) {
    h = (h * 31 + title.charCodeAt(i)) % 1000000;
  }
  return pad(h, 6);
}

/**
 * 把一篇文本编码成协议消息数组。
 * @returns {Object} { id, dir, segCount, check, messages }
 */
export function pack(title, text, opt) {
  const t = (title || '未命名').slice(0, 40);
  const chunks = splitText(text);
  const segCount = chunks.length;
  const check = makeCheck(text.length, segCount);
  const id = (opt && opt.id) || bookId(t);
  const dir = makeDirName(id, check);

  const messages = ['='];
  for (let i = 0; i < chunks.length; i++) {
    const seg = i + 1;
    messages.push('^' + id + pad(seg, 7) + check + t);
    messages.push('%' + chunks[i]);
    messages.push('&');
  }
  messages.push('*');

  return {
    id: id,
    dir: dir,
    check: check,
    segCount: segCount,
    chars: text.length,
    messages: messages
  };
}
