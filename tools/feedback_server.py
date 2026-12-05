#!/usr/bin/env python3
"""灵感日报：在本机收页面反馈的小服务，用户在页面上点完就自动存好，不用再下载文件。

用法：
  python3 feedback_server.py            前台运行（调试用）
  python3 feedback_server.py --install  装成开机自启的后台服务（只支持 macOS，用 launchd）
  python3 feedback_server.py --uninstall
  python3 feedback_server.py --status

只监听 127.0.0.1，别的电脑连不上。页面每次改动都把这一页的全部反馈 POST 过来，
这里按页名存成一个文件（新的盖掉旧的），`feedback.py` 下次运行时读走。
请求要带口令（第一次运行时随机生成，`render.py` 会把它写进页面），别的网页没有口令，写不进来。

文件放在 `~/Library/Application Support/inspiration-daily/`，不放在桌面的资料夹里：
macOS 不让后台服务随便读写桌面。
"""
import http.server
import json
import os
import re
import secrets
import subprocess
import sys

PORT = 47615
LABEL = "com.inspiration-daily.feedback"
STATE = os.path.expanduser("~/Library/Application Support/inspiration-daily")
INBOX = os.path.join(STATE, "feedback-inbox")
TOKEN_FILE = os.path.join(STATE, "feedback-token")
PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
MAX_BODY = 200_000


def token():
    """读口令；没有就生成一个。"""
    os.makedirs(INBOX, exist_ok=True)
    try:
        t = open(TOKEN_FILE).read().strip()
        if t:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(24)
    with open(TOKEN_FILE, "w") as f:
        f.write(t)
    os.chmod(TOKEN_FILE, 0o600)
    return t


def is_empty(d):
    b = d.get("brainstorm") or {}
    return not (d.get("items") or b.get("note") or d.get("general") or d.get("pulse"))


class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def do_GET(self):
        self.reply(200, {"ok": True, "service": "inspiration-daily-feedback"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= MAX_BODY:
                return self.reply(413, {"ok": False, "error": "size"})
            d = json.loads(self.rfile.read(n).decode("utf-8"))
            if not secrets.compare_digest(str(d.pop("token", "")), token()):
                return self.reply(403, {"ok": False, "error": "token"})
            page = str(d.get("page", ""))
            if d.get("format") != "inspiration-daily-feedback/1" or not re.fullmatch(r"[\w\-]{1,60}", page):
                return self.reply(400, {"ok": False, "error": "format"})
            path = os.path.join(INBOX, f"灵感日报反馈-{page}.json")
            if is_empty(d):  # 全部取消了：不留空文件
                if os.path.exists(path):
                    os.remove(path)
            else:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
                os.replace(tmp, path)
            self.reply(200, {"ok": True})
        except (ValueError, OSError) as e:
            self.reply(400, {"ok": False, "error": str(e)[:100]})

    def log_message(self, *a):
        pass


def install():
    if sys.platform != "darwin":
        sys.exit("--install 只支持 macOS。别的系统可以自己把本脚本设成开机启动，或者继续用页面上的「保存反馈」。")
    token()
    py = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array><string>{py}</string><string>{os.path.realpath(__file__)}</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardErrorPath</key><string>{STATE}/server.log</string>
</dict></plist>
"""
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, "w") as f:
        f.write(plist)
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LABEL}"], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", PLIST], capture_output=True, text=True)
    print("已安装并启动。" if r.returncode == 0 else f"启动失败：{r.stderr.strip()}")
    print(f"服务：{LABEL}，端口 {PORT}，收到的反馈放在 {INBOX}")


def uninstall():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    if os.path.exists(PLIST):
        os.remove(PLIST)
    print("已停止并卸载。已经收到的反馈文件没有动。")


def status():
    import urllib.request
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=2).read()
        print(f"在运行（端口 {PORT}）")
    except OSError:
        print("没在运行：页面会退回到「保存反馈」下载文件的方式")
    print("口令文件：" + ("有" if os.path.exists(TOKEN_FILE) else "还没有"))


if __name__ == "__main__":
    if "--install" in sys.argv:
        install()
    elif "--uninstall" in sys.argv:
        uninstall()
    elif "--status" in sys.argv:
        status()
    else:
        token()
        http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
