"""分段与编号。

切分依据「段落或发言人切换」：
  1. 空行是段落边界 —— 跨空行必切（纪要的议题块天然按空行分开）；
  2. 同一段内，行首出现新发言人（代号变化）就切；
  3. 单块超过 1500 字时硬切：优先在 300 字窗口内找句末标点（。！？；）或换行，
     找不到才在正好 1500 字处切，保证「每段不超过 1500 字」是硬约束。

不变量（单测锁住）：
  - 每段 text == text[char_start:char_end]；
  - 段与段之间只隔着空白，不丢字、不重复；
  - 编号 P001、P002……连续。
"""

from __future__ import annotations

SENTENCE_ENDINGS = "。！？；\n"
SOFT_WINDOW = 300


def line_offsets(text: str) -> list[tuple[int, str]]:
    """返回 (行首偏移, 行内容)。"""
    rows: list[tuple[int, str]] = []
    pos = 0
    for line in text.split("\n"):
        rows.append((pos, line))
        pos += len(line) + 1
    return rows


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _split_long(text: str, start: int, end: int, limit: int) -> list[tuple[int, int]]:
    """把超过 limit 的区间切成若干 ≤ limit 的区间，句末优先。"""
    pieces: list[tuple[int, int]] = []
    cursor = start
    while end - cursor > limit:
        window_end = cursor + limit
        cut = -1
        for ch in SENTENCE_ENDINGS:
            pos = text.rfind(ch, cursor, window_end)
            if pos > cut:
                cut = pos
        if cut >= cursor + limit - SOFT_WINDOW:
            nxt = cut + 1
        else:
            nxt = window_end
        if nxt <= cursor:  # pragma: no cover - 防御：理论上不会发生
            nxt = window_end
        pieces.append((cursor, nxt))
        cursor = nxt
    pieces.append((cursor, end))
    return pieces


def segment_text(
    text: str,
    line_codes: dict[int, str] | None = None,
    limit: int = 1500,
) -> list[tuple[int, int]]:
    """返回分段的 [char_start, char_end) 列表（已去首尾空白）。"""
    line_codes = line_codes or {}
    rows = line_offsets(text)
    if not rows:
        return []

    # 第 1 步：按空行切段落块
    blocks: list[tuple[int, int]] = []  # [起始行号, 结束行号)
    index = 0
    total = len(rows)
    while index < total:
        if not rows[index][1].strip():
            index += 1
            continue
        begin = index
        while index < total and rows[index][1].strip():
            index += 1
        blocks.append((begin, index))

    # 第 2 步：块内按发言人切换切；第 3 步：超长硬切
    raw_ranges: list[tuple[int, int]] = []
    for begin, finish in blocks:
        chunk_start = rows[begin][0]
        chunk_end = rows[finish - 1][0] + len(rows[finish - 1][1])
        current_code = line_codes.get(begin)
        for line_no in range(begin + 1, finish):
            code = line_codes.get(line_no)
            if code is not None and code != current_code:
                raw_ranges.append((chunk_start, rows[line_no - 1][0] + len(rows[line_no - 1][1])))
                chunk_start = rows[line_no][0]
                chunk_end = rows[finish - 1][0] + len(rows[finish - 1][1])
                current_code = code
        raw_ranges.append((chunk_start, chunk_end))

    # 第 3 步：超长块硬切 + 全部去首尾空白
    ranges: list[tuple[int, int]] = []
    for start, end in raw_ranges:
        start, end = _trim(text, start, end)
        if start >= end:
            continue
        for piece_start, piece_end in _split_long(text, start, end, limit):
            piece_start, piece_end = _trim(text, piece_start, piece_end)
            if piece_start < piece_end:
                ranges.append((piece_start, piece_end))
    return ranges
