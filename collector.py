"""
iRacing テレメトリ収集スクリプト（iRacing が動いている Windows PC で実行）

  pip install pyirsdk websocket-client
  python collector.py --token <COLLECTOR_TOKEN> --record

--record を付けると telemetry_YYYYmmdd_HHMMSS.csv にも保存します（あとで渡す参考データ用）。
"""
import argparse
import csv
import json
import math
import time
from datetime import datetime

import irsdk
import websocket

# 単位: Speed m/s, Throttle/Brake/Clutch 0-1, SteeringWheelAngle rad, Lat/LongAccel m/s^2
FIELDS = [
    "SessionTime", "Lap", "LapDistPct",
    "LapCurrentLapTime", "LapLastLapTime", "LapBestLapTime", "LapDeltaToBestLap",
    "Speed", "RPM", "Gear", "Throttle", "Brake", "Clutch", "SteeringWheelAngle",
    "LatAccel", "LongAccel", "FuelLevel", "FuelLevelPct", "OilTemp", "WaterTemp",
    "IsOnTrack", "OnPitRoad", "YawNorth", "VelocityX", "VelocityY",
]
# Lat/Lon は .ibt にしか記録されずライブでは空なので、コース図は PosX/PosY（下の PosTracker）で描く
POS_FIELDS = ["PosX", "PosY"]

# 全車のデータ（タイミング画面用）。1 台 1 行にまとめて約 10Hz で送る
CAR_FIELDS = [
    "CarIdxPosition", "CarIdxClassPosition", "CarIdxLap", "CarIdxLapCompleted",
    "CarIdxLapDistPct", "CarIdxF2Time", "CarIdxEstTime",
    "CarIdxLastLapTime", "CarIdxBestLapTime", "CarIdxOnPitRoad", "CarIdxTrackSurface",
]
CAR_RATE = 10  # Hz


def read_frame(ir, tracker):
    frame = {}
    for name in FIELDS:
        v = ir[name]
        if isinstance(v, float):
            v = round(v, 4)
        frame[name] = v
    frame["PosX"], frame["PosY"] = tracker.update(frame)
    return frame


class PosTracker:
    """車の速度（車体基準）と向きを積分して、スタートラインを原点にした位置（m）を出す。
    iRacing はライブで緯度経度を出さないため。毎周ラインを越えるたびに原点に戻すので誤差は 1 周分だけ。"""

    def __init__(self):
        self.prev = None
        self.x = self.y = 0.0
        self.ok = False  # 一度スタートラインを越えるまでは原点が決まらないので出さない

    def update(self, f):
        t, pct, yaw = f.get("SessionTime"), f.get("LapDistPct"), f.get("YawNorth")
        vx, vy = f.get("VelocityX"), f.get("VelocityY")
        if None in (t, pct, yaw, vx, vy):
            self.prev = None
            return None, None
        p = self.prev
        self.prev = (t, pct, yaw, vx, vy)
        if not f.get("IsOnTrack"):
            self.ok = False
        if p is None or not f.get("IsOnTrack"):
            return None, None
        dt = t - p[0]
        if not 0 < dt < 0.5:  # 一時停止・リプレイ・セッション切替
            return (round(self.x, 2), round(self.y, 2)) if self.ok else (None, None)
        dyaw = (yaw - p[2] + math.pi) % (2 * math.pi) - math.pi
        a = p[2] + dyaw / 2
        mx, my = (vx + p[3]) / 2, (vy + p[4]) / 2
        dx = (mx * math.cos(a) - my * math.sin(a)) * dt
        dy = (mx * math.sin(a) + my * math.cos(a)) * dt
        if p[1] - pct > 0.5:  # スタートラインを越えた: 越えた後の分だけ残して原点からやり直す
            k = pct / max(1e-6, (1 - p[1]) + pct)
            self.x, self.y = dx * k, dy * k
            self.ok = True
        else:
            self.x += dx
            self.y += dy
        return (round(self.x, 2), round(self.y, 2)) if self.ok else (None, None)


def read_meta(ir):
    """コース名・車名・シフトランプ用回転数・セッション種別・ドライバー一覧（取れなければ None）"""
    meta = {"track": None, "car": None, "redline": None, "shiftRpm": None,
            "playerIdx": None, "sessionNum": None, "sessionType": None, "drivers": []}
    try:
        meta["track"] = ir["WeekendInfo"]["TrackDisplayName"]
        di = ir["DriverInfo"]
        meta["redline"] = di.get("DriverCarRedLine")
        meta["shiftRpm"] = di.get("DriverCarSLShiftRPM")
        meta["playerIdx"] = di["DriverCarIdx"]
        me = next((d for d in di["Drivers"] if d["CarIdx"] == di["DriverCarIdx"]), {})
        meta["car"] = me.get("CarScreenName")
        meta["drivers"] = [
            {
                "idx": d["CarIdx"],
                "num": d.get("CarNumber"),
                "name": d.get("UserName"),
                "abbr": d.get("AbbrevName"),
                "team": d.get("TeamName"),
                "car": d.get("CarScreenNameShort") or d.get("CarScreenName"),
                "cls": d.get("CarClassShortName"),
                "clsColor": d.get("CarClassColor"),
                "ir": d.get("IRating"),
                "lic": d.get("LicString"),
                "estLap": d.get("CarClassEstLapTime"),
            }
            for d in di["Drivers"]
            if not d.get("CarIsPaceCar") and not d.get("IsSpectator")
        ]
    except Exception:
        pass
    try:
        num = ir["SessionNum"]
        meta["sessionNum"] = num
        meta["sessionType"] = ir["SessionInfo"]["Sessions"][num].get("SessionType")
    except Exception:
        pass
    return meta


def read_cars(ir, idxs):
    """全車の順位・周回・コース上の位置・タイム差など。1 台 1 行: [idx, ...CAR_FIELDS の順]"""
    cols = [ir[name] or [] for name in CAR_FIELDS]
    rows = []
    for i in idxs:
        if i >= len(cols[4]) or cols[4][i] is None or cols[4][i] < 0:
            continue  # コースにいない車（観戦中・未出走など）
        row = [i]
        for c in cols:
            v = c[i] if i < len(c) else None
            if isinstance(v, bool):
                v = int(v)
            elif isinstance(v, float):
                v = round(v, 4)
            row.append(v)
        rows.append(row)
    session = {
        "time": round(ir["SessionTime"] or 0, 3),
        "timeRemain": ir["SessionTimeRemain"],
        "lapsRemain": ir["SessionLapsRemainEx"],
        "state": ir["SessionState"],
    }
    return {"t": time.time(), "c": rows, "s": session}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="ws://127.0.0.1:8080/ws/collector")
    ap.add_argument("--token", required=True, help="same value as COLLECTOR_TOKEN on server.py")
    ap.add_argument("--rate", type=float, default=30, help="send rate in Hz (iRacing updates at up to 60 Hz)")
    ap.add_argument("--record", action="store_true", help="also save the telemetry to a CSV file")
    args = ap.parse_args()

    url = f"{args.server}?token={args.token}"
    interval = 1.0 / args.rate

    csv_file = writer = None
    if args.record:
        name = f"telemetry_{datetime.now():%Y%m%d_%H%M%S}.csv"
        csv_file = open(name, "w", newline="", encoding="utf-8")
        writer = csv.DictWriter(csv_file, fieldnames=["timestamp"] + FIELDS + POS_FIELDS)
        writer.writeheader()
        print(f"Recording to CSV: {name}")

    ir = irsdk.IRSDK()
    ws = None
    last_meta = 0.0
    last_wait_msg = 0.0
    last_cars = 0.0
    car_idxs = []
    tracker = PosTracker()

    try:
        while True:
            try:
                if ws is None:
                    ws = websocket.create_connection(url, timeout=5)
                    last_meta = 0.0
                    print("Connected to the server")

                if not (ir.is_initialized and ir.is_connected):
                    ir.shutdown()
                    ir.startup()

                if ir.is_initialized and ir.is_connected:
                    ir.freeze_var_buffer_latest()
                    now = time.time()
                    if now - last_meta > 5:
                        meta = read_meta(ir)
                        car_idxs = [d["idx"] for d in meta["drivers"]]
                        ws.send(json.dumps({"meta": meta}))
                        last_meta = now
                    if now - last_cars >= 1.0 / CAR_RATE and car_idxs:
                        ws.send(json.dumps(read_cars(ir, car_idxs), separators=(",", ":")))
                        last_cars = now
                    frame = read_frame(ir, tracker)
                    ws.send(json.dumps({"t": now, "d": frame}))
                    if writer:
                        writer.writerow({"timestamp": now, **frame})
                    time.sleep(interval)
                else:
                    ws.send(json.dumps({"t": time.time(), "d": None}))
                    if time.time() - last_wait_msg > 10:
                        print("Waiting for iRacing (sending starts once you are in the car)")
                        last_wait_msg = time.time()
                    time.sleep(1)

            except (websocket.WebSocketException, OSError) as e:
                print(f"Lost connection to the server, reconnecting in 2 s: {e}")
                ws = None
                time.sleep(2)
    except KeyboardInterrupt:
        print("Exiting")
    finally:
        if csv_file:
            csv_file.close()
        ir.shutdown()


if __name__ == "__main__":
    main()
