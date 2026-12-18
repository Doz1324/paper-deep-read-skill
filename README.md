<div align="center">

# paper-deep-read

### 科研论文三遍精读与实验拆解助手

**别让 AI 敷衍总结论文，像带实验一样三遍读透。**

[![在线交互演示官网](https://img.shields.io/badge/在线交互演示官网-立即体验-1B365D?style=for-the-badge)](https://doz1324.github.io/paper-deep-read-skill/)
[![SkillPay 买断](https://img.shields.io/badge/SkillPay_买断-¥4.90-B8422C?style=for-the-badge)](https://skillpay.alipay.com/shelf/product?productId=P0806000216849871&merchantCode=doz-skills)
[![创作者公开货架](https://img.shields.io/badge/公开货架-doz--skills-246347?style=for-the-badge)](https://skillpay.alipay.com/public/doz-skills)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-Standard-4A5568?style=for-the-badge)](https://agentskills.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-76808F?style=for-the-badge)](./LICENSE)

<br />

<a href="https://doz1324.github.io/paper-deep-read-skill/">
  <img src="./docs/assets/00-website-hero.png" alt="paper-deep-read 宣传官网与阶段二证据审查实景预览" width="100%" />
</a>

*👆 点击上方预览图，直接进入 [在线交互演示官网](https://doz1324.github.io/paper-deep-read-skill/) 切换体验 5 组真实三阶段对话效果*

</div>

---

## 为什么不再用“帮我总结这篇论文”？

| 传统 AI 总结论文的痛点 | `paper-deep-read` 的解法 |
| :--- | :--- |
| 一口气吐出几千字长文，看完就忘 | **Keshav 三遍法严格控节奏**：首遍 ≤ 400 字说完即停，阶段二每轮只拆 1 个单元 |
| 看不见图也敢编曲线、页码和实验参数 | **严格事实边界**：动态汇报可读范围，看不到图暂停要截图，缺失参数标 `未报告` |
| 只翻译不讲机理，把文献直接套自家实验室 | **双链路 + 虚拟复现**：拆清物理/电学链路与数据图 4 项坑点，显式输出替换验证与单变量排障 |
| 换个对话就断片，笔记格式乱没法入库 | **防遗忘闭环 + Notion 直粘**：不客套复述纠错、跨会话交接卡、折叠问答锚点与 5 列新概念表 |

---

## 三张图，10 秒看懂核心能力

### 1. 三遍法可控节奏：先取舍、再逐图拆透、最后落到复现

<img src="./docs/assets/01-overview-3pass.png" alt="Keshav 三遍法科研论文精读工作流全景" width="100%" />

### 2. 硬核原理双链路 + 数据图 4 大防踩坑显微镜

<img src="./docs/assets/02-dual-chain-evidence.png" alt="物理链与电学链双链路拆解及数据图防踩坑审查" width="100%" />

### 3. 复述不客套纠错 · 跨会话交接卡 · Notion 原生粘贴

<img src="./docs/assets/03-notion-loop.png" alt="复述纠错、跨会话交接卡、嵌套折叠问答锚点与固定5列新概念表" width="100%" />

---

## 30 秒快速上手

纯 Markdown 零可执行脚本，兼容 **Antigravity、Codex、Claude Code、Cursor** 等所有支持 Agent Skills 标准的 AI 助手。

### 方式一：SkillPay 一键买断（¥4.90，支持创作者）

直接访问 [SkillPay 商品页（买断制 ¥4.90）](https://skillpay.alipay.com/shelf/product?productId=P0806000216849871&merchantCode=doz-skills) 或 [Doz 公开货架](https://skillpay.alipay.com/public/doz-skills)，也可在 [在线演示官网](https://doz1324.github.io/paper-deep-read-skill/#get) 一键复制官方购买安装指令发给你的 AI 助手。

### 方式二：GitHub 开源免费安装（推荐接入跨助手总仓）

```bash
git clone https://github.com/Doz1324/paper-deep-read-skill.git
mkdir -p ~/.agents/skills
ln -s "$(pwd)/paper-deep-read-skill/skill/paper-deep-read" ~/.agents/skills/paper-deep-read
# 按需链接到你使用的助手目录，例如 Antigravity：
ln -s ~/.agents/skills/paper-deep-read ~/.gemini/config/skills/paper-deep-read
```

> **可选·1 分钟定制个人科研画像**：不配置也能直接按通用科研入门模式开读。如果想让助手贴合你的研究方向、编程/硬件基础、实验室器材边界和 Notion 字段，复制 [`templates/profile-template.md`](./skill/paper-deep-read/templates/profile-template.md) 到 `~/.agents/profiles/paper-deep-read.md`（或项目根目录 `.paper-reader-profile.md`）填写即可。

---

<details>
<summary><strong>📌 点击展开：9 条常用指令速查表</strong></summary>

<br />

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
| `进入阶段三` | 显式启动虚拟复现（硬件替换表、制备/测试/数据处理三表、单变量异常排查） |

</details>

<details>
<summary><strong>🛠 点击展开：项目结构与维护者校验打包命令</strong></summary>

<br />

- 技能本体：[`skill/paper-deep-read/`](./skill/paper-deep-read/)（`SKILL.md` + 硬件/通用检查表 + 个人画像模板 + 完整三阶段原创示范 + `LICENSE`）
- 宣传官网源码：[`docs/index.html`](./docs/index.html)
- 自动化校验与确定性打包（28 项单元测试）：

```bash
# 运行自动化单元测试
python3 -m unittest discover -s tests -v

# 校验并构建纯净发布 ZIP 包（需指定项目外的隐私词表路径）
python3 tools/build_package.py --blocklist /path/to/privacy-blocklist.txt
python3 tools/validate_skill.py --target all --blocklist /path/to/privacy-blocklist.txt
```

</details>

---

<div align="center">

如果这个工作流帮你省下了读论文的时间，欢迎点一颗 **Star ⭐** 支持！

[在线交互演示官网](https://doz1324.github.io/paper-deep-read-skill/) · [SkillPay ¥4.90](https://skillpay.alipay.com/shelf/product?productId=P0806000216849871&merchantCode=doz-skills) · [Doz 公开货架](https://skillpay.alipay.com/public/doz-skills) · [MIT License](./LICENSE)

</div>
