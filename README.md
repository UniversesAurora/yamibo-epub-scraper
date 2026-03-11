# Yamibo 小说爬虫和 EPUB 生成器

![Cover](cover.jpg)

> ⚠️ **声明**：本项目核心代码主要由 AI 生成，可能仍存在未知的问题，请根据实际需求酌情参考和使用。

自动爬取 Yamibo 论坛上的小说内容并生成 EPUB 电子书。

## 功能特性

- ✅ 自动登录 Yamibo 论坛
- ✅ 爬取指定作者在帖子中的所有内容
- ✅ 自动处理多页帖子
- ✅ 智能章节检测（支持中文和英文章节号）
- ✅ 自动下载并嵌入图片
- ✅ 保留原文格式（加粗、斜体、链接等）
- ✅ 自定义输出文件名和书名
- ✅ 支持从非首页开始爬取
- ✅ 保存 HTML 用于调试

## 安装依赖

```bash
pip install -r requirements.txt
```

```bash
python yamibo_novel_scraper.py <帖子URL> -u <用户名> -p <密码>
```

## 使用方法

### 基本用法

```bash
python yamibo_novel_scraper.py <帖子URL> -u <用户名> -p <密码>
```

### 命令行参数

| 参数 | 短选项 | 说明 | 必需 |
|------|--------|------|------|
| `url` | - | 帖子 URL | ✅ |
| `-u, --username` | - | 论坛用户名 | ✅ |
| `-p, --password` | - | 论坛密码 | ✅ |
| `-a, --author-id` | - | 作者用户 ID（默认：楼主 ID） | ❌ |
| `-o, --output` | - | 输出 EPUB 路径 | ❌ |
| `-t, --title` | - | EPUB 书名（默认：帖子标题） | ❌ |
| `-A, --author` | - | EPUB 作者字段（默认：楼主用户名） | ❌ |
| `--save-html` | - | 保存 HTML 到 `./html/` 目录（用于调试） | ❌ |

### 使用示例

#### 1. 爬取楼主发布的所有内容

```bash
python yamibo_novel_scraper.py "https://yamibo.com/thread-123456-1-1.html" \
  -u myusername -p mypassword
```

#### 2. 爬取指定作者的内容

```bash
python yamibo_novel_scraper.py "https://yamibo.com/thread-123456-1-1.html" \
  -u myusername -p mypassword -a 123456
```

#### 3. 自定义输出文件名和书名

```bash
python yamibo_novel_scraper.py "https://yamibo.com/thread-123456-1-1.html" \
  -u myusername -p mypassword \
  -t "我的小说" -A "作者名" \
  -o "my_novel.epub"
```

#### 4. 从非首页开始爬取

```bash
python yamibo_novel_scraper.py "https://yamibo.com/thread-123456-10-1.html" \
  -u myusername -p mypassword
```

#### 5. 保存 HTML 用于调试

```bash
python yamibo_novel_scraper.py "https://yamibo.com/thread-123456-1-1.html" \
  -u myusername -p mypassword --save-html
```

## 章节检测

程序会自动检测章节号，支持以下格式：

- 中文：`第X章`、`第X话`
- 英文：`Episode X`、`Chapter X`
- 带标题：`第X章 章节标题`

## 输出格式

生成的 EPUB 包含：

- 完整的章节结构
- 保留原文格式（加粗、斜体、链接等）
- 下载的图片（嵌入 EPUB）
- 目录导航
- 章节分隔符

## 注意事项

- 请确保你有权访问该内容
- 爬取间隔设置为 1 秒，避免对服务器造成压力
- 仅用于个人学习和阅读用途
- HTML 调试文件会保存到 `./html/` 目录（使用 `--save-html` 参数）

## 目录结构

```
.
├── yamibo_novel_scraper.py    # 主程序
├── requirements.txt           # 依赖列表
├── html/                      # HTML 调试文件（--save-html）
└── *.epub                     # 生成的 EPUB 文件
```

## 技术栈

- Python 3.x
- requests
- beautifulsoup4
- lxml
- ebooklib
