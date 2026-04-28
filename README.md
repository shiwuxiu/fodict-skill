# fodict - 佛教辞典智能检索 Skill

> Claude Code 专用佛教术语检索技能，一键查询近百部佛学辞典。

## 功能特性

- 🔍 **繁简通搜** - 输入简体自动匹配繁体，无需手动转换
- 🔄 **智能跳转** - 自动解析 `@@@LINK=` 跳转词条，直达目标内容
- 📚 **多辞典聚合** - 同一术语聚合展示不同辞典的解释
- 🔗 **相关推荐** - 自动推荐相关词条和反向链接
- 🎯 **多种匹配** - 精确匹配、前缀匹配、模糊匹配、全文搜索

## 数据来源

**阿弥陀佛大辞典数据库**
- 词条总数：约50万条
- 收录辞典：近百部佛学辞典

主要辞典包括：
- 佛光大辞典增订版
- 丁福保佛学大辞典
- 中华佛教百科全书
- 阿含辞典（庄春江）
- 法相辞典（朱芾煌）
- 禅宗大词典
- 宗教大辞典
- 佛源语词词典
- 三藏法数
- 閱藏知津
- 瑜伽师地论
- 大智度论
- 等90+部辞典

## API端点

公开API地址：`https://dict.fo/api`

| 端点 | 功能 |
|------|------|
| `/api/terms/search` | 搜索词条（繁简通搜） |
| `/api/terms/suggestions` | 搜索建议（自动补全） |
| `/api/terms/by-name/:name` | 精确名称查询 |
| `/api/terms/related/:name` | 相关词条 |
| `/api/terms/reverse-links/:name` | 反向链接 |
| `/api/dictionaries` | 辞典列表 |
| `/api/categories` | 分类列表 |

## 安装方法

### 方法一：直接安装

```bash
# 克隆仓库
git clone https://github.com/shiwuxiu/fodict-skill.git ~/.claude/skills/fodict
```

### 方法二：手动安装

将 `fodict.skill` 文件复制到：
- macOS/Linux: `~/.claude/skills/fodict/`
- Windows: `C:\Users\<用户名>\.claude\skills\fodict\`

## 使用方法

### 在 Claude Code 中使用

直接询问佛教术语即可自动触发：

```
用户: 什么是涅槃？
Claude: [自动调用fodict查询并返回结果]
```

### 触发关键词

- "什么是XXX" / "解释一下XXX"
- "XXX在佛教中指什么"
- "佛教术语解释"
- "佛学名词定义"
- "查佛教词汇"

### API 直接调用

```bash
# 搜索词条
curl -s "https://dict.fo/api/terms/search?query=涅槃&limit=10"

# 精确查询
curl -s "https://dict.fo/api/terms/by-name/般若"

# 搜索建议
curl -s "https://dict.fo/api/terms/suggestions?q=阿弥"

# 获取辞典列表
curl -s "https://dict.fo/api/dictionaries"
```

## 输出示例

```
## 涅槃

【梵文】 nirvāna  【巴利文】 nibbāna

┌─────────────────────────────────────┐
│ 出处：宗教大辞典                      │
├─────────────────────────────────────┤
│ 涅槃，梵文Nirvana的音译，旧译「泥日」│
│ 「泥洹」等，意译「灭」「灭度」「寂灭」│
│ 「无为」等。佛教全部修习所要达到的   │
│ 最高理想...                          │
└─────────────────────────────────────┘

→ 相关：般若、解脱、菩提、如来
```

## 一键查询脚本

```bash
# 添加到 ~/.bashrc 或 ~/.zshrc
fodict() {
  local term="$1"
  curl -s "https://dict.fo/api/terms/search?query=${term}&limit=5" \
    | jq -r '.[] | "## \(.term)\n出处：综合辞典\n\(.preview[:200])\n"'
}

# 使用
fodict 涅槃
```

## 搜索参数

```
/api/terms/search?
  query=搜索词      # 关键词（简繁通用）
  limit=10          # 返回数量（默认100）
  offset=0          # 分页偏移
  category=佛教     # 分类过滤（可选）
  mode=hybrid       # 搜索模式（默认）
```

**匹配类型**：
- `exact` - 精确匹配（最高优先级）
- `prefix` - 前缀匹配
- `fts` - 全文搜索
- `fuzzy` - 模糊匹配
- `contains` - 包含匹配

## 技术细节

- API后端自动进行简繁转换（使用 OpenCC）
- 跳转词条格式：`@@@LINK=目标词条`
- HTML内容需清理提取纯文本
- 词条名称可能有前导空格，精确匹配需注意

## 安全说明

- 本技能仅使用公开API，无敏感信息
- API地址：`https://dict.fo/api`（公开网站）
- 无需认证，无密码泄露风险

## 许可证

MIT License

## 相关链接

- [dict.fo 网站](https://dict.fo)
- [Claude Code](https://github.com/anthropics/claude-code)