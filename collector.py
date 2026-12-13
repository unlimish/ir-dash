"""
iRacing テレメトリ収集スクリプト（iRacing が動いている Windows PC で実行）

  pip install pyirsdk websocket-client
  python collector.py --token <COLLECTOR_TOKEN> --record

--record を付けると telemetry_YYYYmmdd_HHMMSS.csv にも保存します（あとで渡す参考データ用）。
"""
import argparse
import csv
import json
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
    "Lat", "Lon", "IsOnTrack", "OnPitRoad",
]
PRECISION = {"Lat": 7, "Lon": 7}  # 地図用に緯度経度だけ細かく


def read_frame(ir):
    frame = {}
    for name in FIELDS:
        v = ir[name]
        if isinstance(v, float):
            v = round(v, PRECISION.get(name, 4))
        frame[name] = v
    return frame


def read_meta(ir):
    """コース名・車名・シフトランプ用回転数（取れなければ None）"""
    meta = {"track": None, "car": None, "redline": None, "shiftRpm": None}
    try:
        meta["track"] = ir["WeekendInfo"]["TrackDisplayName"]
        di = ir["DriverInfo"]
        meta["redline"] = di.get("DriverCarRedLine")
        meta["shiftRpm"] = di.get("DriverCarSLShiftRPM")
        me = di["Drivers"][di["DriverCarIdx"]]
        meta["car"] = me.get("CarScreenName")
    except Exception:
        pass
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="ws://127.0.0.1:8080/ws/collector")
    ap.add_argument("--token", required=True, help="server.py の COLLECTOR_TOKEN と同じ値")
    ap.add_argument("--rate", type=float, default=30, help="送信レート Hz（iRacing は 60Hz まで）")
    ap.add_argument("--record", action="store_true", help="CSV にも保存する")
    args = ap.parse_args()

    url = f"{args.server}?token={args.token}"
    interval = 1.0 / args.rate

    csv_file = writer = None
    if args.record:
        name = f"telemetry_{datetime.now():%Y%m%d_%H%M%S}.csv"
        csv_file = open(name, "w", newline="", encoding="utf-8")
        writer = csv.DictWriter(csv_file, fieldnames=["timestamp"] + FIELDS)
        writer.writeheader()
        print(f"CSV に記録します: {name}")

    ir = irsdk.IRSDK()
    ws = None
    last_meta = 0.0
    last_wait_msg = 0.0

    try:
        while True:
            try:
                if ws is None:
                    ws = websocket.create_connection(url, timeout=5)
                    last_meta = 0.0
                    print("サーバーに接続しました")

                if not (ir.is_initialized and ir.is_connected):
                    ir.shutdown()
                    ir.startup()

                if ir.is_initialized and ir.is_connected:
                    ir.freeze_var_buffer_latest()
                    now = time.time()
                    if now - last_meta > 5:
                        ws.send(json.dumps({"meta": read_meta(ir)}))
                        last_meta = now
                    frame = read_frame(ir)
                    ws.send(json.dumps({"t": now, "d": frame}))
                    if writer:
                        writer.writerow({"timestamp": now, **frame})
                    time.sleep(interval)
                else:
                    ws.send(json.dumps({"t": time.time(), "d": None}))
                    if time.time() - last_wait_msg > 10:
                        print("iRacing を待っています（走行画面に入ると送信が始まります）")
                        last_wait_msg = time.time()
                    time.sleep(1)

            except (websocket.WebSocketException, OSError) as e:
                print(f"サーバーとの接続が切れました。2秒後に再接続します: {e}")
                ws = None
                time.sleep(2)
    except KeyboardInterrupt:
        print("終了します")
    finally:
        if csv_file:
            csv_file.close()
        ir.shutdown()


if __name__ == "__main__":
    main()
