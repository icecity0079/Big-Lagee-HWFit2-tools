/**
 * 分页器：把长文本切成"每页可显示"的片段
 * 轻量级穿戴的 text 组件不支持长文本自动分页，必须自己切。
 *
 * ★ 关键约束：Lite Wearable 的 CSS 不支持 line-height
 *   （IDE 的 cssConfig.json 里 line-height / font-weight 的
 *    supportedDevices 明确不含 liteWearable），所以行高无法指定，
 *   只能由字号隐含决定。这意味着「每页多少行」不可能精确，
 *   必须留足余量：
 *     - 字号 18px，默认行高一般 1.2~1.4 倍 -> 21.6~25.2px
 *     - 正文区高 396px -> 实际能放 15~18 行
 *     - 这里只取 12 行，宁可每页留白，也不让文字被裁掉
 *
 *   反过来，如果哪天要压满，把 LINES_PER_PAGE 调大即可，
 *   但必须在真机上看过有没有被截断。真机没验证过之前，别调。
 *
 * 换机型只改下面两个常量。
 */

/* v35：真机实测 16 字/行时长文本在 Lite 上「行内缺字、不连续」。
   缩短到 12 字/行，配 font-size 22（12×22=264px < 正文区 308px），留足余量。 */
export const CHARS_PER_LINE = 12;
export const LINES_PER_PAGE = 12;
export const CHARS_PER_PAGE = CHARS_PER_LINE * LINES_PER_PAGE;

/**
 * 按显示宽度折行（中文按字宽算，英文按 0.55 字宽估）
 * 不做排版美化，只保证不出界。
 */
function wrapParagraph(para, cpl) {
  // 段落内先按显式换行拆
  const rawLines = para.split('\n');
  const out = [];
  for (let i = 0; i < rawLines.length; i++) {
    let line = '';
    let width = 0;
    const s = rawLines[i];
    for (let j = 0; j < s.length; j++) {
      const ch = s.charAt(j);
      // 全角/中文计 1.0，半角计 0.55
      const w = ch.charCodeAt(0) > 255 ? 1.0 : 0.55;
      if (width + w > cpl) {
        out.push(line);
        line = ch;
        width = w;
      } else {
        line += ch;
        width += w;
      }
    }
    out.push(line);
  }
  return out;
}

/**
 * 字符串版的「全局替换」，替代 String.replace(/.../g, ...)。
 * Lite Wearable 的 JerryScript profile 不支持正则字面量，
 * 一旦出现，snapshot 生成阶段就失败，整个页面的 .bc 都产不出来。
 * @param {string} s    源串
 * @param {string} from 要替换的子串（按字面量，不是模式）
 * @param {string} to   替换成什么
 * @return {string}
 */
function splitJoin(s, from, to) {
  return s.split(from).join(to);
}

/**
 * @param {string} text 完整文本
 * @param {number} cpl  每行字数
 * @param {number} lpp  每页行数
 * @return {string[]}   每一页的文本（行间用 \n 连接）
 */
export function paginate(text, cpl, lpp) {
  const _cpl = cpl || CHARS_PER_LINE;
  const _lpp = lpp || LINES_PER_PAGE;

  // ★ 不能用正则：Lite Wearable 的 JerryScript profile 编译期就会报
  //   "Regexp is not supported in the selected profile"（snapshot 生成失败，
  //   整个页面的 .bc 都出不来）。这里全改成字符串 split/join，语义等价。
  //   原写法: .replace(/\r\n/g,'\n').replace(/\t/g,'  ')
  const clean = splitJoin(splitJoin(String(text || ''), '\r\n', '\n'), '\t', '  ');
  const paras = clean.split('\n');
  const allLines = [];
  for (let i = 0; i < paras.length; i++) {
    const p = paras[i];
    if (p === '') {
      allLines.push('');           // 保留空行
    } else {
      const w = wrapParagraph(p, _cpl);
      for (let k = 0; k < w.length; k++) allLines.push(w[k]);
    }
  }

  const pages = [];
  let buf = [];
  for (let i = 0; i < allLines.length; i++) {
    buf.push(allLines[i]);
    if (buf.length >= _lpp) {
      pages.push(buf.join('\n'));
      buf = [];
    }
  }
  if (buf.length > 0) pages.push(buf.join('\n'));
  if (pages.length === 0) pages.push('');
  return pages;
}

/** 估算页数，用于目录预览，不生成正文 */
export function estimatePages(text, cpl, lpp) {
  const _cpl = cpl || CHARS_PER_LINE;
  const _lpp = lpp || LINES_PER_PAGE;
  const lines = Math.ceil(String(text || '').length / _cpl);
  return Math.max(1, Math.ceil(lines / _lpp));
}
