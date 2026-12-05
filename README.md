# 灵感日报 · inspiration-daily

每天早上给你挑 10 个最近有意思的项目，按你自己的兴趣分三档：**30% 跟你正在做的事密切相关，30% 有一点相关，40% 是你从没碰过的领域**。每一条都先读过 README 或原页面再写，最后做成一个本地 HTML 页面，加上一段摘要。

A Claude Code / Codex skill that builds a daily "inspiration report": 10–20 recent projects from GitHub Trending, Show HN, Product Hunt, Hugging Face and Hackaday, split 30 / 30 / 40 into closely related, somewhat related, and brand-new fields. Your interests are worked out from your own AI memory, not hard-coded. Every pick is checked against its README or page before it is written up. The output is a local HTML page (in Chinese) plus a short summary.

## 它做什么

- **兴趣从你的记忆里来。** 第一次用时，它读你的 Claude / Codex 记忆和近三周的会话标题，整理出一份兴趣档案：正在做的项目、密切相关、有一点相关、新领域，以及每档要搜的 GitHub topic。之后每 7 天自动刷新一次。档案就是一个 Markdown 文件，你随时可以改。
- **五个来源**：GitHub（Trending、最近两周新建的高星仓库、按你的兴趣轮换搜的 topic）、Show HN、Product Hunt、Hugging Face 热门、Hackaday。项目开不开源都行。
- **逐条核实。** 入选的每一条都要先读过 README 或原页面，只写读到的内容。
- **每条写三件事**：它是什么；新领域多一句领域背景；你能从里面借走什么。最后再把两三条拼成一个「今日脑洞」。
- **不重复。** 推过的都会记下来，不会隔几天又出现。
- **在页面上直接反馈。** 每条下面可以点「有意思」或「这类别推了」，也可以写几句；今日脑洞和页面底部也能写。点「保存反馈」会存成一个小文件（默认在「下载」），下次生成日报时会自动读进兴趣档案。
- **30 天风向（可选）。** 装了 [last30days](https://github.com/mvanhorn/last30days-skill) skill 的话，每期再挑一个你正在做的话题，查过去 30 天 Reddit、Hacker News、YouTube 等地方大家在聊什么，写成三五个带原帖链接的要点。只用它的免费来源，不读浏览器 Cookie；没装就自动跳过。
- **加餐、反馈、回看。** 「再来几条」「专门找点 X 的」会单独出一页；「这个有意思」「这类别推了」会写进兴趣档案；「之前推过的那个 X 叫什么」会去往期记录里查。

## 安装

Claude Code：

```bash
git clone https://github.com/wucurtis91-del/inspiration-daily ~/.claude/skills/inspiration-daily
```

Codex：

```bash
git clone https://github.com/wucurtis91-del/inspiration-daily ~/.codex/skills/inspiration-daily
```

也可以直接跟 Claude Code 或 Codex 说「帮我从 GitHub 安装 wucurtis91-del/inspiration-daily」。

需要 Python 3.9+，只用标准库。建议装好并登录 [GitHub CLI](https://cli.github.com/)（`gh`）；没有 gh 会退回匿名接口，只是搜索次数限额低一些。

## 用法

装好后直接说：

- 「来一期灵感日报」
- 「再来 5 条」「专门找点 FPGA 方向的」
- 「第 3 条有意思」「AI agent 类的别推了」「多来点生物方向的」
- 「重新看看我的兴趣」
- 「之前推过的那个做 SDR 的叫什么」

**每天自动跑**：在 Claude 桌面 App 里建一个每天早上的定时任务，提示词写：

```
用灵感日报 skill（inspiration-daily）生成今天的灵感日报。先完整读 SKILL.md，按「每日日报」流程做。这是定时任务，不要打开浏览器，不要停下来等人回答。
```

到点时如果 App 没开、或者电脑在睡眠，这次会等你下次打开 App 时再补跑。

## 文件放在哪

资料夹默认是 `~/Desktop/灵感日报`，可以用环境变量 `INSPIRATION_DAILY_HOME` 改到别处：

```
灵感日报/
├── 最新日报.html      每天覆盖成最新一期
├── 往期/              每期日报和加餐按日期存档
├── 兴趣档案.md        按你的记忆整理，可以手改
└── .data/             已推过清单、候选、每期挑选结果
```

skill 自己的文件：

```
inspiration-daily/
├── SKILL.md           流程和规则（给 AI 看）
└── tools/
    ├── interests.py   读记忆，打印兴趣线索
    ├── fetch.py       抓候选，去掉推过的
    └── render.py      检查条目，生成页面，记下已推过
```

## 隐私

- 读记忆时，看起来涉及健康、财务、证件、住址、联系方式、感情、聊天记录的条目整条跳过。
- 兴趣档案和页面里只写主题和项目，不写任何人的名字。
- 记忆和会话只在你自己电脑上读，不会上传到任何地方。网络请求只用来抓上面那五个公开来源。

## 许可证

[MIT](LICENSE)
