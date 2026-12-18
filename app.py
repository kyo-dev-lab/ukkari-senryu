"""LINE 川柳bot（Flask + LINE Messaging API SDK v3）

コマンド（全角・半角どちらの数字でもOK）
  ヘルプ           使い方
  お題             ランダムなお題を出す
  川柳 〇〇 〇〇 〇〇  句を投稿（音数を判定して保存）
  詠んで           botが一句詠む
  いいね 3         3番の句にいいね
  ランキング       いいねが多い句トップ5
  一覧             最近の句5つ
  検出オン / 検出オフ  会話の中の 5・7・5 を自動で見つける機能の切り替え
"""
import os
import re
import unicodedata

from flask import Flask, abort, request
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    ApiClient,
    Configuration,
    MessageAction,
    MessagingApi,
    QuickReply,
    QuickReplyItem,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import FollowEvent, JoinEvent, MessageEvent, TextMessageContent

import senryu
import storage

app = Flask(__name__)
configuration = Configuration(access_token=os.environ["LINE_CHANNEL_ACCESS_TOKEN"])
handler = WebhookHandler(os.environ["LINE_CHANNEL_SECRET"])
storage.init_db()

HELP = """📜 川柳bot の使い方

・お題 … お題を出します
・川柳 古池や 蛙飛び込む 水の音
　… 句を投稿（音数を判定して記録）
・詠んで … botが一句詠みます
・いいね 3 … 3番の句にいいね
・ランキング … いいねが多い句
・一覧 … 最近の句

会話の中にうっかり 5・7・5 が混ざっていたら、勝手に見つけて記録します（「検出オフ」で止められます）。"""

QUICK = QuickReply(items=[
    QuickReplyItem(action=MessageAction(label=label, text=label))
    for label in ["お題", "詠んで", "ランキング", "一覧", "ヘルプ"]
])


@app.get("/")
def health():
    return "senryu bot is running"


@app.post("/callback")
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK"


# ---- helpers --------------------------------------------------------------

def room_id(source):
    """グループ・複数人トーク・1対1 のどれでも、トークごとのIDを返す。"""
    return getattr(source, "group_id", None) or getattr(source, "room_id", None) or source.user_id


def display_name(api, source):
    try:
        if source.type == "group":
            return api.get_group_member_profile(source.group_id, source.user_id).display_name
        if source.type == "room":
            return api.get_room_member_profile(source.room_id, source.user_id).display_name
        return api.get_profile(source.user_id).display_name
    except Exception:
        return "詠み人知らず"


def reply(api, token, *texts):
    msgs = [TextMessage(text=t) for t in texts[:5]]
    msgs[-1].quick_reply = QUICK
    api.reply_message(ReplyMessageRequest(reply_token=token, messages=msgs))


def format_rows(rows, empty):
    if not rows:
        return empty
    return "\n\n".join(f"【{r['no']}】{r['text']}\n　― {r['author']}　👍{r['likes']}" for r in rows)


# ---- events ---------------------------------------------------------------

@handler.add(JoinEvent)
def on_join(event):
    with ApiClient(configuration) as client:
        reply(MessagingApi(client), event.reply_token,
              "招待ありがとうございます！川柳botです🖌\nみんなで一句ずつ詠んでいきましょう。",
              HELP)


@handler.add(FollowEvent)
def on_follow(event):
    with ApiClient(configuration) as client:
        reply(MessagingApi(client), event.reply_token,
              "友だち追加ありがとうございます！🖌\nグループに招待すると、みんなで川柳を楽しめます。",
              HELP)


@handler.add(MessageEvent, message=TextMessageContent)
def on_message(event):
    raw = event.message.text.strip()
    text = unicodedata.normalize("NFKC", raw)  # 全角数字・全角スペースをそろえる
    src = event.source
    room = room_id(src)

    with ApiClient(configuration) as client:
        api = MessagingApi(client)

        if text in ("ヘルプ", "使い方", "help"):
            return reply(api, event.reply_token, HELP)

        if text == "お題":
            return reply(api, event.reply_token,
                         f"🎯 今日のお題は「{senryu.random_odai()}」\n\n"
                         "「川柳 〇〇 〇〇 〇〇」の形で投稿してください！")

        if text in ("詠んで", "一句", "bot詠んで"):
            return reply(api, event.reply_token, f"🖌 一句詠みます。\n\n{senryu.bot_senryu()}\n\n　― 川柳bot")

        m = re.match(r"^(川柳|せんりゅう|#川柳)\s*(.+)$", text, re.S)
        if m:
            poem = m.group(2).strip()
            author = display_name(api, src)
            no = storage.add_senryu(room, src.user_id, author, poem)
            return reply(api, event.reply_token,
                         f"【{no}】{poem}\n　― {author}\n\n{senryu.judge(poem)}\n"
                         f"気に入ったら「いいね {no}」")

        m = re.match(r"^(いいね|👍)\s*(\d+)$", text)
        if m:
            status, row = storage.vote(room, int(m.group(2)), src.user_id)
            msg = {
                "ok": lambda: f"👍 【{m.group(2)}】{row['text']} にいいねしました！",
                "dup": lambda: "その句にはもういいねしています。",
                "self": lambda: "自分の句にはいいねできません😉",
                "none": lambda: "その番号の句は見つかりませんでした。「一覧」で番号を確認できます。",
            }[status]()
            return reply(api, event.reply_token, msg)

        if text == "ランキング":
            return reply(api, event.reply_token,
                         "🏆 いいねランキング\n\n" + format_rows(storage.ranking(room), "まだいいねされた句がありません。"))

        if text == "一覧":
            return reply(api, event.reply_token,
                         "📜 最近の句\n\n" + format_rows(storage.recent(room), "まだ句がありません。「お題」から始めてみましょう！"))

        if text in ("検出オン", "検出オフ"):
            on = text == "検出オン"
            storage.set_detect(room, on)
            return reply(api, event.reply_token,
                         "🔍 会話の中の川柳を見つけます。" if on else "🔕 川柳の自動検出を止めました。")

        # どのコマンドでもない普通の発言 → 5・7・5 になっていないか調べる
        if storage.detect_enabled(room):
            found = senryu.find_575(raw)
            if found:
                author = display_name(api, src)
                poem = "　".join(found)
                no = storage.add_senryu(room, src.user_id, author, poem, detected=True)
                return reply(api, event.reply_token,
                             f"🎉 川柳を検出しました！\n\n【{no}】{poem}\n　― {author}\n\n"
                             f"いいと思ったら「いいね {no}」")
        # 1対1トークで何にも当たらなければヘルプを案内
        if src.type == "user":
            return reply(api, event.reply_token, "「ヘルプ」と送ると使い方を表示します。")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
