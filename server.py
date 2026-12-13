"""
テレメトリ中継サーバー
  collector.py からフレームを受け取り、ブラウザ（viewer）へそのまま配信します。
  途中から開いた人にも前の周が見えるよう、直近 10 分ぶんを 10Hz に間引いて保持します。

  起動:  COLLECTOR_TOKEN=<長いランダム文字列> VIEW_KEY=<閲覧用の合言葉> python server.py
  公開:  cloudflared tunnel --url http://localhost:8080
"""
import json
import os
import secrets
from collections import deque

from aiohttp import WSMsgType, web

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8080"))
COLLECTOR_TOKEN = os.environ.get("COLLECTOR_TOKEN", "")
VIEW_KEY = os.environ.get("VIEW_KEY", "")

HISTORY_EVERY = 3                 # 30Hz → 10Hz に間引いて保存
history = deque(maxlen=10 * 60 * 10)  # 10 分ぶん
viewers = set()
latest_meta = None
frame_count = 0


def check(given, expected):
    return bool(expected) and secrets.compare_digest(given or "", expected)


def viewer_ok(request):
    return not VIEW_KEY or check(request.query.get("key"), VIEW_KEY)


async def broadcast(text):
    for v in list(viewers):
        try:
            await v.send_str(text)
        except Exception:
            viewers.discard(v)


async def index(request):
    if not viewer_ok(request):
        return web.Response(status=401, text="unauthorized")
    return web.FileResponse(os.path.join(BASE, "public", "index.html"))


async def ws_collector(request):
    global latest_meta, frame_count
    if not check(request.query.get("token"), COLLECTOR_TOKEN):
        return web.Response(status=401, text="unauthorized")

    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    print("collector connected")
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                m = json.loads(msg.data)
            except ValueError:
                continue
            if "meta" in m:
                latest_meta = msg.data
            elif m.get("d") is not None:
                frame_count += 1
                if frame_count % HISTORY_EVERY == 0:
                    history.append(msg.data)
            await broadcast(msg.data)
    finally:
        print("collector disconnected")
        await broadcast('{"status":"offline"}')
    return ws


async def ws_viewer(request):
    if not viewer_ok(request):
        return web.Response(status=401, text="unauthorized")

    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    if latest_meta:
        await ws.send_str(latest_meta)
    await ws.send_str('{"history":[' + ",".join(history) + "]}")
    viewers.add(ws)
    try:
        async for _ in ws:  # viewer からの送信は使わない
            pass
    finally:
        viewers.discard(ws)
    return ws


app = web.Application()
app.router.add_get("/", index)
app.router.add_get("/ws/collector", ws_collector)
app.router.add_get("/ws/viewer", ws_viewer)

if __name__ == "__main__":
    if not COLLECTOR_TOKEN:
        raise SystemExit("環境変数 COLLECTOR_TOKEN を設定してください")
    if not VIEW_KEY:
        print("注意: VIEW_KEY 未設定のため、URL を知っている人は誰でも閲覧できます")
    # 外への公開は cloudflared に任せ、待ち受けはローカルだけにする
    web.run_app(app, host="127.0.0.1", port=PORT)
