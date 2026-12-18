"""ローカルで動作確認するためのテスト。 python -m pytest か python test_senryu.py で実行。"""
from senryu import KAMI, NAKA, SHIMO, analyze, count_mora, find_575, judge


def mora(text):
    return sum(w.mora for w in analyze(text) if not w.is_symbol)


def test_count_mora():
    assert count_mora("きゅうりょうび") == 5
    assert count_mora("ラーメン") == 4
    assert count_mora("がっこう") == 4


def test_phrase_bank():
    for p in KAMI + SHIMO:
        assert mora(p) == 5, p
    for p in NAKA:
        assert mora(p) == 7, p


def test_detect():
    assert find_575("古池や蛙飛び込む水の音") is not None
    assert find_575("今日はいい天気ですね") is None
    # 「はよ」が助詞と読まれても検出できる
    assert find_575("はよおきろ　ディスコこないと　ぶちころす") is not None
    assert find_575("はよおきろディスコこないとぶちころす") is not None
    # 改行で区切った句も検出できる
    assert find_575("古池や\n蛙飛び込む\n水の音") is not None
    # 区切りが 5・7・5 でなければ検出しない
    assert find_575("古池や 蛙 飛び込む水の音") is None


if __name__ == "__main__":
    test_count_mora()
    test_phrase_bank()
    test_detect()
    for t in ["古池や蛙飛び込む水の音", "古池や 蛙飛び込む 水の音",
              "柿食えば鐘が鳴るなり法隆寺", "明日からダイエットするつもりだよ",
              "課題やる 明日の僕が きっとやる", "おはよう"]:
        print(t, "→", find_575(t), "|", judge(t))
    print("all ok")
