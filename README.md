# paper-deep-read — 科研论文三遍精读与实验拆解助手

> **在线交互演示官网**：[https://doz1324.github.io/paper-deep-read-skill/](https://doz1324.github.io/paper-deep-read-skill/) · **SkillPay 买断商品页（¥19.90）**：[前往 SkillPay](https://skillpay.alipay.com/shelf/product?productId=P0806000216849871&merchantId=2088042780076770) · **创作者公开货架**：[Doz 的科研与效率 Skill 货架](https://skillpay.alipay.com/public/doz-skills)

一个遵循 [Agent Skills](https://agentskills.io) 开放标准的纯 Markdown 技能包，把 **Keshav 三遍法**、**严格抗幻觉事实边界**、**物理与电学双链路原理拆解**、**防遗忘问答锚点与复述纠错**、**跨会话交接卡** 以及 **阶段三虚拟复现与异常排查** 融合成一套即开即用的科研论文领读工作流。

适配 **Antigravity**、**Claude Code**、**Cursor**、**Codex CLI** 等支持 `SKILL.md` 的 AI 编程与研究助手，所有笔记输出均适配 **Notion** 直接粘贴（兼容 Obsidian 与通用 Markdown）。

---

## 核心特色

1. **三阶段节奏控制（绝不一口气灌水）**
   - **阶段一（鸟瞰与取舍，整轮 ≤ 400 字）**：先汇报可读资料边界，再用极简字段给出“一句话、中文关键词、方法与结论、底牌、与我的关联、精读清单或综述查阅手册”，说完即停。
   - **阶段二（逐单元带读）**：每次只讲一个文字单元或核心图单元，先附中英对照原句与 PDF 页码，再按“问题与变量 → 物理/电学双链路 → 数据图证据审查 → 首次术语大白话标注”拆透。
   - **阶段三（虚拟复现，显式触发）**：拆出硬件与连接替换验证表、分开的制备/测试/数据处理三表，以及按可能性排序且能互相区分的异常排查法（漂移、串扰、噪声、迟滞等）。
2. **严格事实边界**
   - 动态声明实际读到的范围（正文文字 / 图表图像 / 图注 / 补充材料），看不到图绝不脑补曲线，缺失参数一律标 `未报告`，区分“论文写明的 / 数据显示的 / 推断”。
3. **反遗忘闭环与跨会话续传**
   - 每单元末尾附嵌套列表问答锚点（粘贴到 Notion 可一键转折叠列表）与 50 字内大白话锚点；支持 `复述：……` 不客套纠错并自动产出交接卡，下次开新对话带上交接卡与该论文原文发 `继续` 即可无缝衔接。
4. **个人背景热插拔，零隐私耦合**
   - Skill 本体 100% 通用脱敏，支持在对话中直接声明或通过 `~/.agents/profiles/paper-deep-read.md`（也兼容工作区 `.paper-reader-profile.md` 或 `~/.config/paper-deep-read/profile.md`）加载自己的专业方向、实验器材边界与笔记格式，不配也能直接开读。

---

## 安装方式

### 1. 跨助手统一总仓（Antigravity / Codex / Claude Code / Cursor 通用，推荐）
将 `skill/paper-deep-read` 软链接到 `~/.agents/skills/paper-deep-read`，再由各助手目录指向该总仓即可：
```bash
mkdir -p ~/.agents/skills
ln -s /你的路径/paper-deep-read-skill/skill/paper-deep-read ~/.agents/skills/paper-deep-read
ln -s ~/.agents/skills/paper-deep-read ~/.gemini/config/skills/paper-deep-read
```

### 2. 项目级接入（单工作区生效）
将 `skill/paper-deep-read` 文件夹放到目标项目的 `.agents/skills/paper-deep-read`（或对应客户端的技能目录）下即可自动发现。

### 3. 可选：配置个人科研画像
复制 `skill/paper-deep-read/templates/profile-template.md` 为 `~/.agents/profiles/paper-deep-read.md`，按你的研究方向、编程/硬件基础、实验室条件与笔记软件填写保存即可。

---

## 常用指令速查

| 指令 | 作用 |
| :--- | :--- |
| `开始新论文` | 执行阶段一鸟瞰与取舍（≤ 400 字），完成后停下 |
| `进入阶段二` / `下一个` / `讲图2` / `讲引言` | 逐单元精读，每次只讲一个单元 |
| `复述：……` | 不客套指出对/错/漏与缺因果之处，给修正版并输出本单元交接卡 |
| `继续` + 上次交接卡 | 从 `下次从` 位置接续，不重复已讲内容（跨新会话需一并附带该论文原文） |
| `直接讲 X` | 跳出当前阶段，直接通俗解释概念 X |
| `考我` | 针对已讲内容出 3 题，等你作答后再给答案 |
| `收尾`（或 `交接卡`） | 只输出交接卡本身，方便直接粘贴留档 |
| `论文卡` | 输出含固定 5 列新概念表的完整论文卡 |
| `进入阶段三` | 显式启动虚拟复现（硬件替换表、流程三表、异常排查） |

---

## 开发、校验与打包（维护者）

```bash
# 运行自动化单元测试
python3 -m unittest discover -s tests -v

# 校验并构建 SkillPay / 分发用纯净 ZIP 包（需指定项目外的个人隐私词表路径）
python3 tools/build_package.py --blocklist /path/to/privacy-blocklist.txt
python3 tools/validate_skill.py --target all --blocklist /path/to/privacy-blocklist.txt
```

## License

[MIT](./LICENSE)
