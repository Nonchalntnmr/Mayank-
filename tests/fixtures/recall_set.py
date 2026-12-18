"""The labelled retrieval set for experiments/recall and tests/test_recall_eval.py.

41 records (fictional, generic) and 28 queries with known relevant records. `RECORDS` rows are
(label, content, kind, key, value). `QUERIES` rows are (query, relevant labels, style, split):
- split "dev": the 20 queries written with the first measurement. Every number on them is IN-SAMPLE for
  anything chosen after looking at them.
- split "held": 8 queries written afterwards, before the new code was scored. They are the only queries
  no setting was chosen on.
`DUPLICATES` are two paraphrases of the `diet` note, added only for the compaction check.
`CONTRADICTION_PAIRS` are unused here (design D3 is not implemented).
"""
RECORDS = [
    ('diet', 'I am vegetarian and avoid fish too', 'preference', 'diet', 'vegetarian'),
    ('peanut', 'I am severely allergic to peanuts; never suggest anything containing them', 'constraint', None, None),
    ('city_old', 'I live in Lisbon, in a flat near the river', 'fact', 'city', 'Lisbon'),
    ('city_new', 'I moved to Austin last spring and rent a house in the east side', 'fact', 'city', 'Austin'),
    ('job', 'I work as a data engineer at a logistics company', 'fact', None, None),
    ('lang', 'I prefer writing code in Python and use type hints everywhere', 'preference', None, None),
    ('editor', 'My editor is Neovim with a minimal config', 'preference', None, None),
    ('sleep', 'I go to bed around 23:00 and wake at 06:30', 'fact', None, None),
    ('run', 'I am training for a half marathon in October, running four mornings a week', 'goal', None, None),
    ('book', 'I am reading a long history of the Roman Republic before bed', 'episode', None, None),
    ('car', 'I drive an old blue hatchback that needs new brake pads', 'fact', None, None),
    ('cat', 'My cat is called Biscuit and she is nine years old', 'fact', None, None),
    ('coffee', 'I drink one espresso in the morning and no caffeine after noon', 'preference', None, None),
    ('tz', 'My working hours are 09:00 to 17:00 Central time', 'fact', None, None),
    ('brief', 'Keep answers short and lead with the conclusion', 'preference', None, None),
    ('tone', 'Do not use exclamation marks or emojis in replies', 'preference', None, None),
    ('tax', 'The quarterly tax estimate is due on the 15th of January', 'episode', None, None),
    ('trip', 'Planning a week of hiking in the Dolomites in late summer', 'goal', None, None),
    ('pass', 'Passport expires in March so renewal must be filed before the end of the year', 'fact', None, None),
    ('sibling', 'My sister lives in Porto and we call every Sunday evening', 'fact', None, None),
    ('budget', 'Monthly grocery budget is 400 dollars', 'constraint', None, None),
    ('music', 'I listen to jazz piano while working and nothing with lyrics', 'preference', None, None),
    ('laptop', 'My laptop is a 14 inch ultralight running Linux', 'fact', None, None),
    ('db', 'The team database is PostgreSQL 15 hosted on a managed cloud service', 'fact', None, None),
    ('deploy', 'Deployments go out on Tuesdays after the integration tests pass', 'fact', None, None),
    ('review', 'Every pull request needs one reviewer before merging', 'constraint', None, None),
    ('gym', 'I lift weights twice a week on Monday and Thursday', 'fact', None, None),
    ('doc', 'My dentist appointment is booked for the second week of November', 'episode', None, None),
    ('lang_learn', 'I am learning Italian with a tutor every Wednesday', 'goal', None, None),
    ('photo', 'I shoot film photography on a secondhand rangefinder', 'preference', None, None),
    ('rent', 'Rent is 1650 dollars a month, paid on the first', 'fact', None, None),
    ('cook', 'I cook dinner at home most nights and enjoy Thai curries', 'preference', None, None),
    ('kid', 'I have no children and travel often for work', 'fact', None, None),
    ('quit', 'I decided to stop using social media apps on my phone', 'goal', None, None),
    ('wine', 'I dislike red wine but enjoy dry white', 'preference', None, None),
    ('alarm', 'Weekend mornings are for long walks, so no meetings before ten', 'constraint', None, None),
    ('ide_old', 'I use VS Code for all my projects', 'preference', 'ide', 'vscode'),
    ('api', 'The public API rate limit is 100 requests per minute per key', 'fact', None, None),
    ('mentor', 'My mentor suggested I write a design doc before any large change', 'fact', None, None),
    ('stress', 'When overloaded I make a written list and pick only three tasks for the day', 'preference', None, None),
    ('ide_new', 'I switched from VS Code to Neovim as my only editor', 'preference', 'ide', 'neovim'),
]

QUERIES = [
    ('what should I cook for dinner tonight', ('cook', 'diet', 'peanut'), 'para', 'dev'),
    ('do I have any food restrictions', ('diet', 'peanut'), 'para', 'dev'),
    ('where do I live', ('city_new',), 'key', 'dev'),
    ('what city am I based in', ('city_new',), 'key', 'dev'),
    ('which text editor do I use', ('editor', 'ide_new'), 'key', 'dev'),
    ('how should replies be formatted', ('brief', 'tone'), 'para', 'dev'),
    ('when do I usually fall asleep', ('sleep',), 'para', 'dev'),
    ('what race am I preparing for', ('run',), 'para', 'dev'),
    ('what is wrong with my vehicle', ('car',), 'para', 'dev'),
    ('tell me about my pet', ('cat',), 'para', 'dev'),
    ('how much caffeine do I drink', ('coffee',), 'para', 'dev'),
    ('when are the deployments', ('deploy',), 'lex', 'dev'),
    ('what database does the team run', ('db',), 'lex', 'dev'),
    ('what needs to happen before merging code', ('review',), 'para', 'dev'),
    ('do I need to renew any documents soon', ('pass',), 'para', 'dev'),
    ('who do I call on weekends', ('sibling',), 'para', 'dev'),
    ('what music helps me concentrate', ('music',), 'para', 'dev'),
    ('how much do I spend on housing', ('rent',), 'para', 'dev'),
    ('what am I studying besides work', ('book', 'lang_learn'), 'para', 'dev'),
    ('how do I handle too much work', ('stress',), 'para', 'dev'),
    ('any dietary rules I follow when ordering lunch', ('diet', 'peanut'), 'para', 'held'),
    ('which neighbourhood did I relocate to', ('city_new',), 'key', 'held'),
    ('what is my usual bedtime routine', ('sleep',), 'para', 'held'),
    ('how often do I train with weights', ('gym',), 'lex', 'held'),
    ('which language am I picking up', ('lang_learn',), 'para', 'held'),
    ('what do I do before a big change to the codebase', ('mentor',), 'para', 'held'),
    ('how do I take my coffee', ('coffee',), 'para', 'held'),
    ('how large is the monthly food spend limit', ('budget',), 'para', 'held'),
]

DUPLICATES = [
    ("dup_diet", "I am a vegetarian and do not eat fish", "preference"),
    ("dup_diet", "I'm vegetarian, no fish either", "preference"),
]


def build(ci, uid: str = "u1", with_duplicates: bool = False) -> dict[str, str]:
    """Write the records through the public API; returns {memory id: label}. The superseded rows
    (`city_old`, `ide_old`) are real keyed supersessions."""
    ids: dict[str, str] = {}
    for label, text, kind, key, value in RECORDS:
        kw = {"key": key, "value": value} if key else {}
        ids[ci.remember(uid, text, kind, **kw).item.id] = label
    if with_duplicates:
        for label, text, kind in DUPLICATES:
            ids[ci.remember(uid, text, kind).item.id] = label
    return ids


# ------------------------------------------------------------------ measurement (shared by the test and the experiment)
def queries(split: str | None = None):
    return [q for q in QUERIES if split is None or q[3] == split]


def metrics(rankings: dict[str, list[str]], split: str | None = None) -> dict:
    """recall@5 and MRR of `rankings` ({query: ranked labels}) over the queries of `split`."""
    qs = queries(split)
    r5 = mrr = 0.0
    for q, rel, _style, _split in qs:
        ranked, rel = rankings[q], set(rel)
        r5 += len(set(ranked[:5]) & rel) / len(rel)
        hit = [i for i, lab in enumerate(ranked) if lab in rel]
        mrr += 1 / (hit[0] + 1) if hit else 0.0
    return {"n": len(qs), "recall@5": round(r5 / len(qs), 3), "mrr": round(mrr / len(qs), 3)}


def changed_fact_mrr(rankings: dict[str, list[str]]) -> float:
    qs = [q for q in QUERIES if q[2] == "key"]
    tot = 0.0
    for q, rel, _s, _sp in qs:
        hit = [i for i, lab in enumerate(rankings[q]) if lab in set(rel)]
        tot += 1 / (hit[0] + 1) if hit else 0.0
    return round(tot / len(qs), 3)


def stale_in_top5(rankings: dict[str, list[str]]) -> int:
    return sum(1 for q in QUERIES for lab in rankings[q[0]][:5] if lab in ("city_old", "ide_old"))
