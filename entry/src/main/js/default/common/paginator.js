/**
 * 分页器：把长文本切成"每页可显示"的片段
 *
 * ★★★ v38 关键修正：分页单位必须与正文槽位严格 1:1 ★★★
 * 正文模板是 8 行 × 12 列 = 96 个单字槽位。以前这里设 12 行/页（144 字），
 * 一页 144 字塞进 96 槽位 → 后面 48 字直接丢失，而且按字符顺序铺满后
 * 行边界全错位（"每行丢字、不换行"）。
 * 现在：每行严格 12 字、每页严格 8 行 = 96 字，与槽位逐格对齐。
 *
 * 换行不再按显示宽度折行（宽度折行会让英文一行塞进 20+ 字符，
 * 而槽位只有 12 列，仍会丢字）。改为按"字符数"硬切，一个字符一个槽位。
 *
 * Lite Wearable 的 JerryScript 不支持正则字面量，全部用 split/join、charAt。
 */

/* 8 行 × 12 列 = 96 槽位，与 reader.hml / 参考包 readzh.js 一致 */
export const CHARS_PER_LINE = 12;
export const LINES_PER_PAGE = 8;
export const CHARS_PER_PAGE = CHARS_PER_LINE * LINES_PER_PAGE;   // 96

/**
 * 按字符数硬切段落（一个字符占一个槽位，不做宽度估算）。
 * 段内显式换行用 split('\n') 保留，空行也保留（占一整行槽位）。
 */
function wrapParagraph(para, cpl) {
  const rawLines = String(para == null ? '' : para).split('\n');
  const out = [];
  for (let i = 0; i < rawLines.length; i++) {
    const s = rawLines[i];
    if (s.length === 0) {
      out.push('');
      continue;
    }
    let line = '';
    for (let j = 0; j < s.length; j++) {
      line += s.charAt(j);
      if (line.length >= cpl) {
        out.push(line);
        line = '';
      }
    }
    if (line.length > 0) out.push(line);
  }
  return out;
}

/** 字符串版全局替换，替代正则（JerryScript 不支持正则字面量） */
function splitJoin(s, from, to) {
  return s.split(from).join(to);
}

/**
 * @param {string} text 完整文本
 * @param {number} cpl  每行字数（默认 12）
 * @param {number} lpp  每页行数（默认 8）
 * @return {string[]}   每一页的文本（行间用 \n 连接，恰好 8 行 × 12 字）
 */
export function paginate(text, cpl, lpp) {
  const _cpl = cpl || CHARS_PER_LINE;
  const _lpp = lpp || LINES_PER_PAGE;

  const clean = splitJoin(splitJoin(String(text || ''), '\r\n', '\n'), '\t', '  ');
  const paras = clean.split('\n');
  const allLines = [];
  for (let i = 0; i < paras.length; i++) {
    const w = wrapParagraph(paras[i], _cpl);
    for (let k = 0; k < w.length; k++) allLines.push(w[k]);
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

/** 估算页数，用于目录预览 */
export function estimatePages(text, cpl, lpp) {
  const _cpl = cpl || CHARS_PER_LINE;
  const _lpp = lpp || LINES_PER_PAGE;
  const lines = Math.ceil(String(text || '').length / _cpl);
  return Math.max(1, Math.ceil(lines / _lpp));
}
