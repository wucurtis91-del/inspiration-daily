#!/usr/bin/env python3
"""灵感日报：读当前用户自己的 AI 记忆和近期会话，打印一份「兴趣线索」，用来整理兴趣档案。

用法：python3 interests.py [--days 21] [--max 80]

只打印，不写文件。有就读，没有就跳过：
- Claude Code 记忆：~/.claude/projects/*/memory/*.md（每条的类型、名字、描述）
- Claude Code 会话：~/.claude/projects/*/*.jsonl（近 N 天每个会话的标题和第一句话）
- Codex 记忆：~/.codex/memories/*.md
- Codex 会话：~/.codex/sessions/**/*.jsonl（近 N 天每个会话的第一句话）
宿主自动加载的说明（~/.claude/CLAUDE.md、~/.codex/AGENTS.md）不在这里重复，直接用上下文里已有的。
看起来涉及健康、财务、证件、住址、联系方式、感情的记录整条跳过，只报跳过了几条。
"""
import datetime as dt
import glob
import json
import os
import re
import sys
from collections import Counter

HOME = os.path.expanduser("~")
SENSITIVE = re.compile(
    r"health|medical|doctor|clinic|symptom|diagnos|therap|\bNHS\b|\bGP\b|finance|bank|salary|"
    r"tuition|visa|passport|password|api key|access token|address|phone number|birthday|\bDOB\b|"
    r"relationship|dating|romance|breakup|"
    r"健康|医|病|药|症状|皮肤|皮炎|脊柱|心率|牙套|正畸|财务|银行|转账|学费|签证|护照|身份证|密码|"
    r"住址|地址|电话|手机号|生日|出生|恋爱|暧昧|分手|复合|约会|感情|情感|婚|前任|军师|聊天记录分析|"
    r"wechat|微信|texting",
    re.I)
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
TAGGED = re.compile(r"<(pasted_content|command-[a-z]+|local-command-[a-z]+)[^>]*>.*?</\1>", re.S)
FILE_REF = re.compile(r'@"[^"]*"|@/\S+')  # 只贴了截图或文件的消息，路径没有信息量


def arg(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def one_line(text, n=140):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def frontmatter(path):
    meta, body = {}, ""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return meta, body
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if not m:
        return meta, text
    for line in m.group(1).splitlines():
        kv = re.match(r"\s*(\w+):\s*(.*)", line)
        if kv:
            meta.setdefault(kv.group(1), kv.group(2).strip().strip('"'))
    return meta, m.group(2)


def memories():
    """Claude Code 和 Codex 的记忆文件，同名的只留最新一份。"""
    paths = glob.glob(f"{HOME}/.claude/projects/*/memory/*.md") + glob.glob(f"{HOME}/.codex/memories/*.md")
    best = {}
    for p in paths:
        if os.path.basename(p) == "MEMORY.md":
            continue
        meta, body = frontmatter(p)
        name = meta.get("name") or os.path.basename(p)[:-3]
        mtime = os.path.getmtime(p)
        if name not in best or mtime > best[name][0]:
            desc = meta.get("description") or one_line(body, 160)
            best[name] = (mtime, meta.get("type", ""), desc)
    kept, skipped = [], 0
    for name, (mtime, typ, desc) in sorted(best.items(), key=lambda kv: -kv[1][0]):
        if SENSITIVE.search(f"{name} {desc}"):
            skipped += 1
            continue
        kept.append((dt.date.fromtimestamp(mtime).isoformat(), typ, name, desc))
    return kept, skipped


def first_user_text_claude(path):
    title, first = None, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"custom-title"' in line:
                try:
                    title = json.loads(line).get("customTitle") or title
                except ValueError:
                    pass
                continue
            if first or '"type":"user"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("isMeta") or d.get("isSidechain"):
                continue
            content = d.get("message", {}).get("content")
            texts = [content] if isinstance(content, str) else [
                c.get("text", "") for c in content or [] if isinstance(c, dict) and c.get("type") == "text"]
            for t in texts:
                t = FILE_REF.sub("", TAGGED.sub("", REMINDER.sub("", t))).strip()
                if t and not t.startswith(("<", "Caveat:", "[auto-continue]")):
                    first = t
                    break
    return title, first


def first_user_text_codex(path):
    skip = ("# AGENTS.md", "<environment_context>", "<user_instructions>", "<")
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"role":"user"' not in line:
                continue
            try:
                payload = json.loads(line).get("payload", {})
            except ValueError:
                continue
            for c in payload.get("content") or []:
                t = (c.get("text") or "").strip()
                if t and not t.startswith(skip):
                    return t
    return None


def sessions(days, limit):
    cutoff = dt.datetime.now().timestamp() - days * 86400
    rows, skipped = [], 0
    files = [(p, "Claude Code") for p in glob.glob(f"{HOME}/.claude/projects/*/*.jsonl")]
    files += [(p, "Codex") for p in glob.glob(f"{HOME}/.codex/sessions/**/*.jsonl", recursive=True)]
    for p, host in files:
        mtime = os.path.getmtime(p)
        if mtime < cutoff:
            continue
        if host == "Codex":
            title, first = None, first_user_text_codex(p)
        else:
            title, first = first_user_text_claude(p)
        if not (title or first):
            continue
        if SENSITIVE.search(f"{title or ''} {first or ''}"):
            skipped += 1
            continue
        rows.append((mtime, host, title, first))
    rows.sort(key=lambda r: -r[0])
    # 定时任务这类同名会话合并成一行
    names = Counter(r[2] for r in rows if r[2])
    out, shown = [], set()
    for mtime, host, title, first in rows:
        if title and names[title] > 1:
            if title in shown:
                continue
            shown.add(title)
            out.append(f"- {title} ×{names[title]}（{host}，同名会话，多半是定时任务）")
            continue
        day = dt.date.fromtimestamp(mtime).isoformat()
        head = f"{title}：" if title else ""
        out.append(f"- {day} {head}{one_line(first or '', 120)}（{host}）")
    return out[:limit], skipped, len(rows)


def main():
    days, limit = arg("--days", 21), arg("--max", 80)
    mem, mem_skip = memories()
    ses, ses_skip, ses_total = sessions(days, limit)
    print(f"# 兴趣线索（{dt.date.today().isoformat()}）\n")
    print(f"## AI 记忆：{len(mem)} 条（跳过疑似隐私 {mem_skip} 条）")
    for day, typ, name, desc in mem:
        print(f"- [{typ or '?'}] {name}：{one_line(desc, 160)}（{day}）")
    print(f"\n## 近 {days} 天会话：{ses_total} 个（跳过疑似隐私 {ses_skip} 个，最多列 {limit} 行）")
    print("\n".join(ses) if ses else "（没有找到会话记录）")
    print("\n## 宿主已加载的说明")
    for p in (f"{HOME}/.claude/CLAUDE.md", f"{HOME}/.codex/AGENTS.md"):
        if os.path.exists(p):
            print(f"- {p.replace(HOME, '~')} 存在，内容以你上下文里已加载的为准")


if __name__ == "__main__":
    main()
