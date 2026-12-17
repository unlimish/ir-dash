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
# 全車データ: 最新のスナップショットと、車ごとのラップタイム記録（途中から開いた人にも見せる）
latest_cars = None
car_laps = {}          # idx -> [[完了した周回数, ラップタイム], ...]
car_last = {}          # idx -> 直前に見た LastLapTime
session_num = None
MAX_CAR_LAPS = 200


def record_car_laps(rows):
    """LastLapTime が変わった車の周回を記録する（行の並びは collector.py の CAR_FIELDS）"""
    for row in rows:
        idx, lap_completed, last = row[0], row[4], row[8]
        if last is None:
            continue
        # 最初に見た値は以前の周のものなので記録せず、変化したときだけ記録する（-1 = まだタイムなし）
        if idx in car_last and car_last[idx] != last and last > 0:
            laps = car_laps.setdefault(idx, [])
            laps.append([lap_completed, last])
            del laps[:-MAX_CAR_LAPS]
        car_last[idx] = last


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
    global latest_meta, frame_count, latest_cars, session_num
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
                num = (m["meta"] or {}).get("sessionNum")
                if num != session_num:  # セッションが変わったら記録をやり直す
                    session_num = num
                    car_laps.clear()
                    car_last.clear()
            elif "c" in m:
                latest_cars = msg.data
                record_car_laps(m["c"] or [])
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
    await ws.send_str(json.dumps({"carlaps": car_laps}))
    if latest_cars:
        await ws.send_str(latest_cars)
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
        raise SystemExit("Set the COLLECTOR_TOKEN environment variable")
    if not VIEW_KEY:
        print("Warning: VIEW_KEY is not set, so anyone with the URL can view the dashboard")
    # 外への公開は cloudflared に任せ、待ち受けはローカルだけにする
    web.run_app(app, host="127.0.0.1", port=PORT)
