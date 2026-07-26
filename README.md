# Audio to Markdown Skills

一组用于把音频转换成可读 Markdown 文档的 Codex Skills。它先用本地 FFmpeg 和 Whisper 生成、校订转写稿，再把稿件整理成保留原意、结构清楚并带中文标题序号的最终文档。

## 包含的 Skills

| Skill | 作用 |
|---|---|
| `content-to-document` | 极简入口，依次调用下面两个 Skill |
| `transcribe-media` | 使用本地 FFmpeg 和 Whisper 转写音频，并把识别结果修正到可以阅读 |
| `organize-transcript-document` | 删除无关内容，保留全部主题信息，修正病句并整理成正式 Markdown |

处理流程：

```text
音频
  → transcribe-media
  → 第一遍可读转写稿
  → organize-transcript-document
  → 最终 Markdown 文档
```

## 环境要求

- Codex 或其他支持 `SKILL.md` 的 Agent 环境
- FFmpeg 与 FFprobe
- Python 3.10 或兼容版本
- [OpenAI Whisper](https://github.com/openai/whisper)
- PyTorch
- 可选：支持 CUDA 的 NVIDIA 显卡。没有 CUDA 时可以使用 CPU，但长音频会明显变慢

在 Windows PowerShell 中可以先检查工具：

```powershell
where.exe ffmpeg
where.exe ffprobe
where.exe python
ffmpeg -version
python --version
```

## 安装

克隆仓库：

```powershell
git clone https://github.com/cx-qk/audio-to-markdown-skills.git
cd audio-to-markdown-skills
```

这些 Skill 已放在项目的 `.agents/skills` 目录中。在支持项目级 Skills 的 Agent 中打开仓库即可使用；也可以把需要的 Skill 文件夹复制到其他项目的 `.agents/skills` 中。

## 使用入口 Skill

把音频放入本地 `source` 目录，然后调用：

```text
$content-to-document 处理 source\example.mp3
```

入口 Skill 本身不重复实现处理逻辑，只按顺序调用：

1. `$transcribe-media`
2. `$organize-transcript-document`

两个阶段也可以分别调用。

## 单独转写音频

```text
$transcribe-media 把 source\example.mp3 转换成可读的 Markdown 转写稿
```

默认产物：

```text
transcripts/example.raw.md  # Whisper 原始转写
transcripts/example.md      # 第一遍可读稿
```

第一遍校订只修复标点、明显识别错误、病句和意外重复，不做摘要或文章化改写。无法可靠确认的内容不会被擅自补写，也不会插入“听不清”等标记。

## 单独整理稿件

`organize-transcript-document` 不依赖 Whisper，也可以接收其他来源的文本稿：

```text
$organize-transcript-document 整理 transcripts\example.md
```

默认产物：

```text
documents/example-整理版.md
```

整理阶段会：

- 保留与核心话题相关的全部观点、方法、案例、数字和限制条件
- 删除无关的自我介绍、寒暄、活动通知、机械重复和无法恢复的乱码
- 修正明显错词和不通顺表达，但不增加新观点，不摘要，不重新创作
- 根据内容变化划分章节，并使用中文正式标题序号

标题格式：

```markdown
# 全文标题

## 一、大标题

### （一）一级子标题

#### 1. 二级子标题

##### （1）三级子标题
```

全文标题不编号；进入新的上级标题后，下级序号重新开始。

## 项目结构

```text
.agents/
└── skills/
    ├── content-to-document/
    ├── transcribe-media/
    └── organize-transcript-document/
```

以下目录用于本地素材和生成结果，已被 `.gitignore` 排除，不会提交到仓库：

```text
source/
transcripts/
documents/
.transcription-work/
```

## 隐私说明

音频、原始转写和整理后的文章可能包含私人或业务信息。提交代码前请再次运行 `git status`，确认这些文件没有进入暂存区。

## License

[MIT](LICENSE)
