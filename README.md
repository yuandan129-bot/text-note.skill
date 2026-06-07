# 元旦便签 · Text to Image Skill

> 一键将纯文本转为精美长图 —— 结构化排版 + 表格 + 金句 + 可选小黑猫插图。

[![Version](https://img.shields.io/badge/version-1.0.0-blue)](CHANGELOG.md)

## 效果

输入一段文字，自动生成排版精美的 JPG 长图：

- 标题 / 正文 / 金句 / 分点列表 / 表格 自动识别与排版
- MiSans 多字重字体体系
- 两端对齐 + 孤字控制 + 避头标点
- 页头（阅读时长 + 日期）+ 页尾（品牌水印）
- 可选：豆包 Seedream 生成小黑猫手绘插图

## 快速开始

```bash
# 1. 克隆
git clone https://github.com/yuandan129-bot/text-note.skill.git
cd text-note.skill

# 2. 安装依赖
pip3 install -r note_skill/requirements.txt

# 3. 下载字体
bash note_skill/setup_fonts.sh

# 4. （可选）配置插图 API
cp note_skill/config.example.json note_skill/config.json
# 编辑 config.json 填入你的火山方舟 API Key

# 5. 在 Claude Code 中使用
# 将 .claude/skills/note.md 放入你的技能目录
# 然后输入 /便签 <文本内容>
```

## 使用方式

```
/便签 今天读了一本书，书里说...
```

Claude 自动完成文本分析、结构化排版、图片渲染，输出 JPG 长图。

### 带表格

直接在文本中粘贴表格数据，Skill 自动识别并渲染为带边框的表格。

### 带插图

```
/便签 配2张图 <文本内容>
```

自动调用豆包 Seedream 4.0 生成小黑猫手绘插图并嵌入。每张约 0.12 元。

## 目录结构

```
.
├── .claude/skills/note.md        # Claude Code Skill 定义
├── note_skill/
│   ├── main.py                    # 核心渲染引擎
│   ├── requirements.txt           # Python 依赖
│   ├── setup_fonts.sh             # 字体下载脚本
│   ├── config.example.json        # API 配置模板
│   ├── 头像.png                   # 品牌素材
│   └── references/                # 插图风格参考
│       ├── style-dna.md
│       ├── xiaohei-ip.md
│       └── ...
└── 文字转图片分享-Skill-产品需求文档.md  # PRD
```

## 技术栈

- **排版引擎**：Python + Pillow
- **字体**：MiSans（开源，可免费商用）
- **插图**：豆包 Seedream 4.0（可选）
- **运行环境**：Claude Code / 命令行

## 许可证

MIT License
