# 📜 LINE 川柳bot

LINEのグループに招待して、みんなで川柳を詠んで、いいねし合えるbotです。
Python（Flask + LINE Messaging API SDK v3）と、形態素解析ライブラリ Janome で動きます。

## できること

| 送るメッセージ | botの動き |
|---|---|
| `お題` | ランダムなお題を出す |
| `川柳 古池や 蛙飛び込む 水の音` | 句を投稿。音数を数えて「定型／字余り／字足らず」を判定し、番号をつけて記録 |
| `詠んで` | botが一句詠む |
| `いいね 3` | 3番の句にいいね（自分の句・二重いいねは不可） |
| `ランキング` | いいねが多い句トップ5 |
| `一覧` | 最近の句5つ |
| `検出オン` / `検出オフ` | 自動検出の切り替え |
| （普通の会話） | 発言が偶然 5・7・5 になっていたら「🎉 川柳を検出しました！」と拾って記録 |

句・いいね・設定はグループ（トーク）ごとに別々に記録されます。

## ファイル構成

```
app.py           LINEのWebhookを受けてコマンドを処理する
senryu.py        音数の数え方・5・7・5検出・判定・botの句（LINEに依存しない）
storage.py       SQLiteへの保存
test_senryu.py   ローカル用テスト（python test_senryu.py）
render.yaml      Renderにデプロイする設定
```

## 1. LINE側の準備

1. [LINE Official Account Manager](https://manager.line.biz/) で LINE公式アカウントを作る（無料のコミュニケーションプランでOK）
2. 公式アカウントの **設定 → Messaging API** で「Messaging APIを利用する」を押し、プロバイダーを選ぶ
3. **設定 → アカウント設定** で「**グループ・複数人チャットへの参加を許可する**」をオンにする ← これがないとグループに招待できません
4. **設定 → 応答設定** で「応答メッセージ」をオフ、「Webhook」をオンにする
5. [LINE Developers コンソール](https://developers.line.biz/console/) でそのチャネルを開き、次の2つを控える
   - **チャネルシークレット**（チャネル基本設定タブ）
   - **チャネルアクセストークン（長期）**（Messaging API設定タブで発行）

> 管理画面の名前や場所は変わることがあります。見つからないときはLINE公式のドキュメントを確認してください。

## 2. サーバーに置く（Render の例）

1. このフォルダを GitHub のリポジトリにpushする
2. [Render](https://render.com/) で **New → Blueprint** を選び、そのリポジトリを指定（`render.yaml` が読まれます）
3. 環境変数 `LINE_CHANNEL_ACCESS_TOKEN` と `LINE_CHANNEL_SECRET` に、1-5 で控えた値を入れる
4. デプロイ後に出るURL（例 `https://senryu-bot-xxxx.onrender.com`）の末尾に `/callback` をつけて、LINE Developers の **Webhook URL** に設定し「検証」→ 成功すればOK

### ⚠️ メモリ不足（Out of memory）対策

Janome の辞書は巨大な `.py` ファイルなので、起動時にコンパイルし直すとメモリを 900MB 以上使い、無料プラン（512MB）では落ちます。
`render.yaml` のビルドコマンドで、辞書を `-f --invalidation-mode unchecked-hash` で強制的に事前コンパイルしておくことで、起動時は約 100MB に収まります。
Blueprint を使わず手動で Web Service を作る場合も、Build Command を `render.yaml` と同じにしてください。

### ⚠️ 無料プランの注意

- Renderの無料プランは、しばらくアクセスがないと眠ります。最初の返信が遅れたり、1回目が返ってこないことがあります
- 無料プランのディスクは再起動・再デプロイで消えるので、**SQLiteの句やいいねがリセットされることがあります**。長く残したくなったら、`DB_PATH` を永続ディスクに向けるか、保存先を Supabase などの外部DBに変えると良いです（`storage.py` だけ書き換えればOK）

## 3. みんなを招待する

1. LINE Developers の Messaging API設定タブにある **QRコード** か、公式アカウントの友だち追加URLから、bot を友だち追加
2. 遊びたいグループのトークで **メニュー → 招待** から bot を選ぶ
3. botが参加すると自動で使い方を送るので、`お題` から始めればOK

友だちにQRコードを共有すれば、ほかのグループにも呼べます。

## ローカルで試す

```bash
pip install -r requirements.txt
python test_senryu.py          # 音数カウントと検出のテスト

export LINE_CHANNEL_ACCESS_TOKEN=...
export LINE_CHANNEL_SECRET=...
python app.py                  # http://localhost:8000/callback
```

LINEから手元のPCに届けるには、ngrok などで `localhost:8000` を公開して、そのURLを Webhook URL に設定します。

## しくみメモ

- 音数は Janome で読み（カタカナ）を出して数えます。「ゃゅょ」などの小さい字は前の字とあわせて1音、「っ」「ー」は1音です
- 会話の自動検出は、発言全体がちょうど17音で、**単語の切れ目**で 5／7／5 に分かれ、各句が助詞・助動詞から始まらないときだけ反応します
- 辞書にない言葉（新語、英字、数字など）は読めないので検出しません。「既読」のような新しめの言葉も読めないことがあります

## いじってみるアイデア

- `senryu.py` の `KAMI` `NAKA` `SHIMO` `ODAI` に言葉を足して、botの句やお題を増やす
- 毎週月曜にお題を自動で送る（Push メッセージ + スケジューラー）
- 季語を見つけたら「俳句です」と言い分ける
