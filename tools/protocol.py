# -*- coding: utf-8 -*-
"""protocol.py —— 手记式分片传输协议的 Python 实现（手机端模拟）

与手表端 common/importer.js 严格对应。两边共用同一份协议定义：

    手机 → 手表
      '='                              开始
      '^' + id(6) + seg(7) + check(7) + title   分片头
      '%' + 正文                        正文分片
      '&'                               提交落盘
      '*'                               结束

    手表 → 手机
      '=' 已就绪 / '&' 本片已落盘 / '!' 全部完成

落盘结构：
    internal://app/n{id}{check}/{高位5位}/{低位2位}.txt
"""
import os

APP_DIR = 'internal://app/'
CHUNK_CHARS = 800
SEG_PER_DIR = 100


def pad(n, w):
    return str(n).rjust(w, '0')


def book_id(title):
    """与 packer.js 的 bookId() 完全一致的稳定哈希。

    不能用内置 hash()：CPython 对 str 的 hash 带随机化种子
    （PYTHONHASHSEED），同一书名在不同进程里结果不同，
    会导致「模拟落盘的目录」和「真机算出的目录」对不上。
    这里刻意复刻 JS 的 h = (h*31 + codeUnit) % 1000000。
    """
    h = 0
    for ch in title:
        h = (h * 31 + ord(ch)) % 1000000
    return pad(h, 6)


def seg_relpath(dir_name, seg):
    """返回相对路径（不含 internal://app/ 前缀）"""
    high = (seg - 1) // SEG_PER_DIR
    low = (seg - 1) % SEG_PER_DIR
    return '%s/%s/%s.txt' % (dir_name, pad(high, 5), pad(low, 2))


def make_check(text_len, seg_count):
    v = (text_len * 31 + seg_count * 17) % 10000000
    return pad(v, 7)


def split_text(text, chunk=CHUNK_CHARS):
    """按字符切分。不能切坏 UTF-8 多字节，所以按 Python 字符切。"""
    out = []
    for i in range(0, len(text), chunk):
        out.append(text[i:i + chunk])
    return out or ['']


class Sender:
    """把一篇文本编码成一串协议消息。

    不直接发包，而是产出一个消息列表，方便：
      - 真机：逐条交给 Wear Engine 发
      - 模拟：逐条交给 importer.handle()
      - 调试：打印出来看
    """

    def __init__(self, title, text, book_id_=None):
        self.title = title
        self.text = text
        self.chunks = split_text(text)
        self.seg_count = len(self.chunks)
        self.check = make_check(len(text), self.seg_count)
        if book_id_ is None:
            # 与 packer.js 同算法：同一书名永远落在同一目录，可重复传输覆盖
            book_id_ = book_id(title)
        self.book_id = book_id_
        self.dir_name = 'n' + self.book_id + self.check

    def messages(self):
        msgs = ['=']
        for i, chunk in enumerate(self.chunks, 1):
            msgs.append('^%s%s%s%s' % (
                self.book_id, pad(i, 7), self.check, self.title))
            msgs.append('%' + chunk)
            msgs.append('&')
        msgs.append('*')
        return msgs

    def plan(self):
        """把落盘计划列出来，便于校验路径"""
        return [(i, seg_relpath(self.dir_name, i), len(c))
                for i, c in enumerate(self.chunks, 1)]


def write_plan_to_disk(root_dir, sender):
    """模拟落盘：把消息过一遍，真实写到 root_dir 下。

    这是 mock_sender 的核心——用真实的协议解析器 + 真实的写文件，
    只是把 internal://app/ 换成磁盘目录。
    """
    written = []
    cur_seg = None
    buf = []

    for msg in sender.messages():
        head = msg[0]
        if head == '=':
            cur_seg = None
            buf = []
        elif head == '^':
            cur_seg = int(msg[7:14])
            buf = []
        elif head == '%':
            buf.append(msg[1:])
        elif head == '&':
            if cur_seg is None:
                raise ValueError('收到 & 但没有分片头')
            rel = seg_relpath(sender.dir_name, cur_seg)
            path = os.path.join(root_dir, rel.replace('/', os.sep))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(''.join(buf))
            written.append((cur_seg, path))
            buf = []
        elif head == '*':
            pass
    return written


def rebuild(root_dir, dir_name, seg_count):
    """按段号顺序读回并拼接，用于验证往返无损"""
    parts = []
    for i in range(1, seg_count + 1):
        rel = seg_relpath(dir_name, i)
        path = os.path.join(root_dir, rel.replace('/', os.sep))
        with open(path, encoding='utf-8') as f:
            parts.append(f.read())
    return ''.join(parts)
