# 灵感日报

用一份能操作的本地网页发现值得试的项目，记住描述现象的词，写出 AI 能执行、自己能验收的需求。

每天默认挑 3 个项目。打开页面先试一个小实验，再点划线词看中英文解释、例子、易混点和可复制的要求。至少留一个位置给从未深挖过的领域。资料不足就少选。

An offline-first discovery journal for Claude Code, Codex and compatible skill hosts. Try a small interactive experiment, open a bilingual glossary, and take away a concrete prompt with acceptance criteria. Articles and the interface are in Chinese.

## 如何使用

把本仓库放到宿主的 skills/inspiration-daily，再说「来一期灵感日报」。已安装时直接更新原目录，个人资料与技能代码分开放。

```sh
git clone https://github.com/wucurtis91-del/inspiration-daily ~/.claude/skills/inspiration-daily
# Codex 用户将目标目录换为 ~/.codex/skills/inspiration-daily
```

依赖 Python 3.9 或更高版本，只用标准库。推荐已登录的 GitHub CLI 以减少匿名搜索限额。网页需要启用 JavaScript。反馈服务、last30days 和跨客户端编辑均可选。获取项目和生成当天的内容需要网络与宿主模型，保存后的实验和查词可离线使用。

- **先玩一遍**。拖动变量看效果、删掉无关步骤、试不同的资源分配，或者亲手排列顺序。七种互动只接收数据，拒绝执行模型提供的脚本。
- **查词**。点术语或按 `/`，输入中英文、日常说法或用途。点「怎么跟 AI 说」，复制包含操作与验收条件的表达。每日生成时合并以往探索版词条。
- **留下真正有用的东西**。选「想试」会放进清单，「用上了」表示已经实践。选「已掌握」「太像了」会延长冷却。「这类别推了」停止推荐具体方向。无需回答每日问卷。
- **反馈**。本地接收服务启用后自动保存，也可以按页面提示下载反馈文件。用 `python3 tools/feedback_server.py --status` 检查。macOS 可自行选择 --install 或 --uninstall。服务只监听本机。旧版服务升级后需重新启动才会传递撤销全部选择的空快照。
- **再来几条**。加餐单独存档。想复用往期方法时直接问「之前那个能形容某种行为的词是什么」。可选「30 天风向」仍用 [last30days](https://github.com/mvanhorn/last30days-skill) 的免费来源，默认收起。

## 为什么今天会看到这些

兴趣来自当前用户的档案、主动反馈和获准使用的记忆。主题词按最长未搜时间轮换。GitHub、Show HN、Product Hunt、Hugging Face 和 Hackaday 之外，还从 The Pudding、Public Domain Review、FlowingData、Colossal、Quanta、ESA 和 Raspberry Pi 的公开订阅寻找线索。小作品与新发布有机会进入短名单。原站需要逐项核实，报道仅作入口。

按规范化网址、仓库名、官网、别名核查旧项目。主概念冷却 60 天，辅助词 30 天，用途 14 天，具体领域 7 天。近两期主互动类型不重复。旧数据没有的标签由编辑结合原文复查。同义词表、相似文本检查都属于启发式规则，无法识别所有改名、改写和跨站镜像。

## 数据和维护

默认目录为 `~/Desktop/灵感日报`，可用 `INSPIRATION_DAILY_HOME` 或 `--home` 更改。每次更新会写「最新日报.html」、往期存档和 .data 中的历史文件。旧日报和加餐保留。个人偏好放在「兴趣档案.md」，可选 .data/词库.json 支持自定义词条，格式见 [SKILL.md](SKILL.md) 和 [探索版数据结构](references/edition.md)。

```sh
python3 tools/feedback.py --peek
python3 tools/fetch.py
python3 tools/render.py draft.json --dry-run
python3 tools/render.py draft.json --preview preview.html
python3 tools/render.py draft.json
python3 -m unittest discover -s tests -v
```

日常由宿主按 SKILL.md 完成采集、选题、核实、试写和发布。若已使用定时任务，只需让原任务读取最新的 SKILL.md。可选 tools/editor.py 在用户授权后通过 cross-ai 把匿名主题与公开证据交给另一家模型，返回稿件需要本机宿主复核，不能直接发布。

可用 `tools/editor.py --plan-only` 将技术核对与正文分开。它只输出供作者参考的选题单，不写稿。需要固定写作人时，在本地「兴趣档案.md」配置「正文作者」，按 [分工说明](SKILL.md#分开选题与写作) 记录各自的回执。

不要把用户档案、历史、反馈、原始会话或服务口令提交到仓库。正常页面可能包含反馈服务口令，仅留本机。--preview 不带口令、个人历史与过往清单，仍包含本期正文和自定义词库，对外分享前请检查内容。互动不会记录阅读、试听或滑动轨迹。

[MIT](LICENSE)
