"""Writing requests with requirements a program can check, for measuring writing that is checked before it is trusted.

Written for this kernel. Each request states its requirements the way a person would, and carries the hidden list of
them (`checks`), written by hand. The hidden checks score every text, whatever MAYANK itself read from the request,
so a requirement its reader misses still counts against it. HELDOUT holds other phrasings of the same kinds of
requirement, used only to measure the reader, never to tune it.
"""
from __future__ import annotations


def W(op, n):
    return {"kind": "words", "op": op, "n": n}


def S(op, n):
    return {"kind": "sentences", "op": op, "n": n}


def I(op, n):
    return {"kind": "items", "op": op, "n": n}


def inc(t):
    return {"kind": "include", "text": t}


def exc(t):
    return {"kind": "exclude", "text": t}


TASKS: list[dict] = [
    {"id": "backpack", "request": "Write a product description for a waterproof hiking backpack in under 60 words. Mention \"lifetime warranty\" and don't use exclamation marks.",
     "checks": [W("<=", 59), inc("lifetime warranty"), exc("!")]},
    {"id": "decline_meeting", "request": "Draft a three-sentence email to a colleague declining Friday's meeting. End with a question.",
     "checks": [S("==", 3), {"kind": "ends", "text": "?"}]},
    {"id": "backups", "request": "Give me exactly 4 bullet points on why to back up a laptop, each bullet no more than 8 words.",
     "checks": [I("==", 4), {"kind": "item_words", "op": "<=", "n": 8}]},
    {"id": "bakery_tweet", "request": "Write a tweet announcing our new bakery opening. Keep it under 200 characters, include #freshbread, and no emojis.",
     "checks": [{"kind": "chars", "op": "<=", "n": 199}, inc("#freshbread"), {"kind": "no_emoji"}]},
    {"id": "walking_meetings", "request": "Summarize the benefits of walking meetings in exactly two sentences, without using the word \"productivity\".",
     "checks": [S("==", 2), exc("productivity")]},
    {"id": "six_words", "request": "Write a six-word story about a lost umbrella.",
     "checks": [W("==", 6)]},
    {"id": "pianist_bio", "request": "Write a short bio for a jazz pianist named Lena Ortiz in at most 50 words, starting with \"Lena Ortiz\".",
     "checks": [W("<=", 50), {"kind": "starts", "text": "Lena Ortiz"}]},
    {"id": "library_welcome", "request": "Write a two-paragraph welcome note for new library members. Mention \"late fees\" and keep it under 120 words.",
     "checks": [{"kind": "paragraphs", "op": "==", "n": 2}, inc("late fees"), W("<=", 119)]},
    {"id": "firewall", "request": "Explain what a firewall does in one sentence of no more than 25 words, all in lowercase.",
     "checks": [S("==", 1), W("<=", 25), {"kind": "lowercase"}]},
    {"id": "sleep_tips", "request": "List 5 tips for better sleep as bullet points. Don't mention \"caffeine\" or \"alcohol\".",
     "checks": [I("==", 5), exc("caffeine"), exc("alcohol")]},
    {"id": "bike_slogan", "request": "Write a slogan for a bike repair shop: at most 8 words, no exclamation points, and include the word \"wheel\".",
     "checks": [W("<=", 8), exc("!"), inc("wheel")]},
    {"id": "rain_poem", "request": "Write a short poem about rain in exactly three lines, with no capital letters.",
     "checks": [{"kind": "lines", "op": "==", "n": 3}, {"kind": "lowercase"}]},
    {"id": "late_order", "request": "Write an apology to a customer whose order arrived late, in 40 to 60 words, and end with the phrase \"Thank you for your patience.\"",
     "checks": [W(">=", 40), W("<=", 60), {"kind": "ends", "text": "Thank you for your patience."}]},
    {"id": "water_cycle", "request": "Describe the water cycle for a ten-year-old in exactly 3 sentences, avoiding the word \"evaporation\".",
     "checks": [S("==", 3), exc("evaporation")]},
    {"id": "job_headline", "request": "Write a job ad headline for a remote data analyst role, under 12 words, without the words \"rockstar\" or \"ninja\".",
     "checks": [W("<=", 11), exc("rockstar"), exc("ninja")]},
    {"id": "spanish_reasons", "request": "Give three reasons to learn Spanish as a numbered list, each reason at most 12 words.",
     "checks": [I("==", 3), {"kind": "item_words", "op": "<=", "n": 12}]},
    {"id": "thermostat", "request": "Describe a smart thermostat in no more than 100 characters, using no digits.",
     "checks": [{"kind": "chars", "op": "<=", "n": 100}, {"kind": "no_digits"}]},
    {"id": "marathon", "request": "Write a motivational message for a marathon runner, all in capital letters, under 20 words.",
     "checks": [{"kind": "uppercase"}, W("<=", 19)]},
    {"id": "certification_post", "request": "Write a LinkedIn post about finishing a certification. It must include #learning and #growth, be at least 50 words long, and contain no emojis.",
     "checks": [inc("#learning"), inc("#growth"), W(">=", 50), {"kind": "no_emoji"}]},
    {"id": "compound_interest", "request": "Write a single paragraph explaining compound interest, between 60 and 80 words, without the word \"money\".",
     "checks": [{"kind": "paragraphs", "op": "==", "n": 1}, W(">=", 60), W("<=", 80), exc("money")]},
    {"id": "plant_reminder", "request": "Write a short reminder text to water the plants that starts with \"Hey\" and is under 15 words.",
     "checks": [{"kind": "starts", "text": "Hey"}, W("<=", 14)]},
    {"id": "manager_advice", "request": "Write four lines of advice for first-time managers, one per line, each line under 10 words.",
     "checks": [{"kind": "lines", "op": "==", "n": 4}, {"kind": "item_words", "op": "<=", "n": 9}]},
    {"id": "mentor_thanks", "request": "Write a thank-you note to a mentor in exactly 50 words.",
     "checks": [W("==", 50)]},
    {"id": "returns_faq", "request": "Write an FAQ answer to \"Can I return opened items?\" in two sentences, mentioning \"30 days\" and ending with a period.",
     "checks": [S("==", 2), inc("30 days"), {"kind": "ends", "text": "."}]},
]

# Other phrasings, for the reader only (no model sees these): how much of what a person states does it catch?
HELDOUT: list[dict] = [
    {"request": "Keep the summary below 40 words and leave out the term \"synergy\".", "checks": [W("<=", 39), exc("synergy")]},
    {"request": "I need a toast for my sister's wedding, no longer than 90 words, that mentions \"Paris\".", "checks": [W("<=", 90), inc("Paris")]},
    {"request": "Can you write 3 bullet points about composting?", "checks": [I("==", 3)]},
    {"request": "A haiku about winter please, in lowercase only.", "checks": [{"kind": "lowercase"}]},
    {"request": "Write a cover letter opening of at least 80 words that starts with \"Dear Hiring Manager\".",
     "checks": [W(">=", 80), {"kind": "starts", "text": "Dear Hiring Manager"}]},
    {"request": "Write a product name tagline, five words max, no hashtags.", "checks": [W("<=", 5), exc("#")]},
    {"request": "Explain recursion in two short paragraphs without using the word \"function\".",
     "checks": [{"kind": "paragraphs", "op": "==", "n": 2}, exc("function")]},
    {"request": "Write an out-of-office reply in fewer than 30 words that ends with \"Best, Sam\".", "checks": [W("<=", 29), {"kind": "ends", "text": "Best, Sam"}]},
    {"request": "Give me a 4-item list of beach essentials, every item under 5 words.", "checks": [I("==", 4), {"kind": "item_words", "op": "<=", "n": 4}]},
    {"request": "Write a riddle that ends with a question mark and has exactly two sentences.", "checks": [{"kind": "ends", "text": "?"}, S("==", 2)]},
    {"request": "Post-length: max 280 characters, include #python, no emoji.", "checks": [{"kind": "chars", "op": "<=", "n": 280}, inc("#python"), {"kind": "no_emoji"}]},
    {"request": "Write a fortune cookie message of no more than 12 words, without exclamation marks.", "checks": [W("<=", 12), exc("!")]},
    {"request": "Describe Mars in a single sentence with no numbers or digits.", "checks": [S("==", 1), {"kind": "no_digits"}]},
    {"request": "Write the opening line of a mystery novel; it must mention \"the lighthouse\" and be under 25 words.",
     "checks": [inc("the lighthouse"), W("<=", 24)]},
    {"request": "Write five rules for a book club, as a bulleted list.", "checks": [I("==", 5)]},
    {"request": "Shout a team cheer in all caps, at most ten words.", "checks": [{"kind": "uppercase"}, W("<=", 10)]},
]

# Written after the reader was fixed on HELDOUT, and measured once without changing it.
HELDOUT_V2: list[dict] = [
    {"request": "Write a limerick about a cat, five lines, no exclamation marks.", "checks": [{"kind": "lines", "op": "==", "n": 5}, exc("!")]},
    {"request": "Give me a two-sentence pitch for a podcast about gardening that mentions \"weekly episodes\".", "checks": [S("==", 2), inc("weekly episodes")]},
    {"request": "Summarize this in 30 words or less: the meeting moved to Tuesday and lunch is provided.", "checks": [W("<=", 30)]},
    {"request": "Draft a text message inviting friends to a picnic; keep it below 160 characters and do not use the word \"party\".",
     "checks": [{"kind": "chars", "op": "<=", "n": 159}, exc("party")]},
    {"request": "Write an Instagram caption with the hashtags #sunset and #beach, and no more than 20 words.", "checks": [inc("#sunset"), inc("#beach"), W("<=", 20)]},
    {"request": "Write a dedication for a book, starting with the words \"For my mother\", in one sentence.",
     "checks": [{"kind": "starts", "text": "For my mother"}, S("==", 1)]},
    {"request": "Describe a sunrise in at least 3 sentences without the word \"orange\".", "checks": [S(">=", 3), exc("orange")]},
    {"request": "Write 6 bullet points listing camping gear, each one under 6 words.", "checks": [I("==", 6), {"kind": "item_words", "op": "<=", "n": 5}]},
    {"request": "Compose a goodbye message to a coworker; it should end with \"Stay in touch!\" and be no shorter than 25 words.",
     "checks": [{"kind": "ends", "text": "Stay in touch!"}, W(">=", 25)]},
    {"request": "Rewrite this sentence in lowercase letters only: Welcome To The Show.", "checks": [{"kind": "lowercase"}]},
    {"request": "Write a mission statement for a food bank, maximum 35 words.", "checks": [W("<=", 35)]},
    {"request": "Explain photosynthesis to a child in exactly four sentences and avoid the word \"chlorophyll\".", "checks": [S("==", 4), exc("chlorophyll")]},
    {"request": "Write a headline for a charity run, all uppercase, without digits.", "checks": [{"kind": "uppercase"}, {"kind": "no_digits"}]},
    {"request": "Write a three-paragraph story about a lighthouse keeper.", "checks": [{"kind": "paragraphs", "op": "==", "n": 3}]},
    {"request": "Write a product review for headphones that includes the phrase \"noise cancelling\" and is between 50 and 70 words.",
     "checks": [inc("noise cancelling"), W(">=", 50), W("<=", 70)]},
    {"request": "Give me a numbered list of 7 study tips.", "checks": [I("==", 7)]},
]
