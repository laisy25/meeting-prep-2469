"""发言人识别与代号化。

支持两种行首格式：
  A. 「发言人姓名：」或「姓名（职位）：」            —— 例：林致远：各位好
  B. 「姓名 时间戳」                                —— 例：周可欣 00:00:12 我先说

识别之后做三件事：
  1. 按首次出现顺序发代号 S1、S2……（跨整篇唯一）；
  2. 把正文里**所有**出现过的姓名替换成代号（不只是行首），保证分段文本零姓名；
  3. 代号映射单独进 speaker_legend，不进模型载荷，导出时用 restore_speakers() 还原。

为了不把「议题：」「备注：」当成发言人，加了两道闸：
  - 停用词表（结构小标题一律不当姓名）；
  - 置信规则：仅在「出现 ≥2 次」「声明在白名单」「带（职位）」「带时间戳」时才算发言人。
    一次性的「XX：」多半是小标题，只保留原文，不代号化。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_CJK = r"\u4e00-\u9fff"
_NAME_CJK = rf"[{_CJK}·]{{2,4}}"
_NAME_LATIN = r"[A-Za-z][A-Za-z.\-]{1,19}"
_NAME = rf"(?P<name>{_NAME_LATIN}|{_NAME_CJK})"
_ROLE = r"(?:[（(](?P<role>[^（）()\n]{1,20})[）)])?"

_HEADER_TIMESTAMP = re.compile(rf"^{_NAME}[ \t]+(?P<ts>\[?\d{{1,2}}:\d{{2}}(?::\d{{2}})?\]?)[ \t]*[：:]?[ \t]*")
_HEADER_COLON = re.compile(rf"^{_NAME}{_ROLE}[ \t]*[：:][ \t]*")

# 结构小标题 / 常见非人名列：不作为发言人（大小写不敏感匹配拉丁词）
_STOPWORDS = frozenset(
    {
        "备注", "说明", "注", "提示", "结论", "决定", "决议", "议题", "主题", "时间", "地点",
        "参会", "参会人", "列席", "会议", "记录", "记录人", "主持", "主持人", "议程", "摘要",
        "总结", "下一步", "问题", "建议", "背景", "目标", "范围", "交付", "验收", "预算",
        "报价", "依赖", "附录", "参考", "注意", "事项", "行动", "待办", "风险", "日期",
        "标题", "目录", "正文", "内容", "附件", "手工", "补充", "会议主题", "会议时间",
        "会议地点", "会议类型", "参会人员", "会议记录", "note", "notes", "agenda", "action",
        "item", "items", "summary", "todo", "attendees", "date", "time", "location", "owner",
    }
)

# 以这些词开头的「XX一：」「第X项：」是编号小标题，不是人
_STRUCTURAL_PREFIXES = (
    "议题", "主题", "时间", "地点", "参会", "列席", "会议", "记录", "主持", "议程", "摘要",
    "总结", "下一", "问题", "建议", "背景", "目标", "范围", "交付", "验收", "预算", "报价",
    "依赖", "附录", "参考", "注意", "事项", "行动", "待办", "风险", "日期", "标题", "目录",
    "正文", "内容", "附件", "补充", "备注", "说明", "结论", "决定", "决议", "提示", "第",
)
# 以这些字结尾的多半是编号/条目，不是人（数字留给人名，如「陈一」）
_STRUCTURAL_SUFFIXES = "项条点步议题型章节号卷列表单"

# 代号必须能被单独识别：S1 不能被 S10、S1a 命中
CODE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])S\d+(?![0-9])")


@dataclass(frozen=True)
class Header:
    """一行行首的发言人标记。"""

    name: str
    role: str | None
    kind: str  # "colon" | "timestamp"
    name_start: int
    name_end: int


@dataclass
class SpeakerTable:
    """识别结果集合。"""

    name_to_code: dict[str, str] = field(default_factory=dict)
    code_to_entry: dict[str, dict] = field(default_factory=dict)
    alias_to_code: dict[str, str] = field(default_factory=dict)
    line_codes: dict[int, str] = field(default_factory=dict)
    header_occurrences: dict[str, int] = field(default_factory=dict)

    @property
    def all_names(self) -> list[str]:
        """所有需要脱敏的字符串（姓名 + 别名），长串优先，避免短名截断长名。"""
        names = set(self.name_to_code) | set(self.alias_to_code)
        return sorted(names, key=len, reverse=True)

    def code_for(self, token: str) -> str | None:
        return self.name_to_code.get(token) or self.alias_to_code.get(token)


def parse_header(line: str) -> Header | None:
    """识别一行行首的发言人标记；不是发言人返回 None。"""
    if not line or not line.strip():
        return None
    stripped = line.lstrip()
    lead = len(line) - len(stripped)
    if not stripped:
        return None

    m = _HEADER_TIMESTAMP.match(stripped)
    if m:
        name = m.group("name").strip()
        if _is_name(name):
            return Header(name, None, "timestamp", lead + m.start("name"), lead + m.end("name"))

    m = _HEADER_COLON.match(stripped)
    if m:
        name = m.group("name").strip()
        role = (m.group("role") or "").strip() or None
        if _is_name(name):
            return Header(name, role, "colon", lead + m.start("name"), lead + m.end("name"))
    return None


def _is_name(name: str) -> bool:
    if not name or len(name) < 2:
        return False
    if name.lower() in _STOPWORDS:
        return False
    if name.endswith("：") or name.endswith(":"):
        return False
    if name.startswith(_STRUCTURAL_PREFIXES):
        return False
    if name[-1] in _STRUCTURAL_SUFFIXES:
        return False
    if not any(ch.isalpha() for ch in name):
        return False
    return True


def build_speaker_table(
    lines: list[str],
    known_speakers: list[str] | None = None,
    aliases: dict[str, str] | None = None,
    detection: str = "always",
) -> SpeakerTable:
    """识别发言人并发表代号。

    detection="always"（默认）：凡是符合两种行首格式、且不是停用词/编号小标题的，
    一律代号化。验收 1 要求「分段文本不再出现发言人姓名」，宁可多标一个抬头，
    也不能让只出现一次的姓名漏出去。

    detection="strict"：再叠一层置信规则（行首 ≥2 次、全文提及 ≥2 次、带职位、
    带时间戳或声明在白名单），只适合确认「抬头上限可靠」的转写稿。
    """
    known = {n.strip() for n in (known_speakers or []) if n.strip()}
    aliases = {k.strip(): v.strip() for k, v in (aliases or {}).items() if k.strip() and v.strip()}
    for canonical in list(known):
        for alias, target in aliases.items():
            if target == canonical:
                known.add(alias)

    candidates: dict[str, dict] = {}
    for index, line in enumerate(lines):
        header = parse_header(line)
        if header is None:
            continue
        info = candidates.setdefault(
            header.name,
            {"count": 0, "role": None, "kind": header.kind, "first_line": index, "mentions": 0},
        )
        info["count"] += 1
        info["kind"] = header.kind
        if header.role and not info["role"]:
            info["role"] = header.role

    # 全文提及次数：strict 模式下用来判断「一次抬头、正文反复点名」的人
    joined = "\n".join(lines)
    for name, info in candidates.items():
        info["mentions"] = len(re.findall(re.escape(name), joined))

    def canonical_of(name: str) -> str:
        return aliases.get(name, name)

    strict = detection == "strict"
    accepted: set[str] = set()
    for name, info in candidates.items():
        canon = canonical_of(name)
        if not strict:
            accepted.add(name)
        elif (
            info["count"] >= 2
            or info["mentions"] >= 2
            or canon in known
            or name in known
            or info["role"] is not None
            or info["kind"] == "timestamp"
        ):
            accepted.add(name)

    # 同一个人只算一个代号：把同一 canonical 的所有写法（含只出现一次的别名）都并进来，
    # 否则「林总」进了表、「林致远」这一处漏脱敏。
    accepted_canon = {canonical_of(name) for name in accepted}
    for name in candidates:
        if canonical_of(name) in accepted_canon:
            accepted.add(name)

    groups: dict[str, list[str]] = {}
    for name in accepted:
        groups.setdefault(canonical_of(name), []).append(name)

    # 按该人首次出现顺序发代号
    ordered = sorted(groups.items(), key=lambda kv: min(candidates[n]["first_line"] for n in kv[1]))

    table = SpeakerTable()
    for index, (canon, members) in enumerate(ordered, start=1):
        code = f"S{index}"
        table.name_to_code[canon] = code
        for member in members:
            if member != canon:
                table.alias_to_code[member] = code
        roles = [candidates[n]["role"] for n in members if candidates[n]["role"]]
        table.code_to_entry[code] = {
            "code": code,
            "name": canon,
            "role": roles[0] if roles else None,
            "aliases": sorted(m for m in members if m != canon),
            "first_line": min(candidates[n]["first_line"] for n in members),
            "header_count": sum(candidates[n]["count"] for n in members),
            "occurrence_count": 0,
        }

    # 行级代号：仅记录「该行是发言人抬头且该发言人已进表」
    for index, line in enumerate(lines):
        header = parse_header(line)
        if header is None:
            continue
        code = table.code_for(header.name)
        if code:
            table.line_codes[index] = code

    return table


def code_names(lines: list[str], table: SpeakerTable) -> tuple[list[str], dict[str, int]]:
    """把正文中所有出现过的姓名/别名替换成代号，返回新行与各代号出现次数。"""
    if not table.all_names:
        return list(lines), {}

    pattern = re.compile("|".join(re.escape(n) for n in table.all_names))
    occurrences: dict[str, int] = {code: 0 for code in table.code_to_entry}

    def _repl(match: re.Match[str]) -> str:
        code = table.code_for(match.group(0))
        if code is None:  # pragma: no cover - 正则只由表内名字构造
            return match.group(0)
        occurrences[code] = occurrences.get(code, 0) + 1
        return code

    coded = [pattern.sub(_repl, line) for line in lines]
    for code, count in occurrences.items():
        table.code_to_entry[code]["occurrence_count"] = count
    return coded, occurrences


def restore_speakers(text: str, code_to_name: dict[str, str]) -> str:
    """导出时把代号还原成姓名（复核稿/正式纪要）。"""

    def _repl(match: re.Match[str]) -> str:
        return code_to_name.get(match.group(0), match.group(0))

    return CODE_PATTERN.sub(_repl, text)


def codes_in_text(text: str) -> list[str]:
    """一段文本里出现了哪些代号（按首次出现去重排序）。"""
    seen: list[str] = []
    for match in CODE_PATTERN.finditer(text):
        code = match.group(0)
        if code not in seen:
            seen.append(code)
    return seen
