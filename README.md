# 会后纪要预处理（S5-OPS-030）

会员空间平台 · Stage v AI 辅助工具 · 运营辅助（方案、文案、会后总结）。
本单实现 `MeetingTextPreprocessor.run(text, meeting_meta) -> PreparedMeeting`：把粘贴文本或上传的
`.txt / .md / .docx` 纪要清洗、发言人代号化、分段编号、标注保密段，产出可直接入队的分段结果。
语音转写不在本单范围，只处理文本。

实测：**142 passed**（`evidence/tests.txt`，Python 3.14 / pytest 9.2 / FastAPI 0.141），
无需数据库、无需 Docker、无需外网。

## 快速开始

```bash
python -m pip install -r requirements.txt
python -m pytest                    # 142 passed
python scripts/smoke.py             # 三份虚构样本端到端打印
uvicorn meeting_prep.main:app --port 8080
```

```bash
curl -s localhost:8080/api/v1/meeting-notes/preprocess \
  -H 'content-type: application/json' \
  -d '{"text":"林致远：甲\n周可欣：乙\n林致远：丙\n周可欣：丁","meeting_meta":{"meeting_type":"regular"}}'
```

上传：

```bash
curl -s -F "file=@samples/sample_a_standard.md" \
     -F 'meeting_meta={"meeting_type":"regular","title":"范围对齐会"}' \
     localhost:8080/api/v1/meeting-notes/preprocess/upload
```

## 目录

```
meeting_prep/
  textnorm.py       清洗：换行/全角半角/语气词/空行/标点收敛
  speakers.py       两种行首格式识别、置信规则、全文代号化、restore_speakers()
  confidential.py   【不公开】区间扫描（含嵌套、未闭合、半角括号）
  segmenter.py      段落与发言人切换切分、1500 字硬上限、偏移不变量
  loader.py         .txt/.md/.docx 装载、2 MB 与 60000 字限额、编码回退
  models.py         pydantic 契约（MeetingMeta / Segment / PreparedMeeting）
  preprocessor.py   流水线主类 MeetingTextPreprocessor
  main.py           FastAPI 路由与 413/415/422 映射
samples/            三份虚构纪要（两种发言人格式 + 不公开标记 + 闭门会）
tests/              8 个用例文件，142 条用例
scripts/            smoke.py（演示）、collect_evidence.py（重生成证据）
evidence/           tests.txt、smoke.txt、openapi.json
```

## 清洗规则

| 规则 | 处理前 | 处理后 |
| --- | --- | --- |
| 换行统一 | `甲\r\n乙\r丙` | `甲\n乙\n丙` |
| 全角空格/制表符 | `全角　空格\t制表` | `全角 空格 制表` |
| 全角数字/字母/斜杠 | `１２３ ＡＢＣ ＳＯＰ／` | `123 ABC SOP/` |
| 中文之间的 ASCII 标点 | `你好,世界;开始:第一步` | `你好，世界；开始：第一步` |
| 数字/英文之间不动 | `v1.2, 3.5` | `v1.2, 3.5`（不误伤小数与版本号） |
| 连续重复语气词 | `嗯嗯嗯，我觉得` | `我觉得` |
| 夹轻标点的重复语气词 | `嗯、嗯、嗯，开始` | `开始` |
| 单个语气词保留 | `嗯，我觉得` | `嗯，我觉得` |
| 口头禅重复 | `然后然后然后我们` | `然后我们` |
| 行内多空格 | `今天   讨论` | `今天 讨论` |
| 多余空行 | 连续 3 行以上空行 | 压成 1 行空行 |
| 重复标点 | `真的。。。可以` | `真的。可以` |

不做隐式 NFKC：NFKC 会把 `，。；` 一起降级成 ASCII，中文纪要读起来会散架。

## 发言人识别与代号化

**支持两种行首格式**

| 格式 | 样例 | 说明 |
| --- | --- | --- |
| `发言人姓名：` | `林致远：各位好`、`林致远（主持人）：开始` | 全角/半角冒号均可，括号内职位会被保留 |
| `姓名 时间戳` | `周可欣 00:00:12 我先说`、`陈默 [00:01:05] 我补充` | 时间戳 `HH:MM`、`HH:MM:SS`，可带 `[]`/`【】` |

**零漏名优先（默认 `speaker_detection="always"`）**：凡是符合两种行首格式、且不是停用词或编号小标题的，
一律代号化。验收要求「分段文本不再出现发言人姓名」，宁可多标一个抬头，也不能让只出现一次的姓名漏出去。

**防误判靠结构规则，不靠减少代号化**：停用词表（`备注/议题/时间/地点/参会/记录/结论/下一步/…`）
挡住非人名词；`议题一：`、`第四项：` 这类编号小标题再按「结构前缀 + 结构后缀」排除
（`speakers.py` 的 `_STRUCTURAL_PREFIXES` / `_STRUCTURAL_SUFFIXES`）。

**可选 strict 模式**：`speaker_detection="strict"` 会再叠一层置信规则（行首 ≥2 次、全文提及 ≥2 次、
带职位、带时间戳、或声明在 `known_speakers` 白名单），只适合抬头非常干净的转写稿。

**代号化范围**：不只是行首。姓名在正文里被提到（`周可欣提到的表格导入`、`参会：林致远（产品）`）也一并替换，
所以分段文本与 `prepared_text` 零姓名。代号按首次出现顺序分配 `S1、S2……`，跨全篇唯一。

**映射去向**：`speaker_legend`（代号→姓名，含职位、别名、出现次数、首次偏移）与
`speaker_map`（姓名→代号）只进任务输入快照，由系统在入队前写入草稿的 `speaker_legend` 字段；
`to_model_payload()` 不含这两项。导出时 `restore_speakers(prepared_text, {code: name})` 还原真实姓名。

## 分段与编号

- 在**段落（空行）**或**发言人切换**处切分；同一发言人连续多行不切。
- 单段上限 **1500 字**：超长块优先在 300 字窗口内的句末标点（`。！？；`）或换行处切，找不到才在正好 1500 字处切。
- 编号 `P001、P002……` 连续，跨 999 段后自然进位 `P1000`。
- 每段记录 `char_start / char_end`（半开区间，基于 `prepared_text`），并保证
  `prepared_text[char_start:char_end] == text`、段间只隔空白、不丢字不重复。

## 保密标记

- `【不公开】……【/不公开】` 之间的内容：与之相交的分段 `confidential=true`、`confidential_reason="marker"`；
- 会议类型为 `闭门会`（兼容 `closed / closed-door / private`）时全部段落 `confidential=true`、`confidential_reason="closed_door"`；
- 标记本身从正文删除（不给模型「这段是密」的提示），只保留区间；
- 支持嵌套（按深度计）与半角写法 `[不公开]`；未闭合的标记记到文末（宁可多标，不可漏标）。

## 限额与错误码

| 条件 | 状态码 | 响应 |
| --- | --- | --- |
| 文本 > 60000 字 | 413 | `{"code":"payload_too_large","detail":"文本共 60001 字，超过单次 60000 字上限，请拆分后重试"}` |
| 上传文件 > 2 MB | 413 | `{"code":"payload_too_large","detail":"上传文件 2.00 MB，超过 2 MB 上限（2097152 字节）…"}` |
| 扩展名不是 .txt/.md/.docx | 415 | `{"code":"unsupported_media_type",...}` |
| 空文本 / 解码失败 / docx 损坏 | 422 | `{"code":"invalid_input",...}` |

60000 字按**原始输入**字符数计；2 MB 按上传字节数计（2 × 1024 × 1024）。编码先 UTF-8（含 BOM），失败回退 GB18030。

## 输出契约

| 字段 | 含义 |
| --- | --- |
| `segments[]` | `seg_id / text / char_start / char_end / char_count / confidential / confidential_reason / speakers` |
| `prepared_text` | 清洗 + 代号化 + 去标记后的全文，分段偏移的基准 |
| `speaker_map` | 姓名 → 代号 |
| `speaker_legend[]` | `code / name / role / aliases / first_char_start / header_count / occurrence_count` |
| `input_chars / output_chars` | 输入与输出字符数 |
| `confidential_segment_count / speaker_count / is_closed_door` | 统计与口径 |
| `to_model_payload()` | 只含 `meeting_id / meeting_type / segments(5 字段) / confidential_segment_count` |

## 验收对照

| 验收原文 | 用例 |
| --- | --- |
| 1. 处理后分段文本不再出现发言人姓名，只出现 S 代号 | `test_02_speakers.py`：`test_name_mentions_in_body_are_redacted`、`test_longest_name_replaced_first`、`test_07_samples.py`：`test_no_speaker_name_in_any_segment`、`test_no_speaker_name_in_prepared_text` |
| 2. 每段 ≤1500 字且编号连续 | `test_03_segment.py`：`test_segment_max_chars_is_hard_limit`、`test_numbering_is_continuous`、`test_numbering_beyond_999`、`test_segment_offsets_index_prepared_text` |
| 3. 【不公开】段 confidential=true，闭门会全部 true | `test_04_confidential.py`：`test_marker_region_is_confidential`、`test_closed_door_marks_every_segment`、`test_multiple_marker_regions`、`test07`：`test_sample_c_closed_door_all_confidential` |
| 4. >60000 字返回 413 | `test_05_limits.py`：`test_60001_chars_raises_413`、`test_06_api.py`：`test_preprocess_rejects_over_limit_with_413` |

## 数据与配置来源

| 数据/配置 | 来源 | 获取方式 |
| --- | --- | --- |
| 纪要正文 | 用户粘贴或上传的 .txt/.md/.docx | `PreprocessRequest.text` / multipart `file` |
| 会议类型、标题、发言人白名单、别名 | 上游「会议任务」工单（未就绪时用请求体直传） | `meeting_meta` 字段，无硬编码 |
| 停用词表、语气词表、清洗规则 | 本仓库 `textnorm.py` / `speakers.py` 常量 | 代码内显式常量，可单测 |
| 代号映射落库位置 | 任务输入快照（下游工单） | 本服务只返回 `speaker_legend`，由调度方写入草稿 |
| 运行配置 | 环境变量 `PORT`、`LOG_LEVEL`（uvicorn 标准变量） | 无密钥、无外部服务 |

## 对接点（与其它工单）

- 上游调度：调用 `/api/v1/meeting-notes/preprocess`，把 `speaker_legend` 写入草稿的 `speaker_legend` 字段，
  把 `to_model_payload()` 交给模型；导出时用 `restore_speakers()` 还原。
- 下游摘要工单：只消费 `segments`（含 `confidential` 标记），不要依赖具体代号含义。
- 语音转写不属本单：转写结果按文本传入即可，时间戳格式已兼容。

## 测试

```bash
python -m pytest                 # 142 passed
python -m pytest tests/test_04_confidential.py -v
python scripts/smoke.py
python scripts/collect_evidence.py   # 重生成 evidence/
```

用例覆盖：清洗 23 例、发言人 22 例、分段 16 例、保密 12 例、限额 14 例、HTTP 16 例、样本 22 例、不变量 17 例。

## 不含

语音转写与说话人分离、真实企业数据、GUI 编辑器、把代号表写进数据库（属调度方工单）、
多语言（当前中文标点规则）、PDF/图片纪要。全部样例为虚构数据，不含任何真实个人信息或客户名称。
