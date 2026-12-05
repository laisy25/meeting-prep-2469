"""保密标记：【不公开】……【/不公开】之间的内容 trusted=confidential。

设计要点：
- 标记本身从正文里删掉（不给模型看「这段是密」这种提示），但记录它在**最终文本**
  中的字符区间（半开区间），于是每个分段只要与该区间相交就置 confidential=true；
- 允许嵌套（按深度计），未闭合的「【不公开】」一律记到文末——宁可多标，不可漏标；
- 兼容半角方括号写法 [/不公开]。
"""

from __future__ import annotations

import re

_MARKER = re.compile(r"[【\[]\s*(?P<close>/)?\s*不公开\s*[】\]]")


def strip_markers(text: str) -> tuple[str, list[tuple[int, int]]]:
    """删除保密标记，返回（净化文本, 机密区间列表），区间基于返回的文本坐标。"""
    out: list[str] = []
    out_len = 0
    spans: list[tuple[int, int]] = []
    depth = 0
    span_start = 0
    cursor = 0

    for match in _MARKER.finditer(text):
        chunk = text[cursor:match.start()]
        if chunk:
            out.append(chunk)
            out_len += len(chunk)
        cursor = match.end()

        if match.group("close"):
            depth = max(0, depth - 1)
            if depth == 0:
                spans.append((span_start, out_len))
        else:
            if depth == 0:
                span_start = out_len
            depth += 1

    tail = text[cursor:]
    if tail:
        out.append(tail)
        out_len += len(tail)
    if depth > 0:
        spans.append((span_start, out_len))

    # 合并相邻/重叠区间，便于下游判断
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return "".join(out), merged


def overlaps(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    """[start, end) 是否与任一机密区间相交。"""
    return any(start < span_end and end > span_start for span_start, span_end in spans)
