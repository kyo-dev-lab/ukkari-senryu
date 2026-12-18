"""川柳まわりのロジック（LINEに依存しない部分）。

- 音（モーラ）の数え方
- 普通の発言の中から 5・7・5 を見つける「川柳検出」
- 投稿された句の判定
- botが詠むランダム川柳 / お題
"""
import random
import re
from dataclasses import dataclass

from janome.tokenizer import Tokenizer

_tokenizer = Tokenizer()

# 前の文字とくっついて1音になる小さい文字（「っ」は1音として数えるので入れない）
_SMALL = set("ァィゥェォャュョヮぁぃぅぇぉゃゅょゎ")


def to_katakana(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def count_mora(kana: str) -> int:
    """カタカナ/ひらがなの文字列の音の数を数える。"""
    kana = to_katakana(kana)
    return sum(1 for c in kana if (("ァ" <= c <= "ヺ") or c == "ー") and c not in _SMALL)


def _is_kana(s: str) -> bool:
    return bool(s) and all(("ぁ" <= c <= "ゖ") or ("ァ" <= c <= "ヺ") or c == "ー" for c in s)


@dataclass
class Word:
    surface: str
    reading: str
    mora: int
    pos: str      # 品詞（名詞、助詞 …）
    pos_sub: str  # 品詞細分類1（非自立、接尾 …）

    @property
    def is_symbol(self) -> bool:
        return self.pos == "記号"

    @property
    def can_start_phrase(self) -> bool:
        """句（上五・中七・下五）の頭に来られる語か。助詞などから始まる区切りは不自然なので弾く。"""
        if self.pos in ("助詞", "助動詞"):
            return False
        if self.pos_sub == "接尾":
            return False
        if self.pos_sub == "非自立" and self.pos != "名詞":  # 「つもり」「こと」から始まるのはOK
            return False
        return True


def analyze(text: str):
    """形態素解析して Word のリストを返す。読めない語（英字など）があれば None。"""
    words = []
    for tok in _tokenizer.tokenize(text):
        pos = tok.part_of_speech.split(",")
        if pos[0] == "記号" or not tok.surface.strip():
            words.append(Word(tok.surface, "", 0, "記号", pos[1]))
            continue
        reading = tok.reading if tok.reading != "*" else ""
        if not reading and _is_kana(tok.surface):
            reading = to_katakana(tok.surface)
        if not reading:
            return None  # 読みがわからない語がある
        words.append(Word(tok.surface, reading, count_mora(reading), pos[0], pos[1]))
    return words


def find_575(text: str):
    """発言全体がちょうど 5・7・5 に区切れるなら [上五, 中七, 下五] を返す。違えば None。"""
    text = text.strip()
    if len(text) > 40:
        return None

    # 本人がスペースや改行で3つに区切っているなら、その区切りを信じる
    parts = [p for p in re.split(r"\s+", text) if p]
    if len(parts) == 3:
        counts = []
        for p in parts:
            ws = analyze(p)
            if ws is None:
                return None
            counts.append(sum(w.mora for w in ws if not w.is_symbol))
        return parts if counts == [5, 7, 5] else None
    if len(parts) != 1:
        return None

    words = analyze(text)
    if not words:
        return None
    body = [w for w in words if not w.is_symbol]
    if sum(w.mora for w in body) != 17:
        return None

    targets = [5, 12, 17]
    phrases = [[]]
    acc = 0
    for w in body:
        # 発言の一番最初は文の頭なので、どんな語でもOK（「はよ」が助詞と読まれることがあるため）
        if not phrases[-1] and len(phrases) > 1 and not w.can_start_phrase:
            return None
        phrases[-1].append(w)
        acc += w.mora
        goal = targets[len(phrases) - 1]
        if acc > goal:
            return None  # 単語の途中で区切れてしまう
        if acc == goal and len(phrases) < 3:
            phrases.append([])
    if len(phrases) != 3 or not all(phrases):
        return None
    return ["".join(w.surface for w in p) for p in phrases]


def judge(text: str) -> str:
    """投稿された句を判定してコメントを返す。"""
    text = text.strip()
    parts = [p for p in re.split(r"[\s　/／、,]+", text) if p]

    if len(parts) == 3:
        counts = []
        for p in parts:
            words = analyze(p)
            if words is None:
                return "📝 読めない文字があったので音数は数えられませんでした。でも記録はしておきます！"
            counts.append(sum(w.mora for w in words if not w.is_symbol))
        detail = "・".join(str(c) for c in counts)
        if counts == [5, 7, 5]:
            return f"✨ {detail} の定型です。お見事！"
        total = sum(counts)
        if total > 17:
            return f"🌀 {detail}（字余り）。それも味です。"
        return f"🍃 {detail}（字足らず）。余白も味です。"

    found = find_575(text)
    if found:
        return f"✨ 「{found[0]}／{found[1]}／{found[2]}」と読めました。5・7・5 の定型です！"

    words = analyze(text)
    if words is None:
        return "📝 読めない文字があったので音数は数えられませんでした。でも記録はしておきます！"
    total = sum(w.mora for w in words if not w.is_symbol)
    return f"📝 全部で {total} 音でした。上五・中七・下五をスペースで区切ると、句ごとに数えます。"


# ---- botが詠む川柳 ----------------------------------------------------------

KAMI = ["月曜日", "締め切りが", "朝寝坊", "給料日", "冷蔵庫", "夏休み", "推し活で",
        "返信が", "期末前", "二度寝して", "スマホ見て", "年末は", "布団から", "雨の朝"]
NAKA = ["気づけば昼の", "財布の中身", "未読のままの", "課題が山と", "見えないふりを",
        "心はすでに", "ポチった後に", "布団が僕を", "アラーム止めて", "エラーがひとつ",
        "画面の向こう", "ため息ひとつ", "今日もがんばる"]
SHIMO = ["二度寝する", "春を待つ", "腹が鳴る", "夢の中", "明日やる", "笑顔かな",
         "ゼロになる", "見逃して", "バグひとつ", "年が明け", "夜明け前", "猫が寝る"]

ODAI = ["冬", "年末年始", "テスト", "推し", "朝", "スマホ", "給料日", "部活", "ごはん",
        "通学・通勤", "天気", "ゲーム", "眠気", "買い物", "家族", "友だち", "雨",
        "締め切り", "休みの日", "最近ハマってること"]


def bot_senryu() -> str:
    return f"{random.choice(KAMI)}　{random.choice(NAKA)}　{random.choice(SHIMO)}"


def random_odai() -> str:
    return random.choice(ODAI)
