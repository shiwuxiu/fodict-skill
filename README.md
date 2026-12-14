# FoDict Skill (`dict.fo`)

> 佛学与汉语多语种辞典 Agent Skill —— 让 Claude Code、Codex、Antigravity、Cursor、OpenClaw 等 AI 助手一键调用 [dict.fo](https://dict.fo) 官网全部公开能力：292 部权威辞典、976 万+ 词条、AI 四语佛学百科、43,000+ 梵汉英词根与 48kHz 梵音发音。

## v2.1 / v2.0 全面升级亮点

伴随 [dict.fo](https://dict.fo) 底层性能大进化，进入毫秒级响应与全量辞书扩充，`fodict-skill` 完成彻底重构并与官网智能排序及五大分类全面同步：

- **智能权威加权 + 五大读者分类**：与官网共享同一套意图感知权威排序（中文佛学词优先《佛光》《丁福保》《法相》《三藏法数》，梵巴词优先 Monier-Williams / Apte / Edgerton / DPD，藏文优先张怡荪《藏汉大辞典》/ 东嘎 / Rangjung Yeshe，单字兼顾佛学与小学训诂），并支持 `--category buddhist|hanzi|sanskrit_pali|tibetan|foreign`（佛学 / 汉语 / 梵巴 / 藏学 / 外语）一键精准筛选。

- **词典规模跃升**：从初代 ~90 部 / ~50 万词条，全面扩展至 **292 部权威辞典 / 9,761,425 词条**，覆盖佛学大辞典、梵/巴/藏/日/英多语种工具书，以及《说文解字》《广韵》《康熙字典》《汉语大词典》《古代汉语词典》等古今汉语辞书。
- **AI 四语佛学百科精解**：接入 `4,973` 个核心佛学概念、`366` 组多义项、`49,750` 条别名，支持 **简体中文 / 繁体中文 / English / 日本語** 四语切换，附 `[n]` 原辞典溯源与学界分歧说明。
- **梵汉英词根库 + 48kHz 梵音发音**：内置 `43,486` 条梵文词形/词根正反查（支持 IAST、去变音拼写如 `prajna` 与中文反查如 `般若`），并可直接合成男女声 48kHz 梵音 WAV 音频。
- **藏文双向检索 + 单字音韵构形**：支持藏文 Unicode（`བྱང་ཆུབ`）与 Wylie 转写（`byang chub`）双通检索；查单字自动附带多来源注音、反切、部首、异体及权威原书扫描图链接。
- **标准 `SKILL.md` + 零依赖 CLI**：移除旧版 `fodict.skill` 与已下线接口，升级为通用开放 Skill 目录结构，自带零外部依赖的 `scripts/fodict.py`（自动并行请求、HTML/脏行清洗、空壳折叠与批量核校）。

## 目录结构

```text
fodict-skill/
├── SKILL.md            # 标准 Agent Skill 定义（通用多客户端）
├── scripts/
│   └── fodict.py       # 零外部依赖 Python 3 CLI（仅用标准库）
└── README.md
```

## 安装方法

### 方式一：通过 Git 克隆安装（推荐）

按你使用的 AI 客户端选择对应技能目录：

```bash
# Claude Code
git clone https://github.com/shiwuxiu/fodict-skill.git ~/.claude/skills/fodict

# Codex / 通用 Agent Skills 目录
git clone https://github.com/shiwuxiu/fodict-skill.git ~/.agents/skills/fodict

# Antigravity
git clone https://github.com/shiwuxiu/fodict-skill.git ~/.gemini/config/skills/fodict
```

### 方式二：直接作为命令行工具使用

仅需 Python 3.8+，无需安装任何第三方依赖包：

```bash
git clone https://github.com/shiwuxiu/fodict-skill.git
cd fodict-skill
python3 scripts/fodict.py lookup 般若
```

## 快速上手

### 在 AI 助手中直接提问

安装后直接向 AI 提问即可自动触发：

- “什么是般若？帮我对照佛光大辞典和丁福保的解释，并给出梵巴原语。”
- “查一下藏文 `བྱང་ཆུབ`（或 `byang chub`）在各词典里的释义。”
- “用英语和日语分别解释一下『缘起』，附来源出处。”
- “帮我查一下 `prajna` 相关的梵文词根，并生成一份 `prajñā` 的 48kHz 梵音读音文件。”
- “查一下『一』字在《说文解字》和《广韵》里的记录和辅助信息。”

### CLI 命令速查

```bash
# 综合查词（并行拉取百科精解 + 梵文词根 + 单字资料 + 多辞典释义）
python3 scripts/fodict.py lookup 涅槃

# 查四语佛学百科（展开全文、多义项、分歧与 [n] 来源摘录）
python3 scripts/fodict.py wiki 般若 --sources
python3 scripts/fodict.py wiki 般若 --lang en

# 多辞典深度考据（按五大分类、辞典名、语种、前缀、上下文筛选，或输出扫描原图链接）
python3 scripts/fodict.py dicts 般若 --category buddhist --top 6
python3 scripts/fodict.py dicts 一 --category hanzi --scans
python3 scripts/fodict.py dicts prajna --category sanskrit_pali
python3 scripts/fodict.py dicts 缘起 --dict 佛光 --max-chars 0
python3 scripts/fodict.py dicts 般若 --prefix --limit 5

# 梵汉英词根查询（IAST / 无变音 / 中文反查）
python3 scripts/fodict.py sanskrit prajna
python3 scripts/fodict.py sanskrit 般若 --core-only

# 48kHz 梵音发音合成（male / female）
python3 scripts/fodict.py tts "prajñā" --voice male -o prajna.wav

# 单字音韵/部首/异体资料
python3 scripts/fodict.py char 一 --all

# 实时词头建议与批量查词
python3 scripts/fodict.py suggest 阿弥
python3 scripts/fodict.py batch 般若 涅槃 缘起 真如

# 检查在线状态与当前词典规模
python3 scripts/fodict.py health
```

所有子命令均支持 `--json` 输出干净的结构化数据。

## 公开只读 API 速查

根地址：`https://dict.fo`（公开免费，无需认证或 API Key）

| 端点 | 功能 | 示例 |
| :--- | :--- | :--- |
| `GET /api/dictionaries/resolve` | 292 部辞典统一检索（智能权威排序，支持 `category` 五大分类、`per_dictionary_limit`、`prefix=true`、`context`） | `/api/dictionaries/resolve?q=般若&category=buddhist&per_dictionary_limit=3` |
| `GET /api/wiki/entry` | AI 四语佛学百科精解（含多义项、分歧与溯源） | `/api/wiki/entry?q=般若` |
| `GET /api/sanskrit/lookup` | 43,486 条梵汉英词根词形正反查 | `/api/sanskrit/lookup?q=prajna` |
| `GET /api/tts/sanskrit` | 48kHz 梵音 WAV 发音（`voice=male\|female`，限 120 字符） | `/api/tts/sanskrit?text=prajñā&voice=male` |
| `GET /api/dictionaries/characters` | 单字注音、部首、异体等辅助资料 | `/api/dictionaries/characters?q=一&offset=0` |
| `GET /api/terms/suggestions` | 实时词头联想补全（最多 8 条） | `/api/terms/suggestions?q=阿弥` |
| `GET /api/health` | 实时健康检查与词典规模 | `/api/health` |

> **v1.x 迁移提示**：旧版 `/api/terms/related/:name`、`/api/terms/reverse-links/:name`、`/api/dictionaries`、`/api/categories` 已下线；原 `/api/terms/search` 返回结构已切换为 `resolve` 对象格式，请统一迁移至 `/api/dictionaries/resolve` 与 `/api/wiki/entry`。

## 安全与隐私说明

- 本技能仅调用 `https://dict.fo` 公开只读接口，不包含任何凭据、私钥或敏感配置。
- 无需登录账号，不上传本地用户文件。

## 相关链接

- 在线查词：[https://dict.fo](https://dict.fo)
- 桌面与移动客户端（macOS / Windows / Android）：[https://dict.fo/install](https://dict.fo/install)

## 许可证

MIT License
