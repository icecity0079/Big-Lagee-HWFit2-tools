# -*- coding: utf-8 -*-
"""腕上媒体 的应用图标图形（唯一真源）。

★ 背景（为什么要有这个文件）
   以前 make_icon.py 与 make_bin_icon.py **各画一套**：一个画整块不透明方块，
   一个画四角透明的圆——同一个图标在包里有两个版本，桌面读 .bin、列表读 .png，
   两处观感不一致。后来虽然把两边都改成「圆环 + 中心方块」，
   但那个图形本身不好看：用户看到的就是「绿色圈 + 绿色方块」。

★ 本次（2026-12-15 第十轮）改成
     实心青绿渐变的圆 + 一枚白色播放三角
   —— 播放三角与「媒体」这个应用名对应，圆内单色主体在 80px 小图标上
   也看得清；圆外四角全透明，系统按圆形裁切后不会露出方形底色。

★ 绘制方式
   4×4 超采样（每像素 16 个子采样点）算覆盖率，所以圆和三角的边缘
   都是抗锯齿的，不会有 114px 上的阶梯锯齿。

★ 调用者
   tools/make_icon.py     → write_png() 用它出 PNG
   tools/make_bin_icon.py → make_bin_icon() 用它出 .bin
   两者必须调用 render_rgba()，这样 .png 与 .bin 逐像素一致。
"""
import math

# ---- 配色 ----
COL_CENTER = (0x4A, 0xE3, 0xD2)   # 圆心：亮青绿
COL_EDGE = (0x14, 0x9E, 0x93)     # 边缘：深青绿
COL_PLAY = (0xFF, 0xFF, 0xFF)     # 播放三角：纯白
TRANS = (0x00, 0x00, 0x00, 0x00)  # 圆外：全透明

SS = 4          # 每轴超采样数（4 → 每像素 16 子采样）
R_RATIO = 0.492  # 圆半径 / size（<0.5，让最外圈 alpha 平滑收边）


def _in_tri(x, y):
    """归一化坐标（圆心为原点，size=1）下判断是否在播放三角内。"""
    ax, ay = 0.170, 0.0       # 右顶点
    bx, by = -0.130, -0.200   # 左上
    cx, cy = -0.130, 0.200    # 左下
    # 三条边同号 => 在内
    d1 = (x - bx) * (ay - by) - (ax - bx) * (y - by)
    d2 = (x - cx) * (by - cy) - (bx - cx) * (y - cy)
    d3 = (x - ax) * (cy - ay) - (cx - ax) * (y - ay)
    neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (neg and pos)


def _lerp(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def render_rgba(size):
    """返回从上到下、从左到右的 RGBA 像素列表，长度 size*size。"""
    cx = cy = (size - 1) / 2.0
    r = size * R_RATIO
    inv = 1.0 / (size * 1.0)   # 归一化分母
    px = []
    for y in range(size):
        for x in range(size):
            cov_c = 0
            cov_t = 0
            for sy in range(SS):
                fy = y + (sy + 0.5) / SS
                for sx in range(SS):
                    fx = x + (sx + 0.5) / SS
                    dx = fx - cx
                    dy = fy - cy
                    if dx * dx + dy * dy <= r * r:
                        cov_c += 1
                        if _in_tri(dx * inv, dy * inv):
                            cov_t += 1
            if cov_c == 0:
                px.append(TRANS)
                continue
            # 圆内底色：按到圆心的距离做径向渐变
            dist = math.hypot(x - cx, y - cy) / (r or 1)
            base = _lerp(COL_CENTER, COL_EDGE, min(1.0, dist))
            if cov_t:
                rgb = _lerp(base, COL_PLAY, cov_t / float(cov_c))
            else:
                rgb = base
            a = int(round(255.0 * cov_c / (SS * SS)))
            px.append((rgb[0], rgb[1], rgb[2], a))
    return px
