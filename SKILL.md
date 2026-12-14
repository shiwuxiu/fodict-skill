---
name: fodict
description: >-
  FoDict（dict.fo）佛学与汉语多语种辞典检索、AI 四语佛学百科、梵汉英词根库、48kHz 梵音发音与单字音韵构形工具。
  覆盖 292 部权威辞典与 976 万+ 词条（佛学大辞典、梵/巴/藏/日/英多语工具书、说文/广韵/康熙/汉语大词典等）。
  当用户询问佛教术语、佛学名相、梵文/巴利文/藏文词源或发音、对比多部辞典异说、查询古汉语与单字音韵字形，或需要批量核对佛学术语表时自动使用。
---

# FoDict 佛学与汉语辞典检索技能 (`dict.fo`)

本 Skill 通过 `https://dict.fo` 公开只读接口（免登录、免 API Key）为 AI Agent 提供与官网一致的一站式检索能力：

1. **AI 四语佛学百科精解**（`4,973` 核心概念 / `366` 多义项 / `49,750` 别名 / 简·繁·英·日四语，附 `[n]` 原辞典溯源与学界分歧）
2. **292 部权威辞典统一检索**（`976 万+` 词条，支持繁简通搜、藏文 Unicode 与 Wylie 双通、巴利/梵文/英文/日文检索，涵盖佛学大辞典、印度学/藏学工具书与古今汉语字词典）
3. **梵汉英词根词典**（`43,486` 条梵文词形/词根中英对照，支持 IAST 精确、去变音拼写与中文反查）
4. **48kHz 梵音发音合成**（实时生成高保真男女声 WAV 音频）
5. **单字辅助资料与原书扫描图**（拼音、反切、部首、异体与权威原书扫描页直链）

---

## 首选执行方式：零依赖脚本 `scripts/fodict.py`

优先使用本 Skill 自带的 `scripts/fodict.py`（仅依赖 Python 3 标准库，无需 `pip install`）。脚本自动处理 URL 编码、并发拉取、HTML/导航脏行清洗、纯页码空壳折叠与来源分组。

```bash
# 1. 综合查词（并行返回：AI 百科摘要 + 梵文词根 + 单字资料 + 多辞典聚合释义）
python3 scripts/fodict.py lookup 般若

# 2. 深度百科精解（展开全文、多义项、学界分歧与 [n] 来源摘录；支持 zh-Hans / zh-Hant / en / ja / all）
python3 scripts/fodict.py wiki 般若 --sources
python3 scripts/fodict.py wiki 般若 --lang en --sense 1

# 3. 逐辞典考据（支持官网 5 大分类、辞典名、语种、前缀、上下文筛选，或查看全文与扫描原图）
python3 scripts/fodict.py dicts 般若 --category buddhist --max-chars 0
python3 scripts/fodict.py dicts 一 --category hanzi --top 8
python3 scripts/fodict.py dicts prajna --category sanskrit_pali --top 10
python3 scripts/fodict.py dicts བྱང་ཆུབ --category tibetan --top 8
python3 scripts/fodict.py dicts 涅槃 --dict 佛光 --max-chars 0
python3 scripts/fodict.py dicts 般若 --prefix --limit 5
python3 scripts/fodict.py dicts 色 --context "色即是空"

# 4. 梵汉英词根正反查（支持 IAST、无变音拼写与中文反查）
python3 scripts/fodict.py sanskrit prajna
python3 scripts/fodict.py sanskrit 般若 --core-only

# 5. 合成 48kHz 梵音发音 WAV（支持 male / female，文本上限 120 字符）
python3 scripts/fodict.py tts "prajñā" --voice male -o prajna.wav

# 6. 单字多维辅助资料 + 扫描原图
python3 scripts/fodict.py char 一 --all
python3 scripts/fodict.py dicts 一 --scans --dict 说文

# 7. 词头联想与批量术语核校
python3 scripts/fodict.py suggest 阿弥
python3 scripts/fodict.py batch 般若 涅槃 缘起 真如 --lang zh-Hans

# 8. 检查站点实时状态与辞典规模
python3 scripts/fodict.py health
```

> 提示：所有子命令均支持 `--json` 输出结构化数据，便于二次整理与脚本联动。

---

## 研究分级查词策略

根据用户问题的深度，自动选择对应层级（避免简单问询刷屏，也避免深度考据漏源）：

| 层级 | 适用场景 | 推荐命令 | 输出重点 |
| :--- | :--- | :--- | :--- |
| **L1 快速释义** | “什么是 XX”“解释一下 XX” | `lookup <词>` | 给出核心定义、梵巴原语、2–3 部代表辞典出处与网页直达链接 |
| **L2 深度考据** | 比较各家辞典异同、查多义项与学界分歧、带经文语境查词 | `wiki <词> --sources` + `dicts <词> --category buddhist --limit 10 --max-chars 0`（可配 `--context` / `--dict`） | 完整呈现多义项、诸典分歧与各辞典原始释义，保留完整出处 |
| **L3 梵巴藏词源与读音** | 查梵文/巴利文/藏文词根、跨语对照或生成梵音朗读 | `sanskrit <词>` + `dicts <词> --category sanskrit_pali,tibetan` + 按需 `tts` | 给出 IAST / 巴利 / 藏文 Wylie 或 Unicode 对应、词根义与音频文件路径 |
| **L4 单字音韵与原图** | 查汉字部首、切韵音系、说文解字、康熙字典与原书图版 | `char <字> --all` + `dicts <字> --category hanzi --scans` | 分来源列出注音、字形、异体与权威原图直链，不跨源混拼字段 |
| **L5 批量术语核校** | 论文、译稿、讲义术语表批量查证 | `batch <词1> <词2> ...` 或 `batch -f terms.txt` | 输出术语对照表，标注百科覆盖、梵巴原语与主要辞典依据 |

---

## 学术纪律与输出规范

执行检索与回答用户时，必须遵守以下五条硬原则：

1. **严格区分「原辞典原文」与「AI 百科整理」**：
   - AI 佛学百科明确标注「AI 整理，仅供参考（附来源溯源）」，不可冒充原典或原辞典正文。
   - 严禁把大模型自身记忆或推测包装成某部辞典的释义。
2. **保留出处与分歧，不静默裁决**：
   - 引用释义必须写明 `source_dict`（如《佛光大辞典》《丁福保佛学大辞典》《法相辞典》《说文解字》）。
   - 同一词条存在多义项或宗派/学界分歧时，如实并列呈现。
3. **正确处理特殊条目**：
   - 遇到 `@@@LINK=` 跳转词条时，严禁将跳转标记直接展示为释义；应使用 `--follow-links` 或二次检索目标词头并保留跳转关系。
   - 仅含页码索引或无正文词头不可硬编解释；含扫描原图时可提供公网原图链接（原图不是 OCR 文本）。
4. **保持原词与多语精度**：
   - 保留用户原始查询词；繁简通搜、异体或别名命中时（如 `观自在` → `观世音菩萨`），如实注明命中形式。
   - 未命中时诚实报告，并用 `suggest` 或 `--prefix` 提供候选词头。
5. **明确能力边界**：
   - FoDict 是辞典工具书证据来源，不能单独替代大藏经（如 CBETA）原典全文校勘。
   - 严禁依赖已下线的旧版端点（`/api/terms/related`、`/api/terms/reverse-links`、`/api/dictionaries`、`/api/categories` 均已移除）。

### 推荐回答结构

```markdown
## <术语>（<梵/巴/藏原语，如有>）

**核心释义**（若命中 AI 佛学百科，注明「AI 整理，附溯源」）
> 简洁概括核心义理；若有多义项则分条列明。

**权威辞典原文摘录**
- **《辞典 A》**：……
- **《辞典 B》**：……

**梵文词根 / 单字资料 / 诸典分歧**（按需补充）

**相关术语与延伸阅读**
- 相关：……
- 官网直达：https://dict.fo/?q=<术语>
```

---

## 无 Python 环境的 `curl` 速查（纯公开只读端点）

如当前环境不可用 Python 3，可直接调用以下公网只读接口（务必对非 ASCII 查询词做 URL 编码）：

```bash
# 多辞典统一检索（支持 category=buddhist|hanzi|sanskrit_pali|tibetan|foreign、per_dictionary_limit=1..100、prefix=true、context=...）
curl -sG 'https://dict.fo/api/dictionaries/resolve' --data-urlencode 'q=般若' --data 'category=buddhist' --data 'per_dictionary_limit=3'

# AI 四语佛学百科精解
curl -sG 'https://dict.fo/api/wiki/entry' --data-urlencode 'q=般若'

# 梵汉英词根词典（支持 IAST、去变音、中文反查）
curl -sG 'https://dict.fo/api/sanskrit/lookup' --data-urlencode 'q=prajna'

# 48kHz 梵音发音（保存为 WAV，voice 可选 male 或 female）
curl -sG 'https://dict.fo/api/tts/sanskrit' --data-urlencode 'text=prajñā' --data 'voice=male' -o prajna.wav

# 单字辅助资料
curl -sG 'https://dict.fo/api/dictionaries/characters' --data-urlencode 'q=一' --data 'offset=0'

# 实时词头联想（最多 8 条）
curl -sG 'https://dict.fo/api/terms/suggestions' --data-urlencode 'q=阿弥'

# 站点健康与词典规模
curl -s 'https://dict.fo/api/health'
```
