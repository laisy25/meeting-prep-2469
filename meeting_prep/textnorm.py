"""文本清洗：全角半角统一、连续重复语气词去除、多余空行合并。

规则全部是显式的、可单测的，不做隐式 NFKC（NFKC 会把「，。」一并降级成
ASCII 标点，中文纪要读起来会散架）。具体见 docs 与 README 的「清洗规则」表：

1. 换行统一：CRLF / CR -> LF。
2. 空白统一：U+3000 全角空格、制表符、不换行空格 -> 普通空格；行内连续空格压成一个。
3. 全角数字/字母/斜杠 -> 半角（０-９ Ａ-Ｚ ａ-ｚ ／ ＼）。
4. 中文之间的 ASCII 标点 , ; : ! ? -> 全角 ，；：！？（数字与英文之间不动，保住 3.5 / v1.2）。
5. 连续重复语气词整段删除：≥2 个语气词（可夹轻标点/空格）视为口水音，如「嗯嗯嗯」「啊、哦」；
   单个语气词保留（「嗯，我觉得」仍是正常口语）。
6. 口头禅重复只留一个：那个那个那个 / 然后然后 / 就是就是 -> 那个 / 然后 / 就是。
7. 标点收敛：重复标点压成一个；语气词删除后残留的孤立标点（行首「，」、行尾「、」）清掉。
8. 空行合并：连续 2 行以上空行压成 1 行；每行去首尾空白；整体去首尾空行。
"""

from __future__ import annotations

import re

from .errors import InvalidInput

MAX_TEXT_CHARS = 60_000

_CJK_RANGE = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"

# 全角 -> 半角：只处理数字、字母与两个斜杠
_FW_TO_ASCII: dict[str, str] = {chr(0xFF10 + i): str(i) for i in range(10)}
_FW_TO_ASCII.update({chr(0xFF21 + i): chr(ord("A") + i) for i in range(26)})
_FW_TO_ASCII.update({chr(0xFF41 + i): chr(ord("a") + i) for i in range(26)})
_FW_TO_ASCII["／"] = "/"
_FW_TO_ASCII["＼"] = "\\"

_ASCII_PUNCT_TO_CN = {",": "，", ";": "；", ":": "：", "!": "！", "?": "？"}
_PUNCT_AFTER_CJK = re.compile(rf"(?<=[{_CJK_RANGE}])([,;:!?])")

# 语气词与「口水音」：连续出现 2 次及以上即整段删除
_FILLERS = "嗯呃额唔唉啊哦噢呀哎嘿哈欸"
_LIGHT_SEP = r"[ \t，,、；;。.…]*"
_FILLER_RUN = re.compile(rf"[{_FILLERS}](?:{_LIGHT_SEP}[{_FILLERS}])+(?:{_LIGHT_SEP})?")

# 口头禅重复（同一词重复 2 次以上）：保留第一个
_STUTTER_WORDS = tuple(sorted(("那个", "这个", "然后", "就是", "所以说", "其实"), key=len, reverse=True))
_STUTTER_RUN = re.compile(
    "(?P<w>" + "|".join(_STUTTER_WORDS) + ")(?:[ \t，,、]*(?P=w)){1,}"
)


def normalize_newlines(raw: str) -> str:
    """CRLF / CR 统一成 LF（Windows 粘贴的纪要靠这一步）。"""
    return raw.replace("\r\n", "\n").replace("\r", "\n")


def normalize_width(text: str) -> str:
    """全角数字/字母/斜杠转半角，全角空格与制表符转普通空格。"""
    out = []
    for ch in text:
        if ch == "\u3000" or ch == "\t" or ch == "\u00a0":
            out.append(" ")
        elif ch in _FW_TO_ASCII:
            out.append(_FW_TO_ASCII[ch])
        else:
            out.append(ch)
    return "".join(out)


def normalize_punctuation(text: str) -> str:
    """中文语境里紧跟汉字的 ASCII 标点转全角；数字/英文之间的保持原样。"""
    return _PUNCT_AFTER_CJK.sub(lambda m: _ASCII_PUNCT_TO_CN[m.group(1)], text)


def strip_repeated_fillers(text: str) -> str:
    """删除连续重复的语气词；口头禅重复只留一个。"""
    text = _STUTTER_RUN.sub(lambda m: m.group("w"), text)
    return _FILLER_RUN.sub("", text)


def tidy_lines(text: str) -> str:
    """逐行去首尾空白、行内空白压缩、空行合并。"""
    lines = [ln.strip() for ln in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"[ ]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def tidy_punctuation(text: str) -> str:
    """收敛重复标点，并清掉语气词删除后残留的孤立标点。"""
    text = re.sub(r"([，。；：！？、])\1+", r"\1", text)
    text = re.sub(r"，+([。！？])", r"\1", text)
    text = re.sub(r"([。！？])，+", r"\1", text)
    text = re.sub(r"(?m)^[，。；：、!?]+", "", text)
    text = re.sub(r"(?m)[，、；：]+$", "", text)
    return text


def clean_text(raw: str) -> str:
    """完整清洗流程；空输入或清洗后无内容抛 InvalidInput（422）。"""
    if not isinstance(raw, str):
        raise InvalidInput("输入必须是文本字符串")
    if not raw.strip():
        raise InvalidInput("文本为空，请粘贴会议纪要或上传 .txt/.md/.docx 文件")

    text = normalize_newlines(raw)
    text = normalize_width(text)
    text = normalize_punctuation(text)
    text = strip_repeated_fillers(text)
    text = tidy_lines(text)
    text = tidy_punctuation(text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip("\n")

    if not text.strip():
        raise InvalidInput("清洗后没有可用文本（可能整段都是语气词或标记）")
    return text
