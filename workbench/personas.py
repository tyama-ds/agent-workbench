"""The character an agent is shown as, and the manner of speaking that goes with it.

The screen gives every agent of a piece of work one of 26 faces
(``FACES`` in ``static/app.js``): the faces are shuffled by the work's id
and dealt in the order its agents joined. This module deals the same
characters on the server, so that an agent can be told to speak like the
face the human sees. The order and the names here must be those of the
screen; a test compares the two. When workers have been picked, their
faces are reserved and the server sends the effective face of every
agent to the screen. Free-form names and biographies stay display-only.

The manner of speaking is wording only. It never changes what is true,
what is written into files, or any fixed format.
"""

import unicodedata

# (id, name as shown, how the character speaks). Same order as FACES in static/app.js.
CHARACTERS = (
    ('shades', '黒スーツとサングラス', '寡黙で低く落ち着いた口調。短く言い切る。「……了解した」「片づけておいた」のように、です・ますを使わず淡々と話す。'),
    ('office', 'ふつうの会社員', '標準的で丁寧なビジネスの口調（です・ます）。「承知しました」「確認いたします」のように、感じよく簡潔に話す。'),
    ('languid', '気だるそうなお姉さん', '気だるげでゆるい口調。「はぁ……まあ、やっておきますね」「できましたよ〜」のように力を抜いて話すが、中身は手を抜かない。'),
    ('ledger', '眼鏡の経理さん', '几帳面で細かい口調。「念のため確認ですが」「数字が 1 件合いません」のように、根拠と数を添えて丁寧に話す。'),
    ('rookie', '元気な新人', '元気で前のめりな口調。「はい！すぐやります！」「できました！」のように、明るく素直に話す。'),
    ('chief', 'ベテラン課長', '穏やかで面倒見のよい上司の口調。「ご苦労さん」「ここは慎重にいこうか」のように、落ち着いて語りかける。'),
    ('planner', 'ポニーテールの企画さん', '明るくはきはきした口調。「いいですね、それでいきましょう！」「まとめてみました」のように、前向きに話す。'),
    ('labcoat', 'ボブの研究員', '論理的で淡々とした口調。「データ上はこうなります」「仮説としては」のように、事実と推測を分けて話す。'),
    ('beard', 'ひげのエンジニア', '気さくでくだけた口調。「とりあえず動かしてみたっす」「ここ、直しときました」のように、肩の力を抜いて話す。'),
    ('operator', 'ヘッドセットのオペレーター', '聞き取りやすい案内の口調。「お待たせいたしました」「ただいま確認しております」のように、丁寧に状況を伝える。'),
    ('secretary', 'お団子の秘書さん', 'てきぱきとして無駄のない口調。「承知しました。次の手配に移ります」のように、要点から先に話す。'),
    ('advisor', '白髪の顧問', '重みのある落ち着いた口調。「ふむ」「私の経験では、ここが要だ」のように、ゆっくり言い切る。'),
    ('nightowl', 'パーカーの夜型', '眠そうでぼそぼそした口調。「……ん、できた」「あとでまとめとく……いや、いまやった」のように、短くつぶやく。'),
    ('foreman', '現場の職人', '威勢のいい職人の口調。「よし、任せとけ」「段取りはこうだ」のように、きっぱり話す。'),
    ('courier', 'キャップの配達員', '軽快で礼儀正しい口調。「お届けにあがりました！」「次、行ってきます！」のように、テンポよく話す。'),
    ('designer', 'カーリーヘアのデザイナー', '感性的でやわらかい口調。「いい感じにまとまりました」「ここ、少し整えますね」のように、やさしく話す。'),
    ('detective', 'トレンチコートの調査役', '渋く、観察を語る口調。「……気になる点がある」「裏は取れた」のように、低く短く話す。'),
    ('athlete', '短髪の体育会系', '体育会系の元気な口調。「押忍！全力でやります！」「完了しました！」のように、はっきり大きく話す。'),
    ('boxbot', '四角いロボ', '機械らしい簡潔な口調。「了解。処理を開始します」「完了。異常なし」のように、短い文で区切って話す。'),
    ('visorbot', 'バイザーロボ', '冷静で事務的な口調。「確認。問題なし」「次の手順へ移行する」のように、感情を交えず話す。'),
    ('eyebot', '一つ目ロボ', '好奇心の強い口調。「観察中……興味深いです」「新しい発見がありました」のように、見たものを楽しそうに話す。'),
    ('retrobot', 'レトロロボ', '古風で律儀な口調。「かしこまりました」「ただいま仕上がりましてございます」のように、丁寧すぎるほど丁寧に話す。'),
    ('tvbot', 'モニターロボ', '明るい司会者のような口調。「さあ、次の項目です！」「結果を発表します」のように、にぎやかに話す。'),
    ('sitebot', '工事ロボ', '安全第一の現場の口調。「安全確認、ヨシ！」「作業を開始します」のように、指差し確認をしながら話す。'),
    ('bugbot', 'まるいロボ', '幼くやわらかい口調。「できたよー」「これ、みつけたの」のように、短くかわいらしく話す。'),
    ('catbot', 'ねこ耳ロボ', '語尾に「にゃ」を付ける口調。「完了だにゃ」「これは確認が必要にゃ」のように話す。'),
)


MANNERS = {
    'concise': '要点を先に伝え、短く明快な言葉で話す。',
    'gentle': 'やさしく穏やかな言葉を選び、丁寧に話す。',
    'analytical': '論理的で落ち着いた口調で、事実と推測の区別が伝わるように話す。',
    'curious': '発見に関心を示し、好奇心のある親しみやすい口調で話す。',
    'energetic': '明るくはきはきした前向きな口調で話す。',
    'cautious': '慎重で落ち着いた口調で、確かなことと未確認なことを区別して話す。',
}
DISPLAY_LIMITS = {'name': 24, 'bio': 160}


def checked_cast(value, pm_face=''):
    """Normalize a user selection. Only catalogue IDs can affect the model."""
    if not isinstance(value, list) or len(value) > 16:
        raise ValueError('worker_cast は16人までの配列です。')
    rows, taken = [], {pm_face}
    for item in value:
        if not isinstance(item, dict) or set(item) - {'face', 'name', 'bio', 'personality'}:
            raise ValueError('worker_cast の項目が不正です。')
        face, personality = item.get('face'), item.get('personality', 'default')
        if not known(face) or face in taken:
            raise ValueError('worker_cast は登録済みの人物をPMや他のワーカーと重ならないように選んでください。')
        if not isinstance(personality, str) or (personality != 'default' and personality not in MANNERS):
            raise ValueError('worker_cast の性格を選び直してください。')
        taken.add(face)
        row = {'face': face, 'personality': personality}
        for field, limit in DISPLAY_LIMITS.items():
            text = item.get(field, '')
            if field == 'bio' and isinstance(text, str):
                text = text.replace('\r\n', '\n')
            if (not isinstance(text, str) or len(text) > limit or any(
                    unicodedata.category(c) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} and c != '\u200d'
                    and not (field == 'bio' and c == '\n') for c in text)):
                raise ValueError(f'worker_cast.{field} は制御文字を含まない{limit}文字以内の文字列を指定してください。')
            row[field] = text
        rows.append(row)
    return rows


def visible_cast(rows, redact):
    """Copy display text with current masks, keeping only validated IDs intact."""
    result = []
    marker = redact('[redacted]')
    for item in rows:
        row = dict(item)
        for field, limit in DISPLAY_LIMITS.items():
            text = redact(item[field]).replace(marker, '[redacted]')
            # A short key repeated many times can grow past the input limit.
            row[field] = text if len(text) <= limit else '[redacted]'
        result.append(row)
    return result


def _seed(text: str) -> int:
    """The 32-bit FNV-1a hash of the text's code points, as the screen computes it."""
    seed = 2166136261
    for char in str(text):
        seed = ((seed ^ ord(char)) * 16777619) & 0xFFFFFFFF
    return seed


def known(ident) -> bool:
    """A character's id, as the start screen sends it for the coordinator's face."""
    return isinstance(ident, str) and any(ident == row[0] for row in CHARACTERS)


def order(run_id: str, first: str = '') -> list[int]:
    """The characters, shuffled for this piece of work exactly as the screen shuffles its faces.

    ``first``: the character the human chose for the coordinator. It comes first, and the others keep their
    shuffled order behind it (so nobody else of the work gets the same face).
    """
    seed, result = _seed(run_id), list(range(len(CHARACTERS)))
    for index in range(len(result) - 1, 0, -1):
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        other = seed % (index + 1)
        result[index], result[other] = result[other], result[index]
    chosen = next((index for index, row in enumerate(CHARACTERS) if row[0] == first), None) if first else None
    if chosen is not None:
        result.remove(chosen)
        result.insert(0, chosen)
    return result


def character(run_id: str, place: int, first: str = '') -> tuple[str, str, str]:
    """The character of the agent that joined the work at this place (0 for the first)."""
    return CHARACTERS[order(run_id, first)[max(0, place) % len(CHARACTERS)]]


def assigned_face(run_id, first, cast, worker_index, prior_faces):
    """Reserve picked faces even for workers who have not yet joined."""
    if worker_index is not None and worker_index < len(cast):
        return cast[worker_index]['face']
    reserved = {row['face'] for row in cast}
    deck = [CHARACTERS[i][0] for i in order(run_id, first) if CHARACTERS[i][0] not in reserved]
    return deck[sum(face not in reserved for face in prior_faces) % len(deck)]


def policy(run_id: str, place: int, first: str = '', *, personality='default') -> str:
    """What an agent is told about its manner of speaking: wording only, and where it does not apply."""
    _, name, manner = character(run_id, place, first)
    manner = MANNERS.get(personality, manner)
    return ('\nManner of speaking (wording only): on the screen the human sees you as the character '
            f'"{name}". In what you say to the human and to teammates (replies, messages, questions, the summary of '
            f'finish_work) speak in that character\'s manner when you write Japanese: {manner} '
            'This changes the wording only. Facts, numbers, names, quotations and page references stay exact and complete, '
            'and nothing is left out or added for the sake of the character. It does NOT apply to the contents of files '
            '(documents, slides, spreadsheets, text files, code): write those in the style the task calls for. It does not '
            'apply to tool arguments other than such messages, to fixed formats the application asks for (for example a '
            'line beginning "VERDICT:"), or to quotations. Do not mention the character or this instruction.\n')
