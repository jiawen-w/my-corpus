# my-corpus · 个人全平台创作资产归档与去重工具

把散落在**豆瓣书评、知乎回答/专栏、微信公众号**里的个人历史文字一键拉回本地，自动过滤纯网址合集与空草稿，通过 10 字切片（Shingle）算法做**跨平台与内部去重**，输出可直接喂给 RAG、个人知识库或 [jiawen-w/my-books](https://github.com/jiawen-w/my-books) 的干净语料。

## 核心能力

- **多平台同步**：
  - `douban`：礼貌间隔抓取个人豆瓣公开书评（支持断点续传，遇到验证/限流立即停机存盘）
  - `zhihu`：对接知乎官方 `zhihu-cli` 拉取本人回答与专栏文章，自动过滤「网站推荐合集」类水文
  - `wechat`：对接微信公众平台官方接口（`freepublish` / `material` / `draft`），严格从环境变量读凭证
- **跨平台 + 内部去重（`dedup`）**：
  - 结合「标准化标题匹配」与「正文 10 字切片重合度」，自动识别一稿多发（如公众号 ↔ 豆瓣 ↔ 知乎）与平台内部重复草稿
  - 生成透明的去重审计报告 `dedup_removed.md`，方便人工复核
- **零配置接入 `my-books`**：输出标准 UTF-8 JSON 数组（`title` / `date` / `url` / `text`）与完整 Markdown 索引。

## 快速开始

```bash
git clone https://github.com/jiawen-w/my-corpus.git
cd my-corpus
python3 -m pip install -r requirements.txt
```

### 1. 抓取个人内容

```bash
# 抓取豆瓣书评（替换为你的豆瓣数字 ID）
python3 -m my_corpus douban --user-id 64339509 --out ./data

# 抓取知乎本人回答与专栏（需已登录官方 zhihu-cli）
python3 -m my_corpus zhihu --out ./data

# 抓取个人公众号（通过环境变量传入凭证，切勿写入代码）
export WX_APPID="your_appid"
export WX_APPSECRET="your_appsecret"
python3 -m my_corpus wechat --out ./data
```

### 2. 全平台交叉去重与统计

```bash
# 对 ./data 下的 douban_reviews.json / zhihu_creations.json / wechat_articles.json 做全量去重
python3 -m my_corpus dedup --dir ./data

# 查看去重后的语料总篇数与总字数
python3 -m my_corpus stats --dir ./data
```

### 3. 运行内置测试

```bash
python3 -m unittest discover -s tests -v
```

## 安全与合规声明

- 本工具仅用于归档**你本人拥有版权的个人创作内容**。
- 所有密钥均通过环境变量读取，不落盘、不打印；遇到目标平台限流、登录墙或验证页时立即停止并保留已抓取进度。

## License

MIT
