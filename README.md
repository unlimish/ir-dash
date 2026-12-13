# iRacing テレメトリ・ダッシュボード

iRacing の走行中データを Windows PC から中継サーバーへ送り、ブラウザでダッシュボード表示する仕組みです。
Cloudflare Tunnel（cloudflared）でローカルのサーバーを一時的に公開するので、遠隔の相手も同じ画面を見られます。

```
[iRacing] ──共有メモリ──> [collector.py] ──ws://127.0.0.1──> [server.py :8080]
                                                                    │
                                              cloudflared tunnel ───┘
                                                                    │
                                              https://xxxx.trycloudflare.com/?key=...
                                                   (ブラウザ: 遠隔の閲覧者・自分)
```

## 1. 準備（iRacing PC 側）

```powershell
pip install -r requirements.txt
```

`cloudflared` を入れておきます（Windows なら `winget install Cloudflare.cloudflared`）。

## 2. 中継サーバーを起動

```powershell
$env:COLLECTOR_TOKEN = "長いランダム文字列"   # 収集側との合言葉（外に出さない）
$env:VIEW_KEY       = "閲覧用の合言葉"        # ダッシュボードを見るための鍵
python server.py
```

## 3. 公開（別ターミナル）

```powershell
cloudflared tunnel --url http://localhost:8080
```

表示された `https://xxxx.trycloudflare.com` に `?key=閲覧用の合言葉` を付けて共有します。
例: `https://xxxx.trycloudflare.com/?key=閲覧用の合言葉`

## 4. 収集を開始（iRacing で走行する前後どちらでも可）

```powershell
python collector.py --token 長いランダム文字列 --record
```

- `--record` を付けると `telemetry_日時.csv` にも保存されます。走行後に見返したり、ほかの人に渡す参考データとして使えます。
- iRacing が起動していない間は「テレメトリ待ち」と表示されます。

## ダッシュボードの見方

MacBook や iPad（横・縦）では 1 画面に収まり、スクロールせずに全体が見えます（スマホでは縦に並べてスクロール）。

- **左**: 速度・ギア・回転数（シフトランプ付き）と **Timing**（現在・前周・ベスト、セクター）
- **Timing**: コースを距離で 3 等分したセクター（S1〜S3）と 24 のミニセクター。F1 のタイミング画面と同じく、紫 = セッション最速、緑 = 前周より速い / 自己ベスト更新、黄 = 遅い
- **Speed trace**: 今周（白）とベスト周（紫）の速度を、コース上の位置（0〜100%）でそろえて重ねたグラフ。下のグラフはアクセル（上向き）とブレーキ（下向き）
- **Track**: 今周の走行ラインを、アクセル（緑）・ブレーキ（赤）・惰性（灰）で色分け
- **下段**: ペダル入力、ベストとの差（Delta）、ハンドル角と G、燃料（1周あたりの消費と残り周回）・油温・水温
- **Lap history**: 周ごとのタイム・セクタータイム（紫/緑/黄）・ベスト差・燃料消費・最高速（周が増えるとこの枠の中だけスクロール。画面が狭いと最高速の列は省略）

サーバーは直近10分を保持しているので、途中からページを開いても前の周と比べられます。

## 注意点

- **クイックトンネルの URL は起動のたびに変わります。** 固定 URL が必要なら Cloudflare の名前付きトンネル＋Cloudflare Access（メール認証）の利用を検討してください。
- 閲覧キーは URL に含まれるので、公開チャットなどには貼らないでください。
- Cloudflare 経由のため表示は数百ミリ秒遅れます。通話で一緒に見る分には実用上問題ない想定です。
- `SteeringWheelAngle` や `LatAccel` の符号（左右の向き）は車両・設定で見え方が逆になることがあるので、必要なら `public/index.html` の符号を反転してください。
- iRacing 変数名は pyirsdk の仕様に合わせています。実機で値が取れない項目があれば `FIELDS` から外してください。
