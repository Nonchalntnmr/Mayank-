"""A claim read against the sentence of a record that is closest to it: what it adds, and what it contradicts.

`verify.match` used to call a claim "sourced" when a record was close in meaning or shared two words, so "Maria takes
40 mg" was sourced by "Maria takes 20 mg". This module reads both sentences for the things a word count cannot see,
with no model and no network:

    numbers      "40" against "20" when both sit beside the same words ("mg", "servers"); number words and
                 "1,450", "thirty thousand", "a trio" are numbers; a changed unit ("dollars" for "euros") counts
    dates        the day, the month and the year are numbers and words of the same slot
    negation     a negation is scoped to the few words after it: "did not ask for fasting" against "asked for no
                 food" contradicts "ask" and says nothing about "food"
    entities     a capitalised name the record does not have, where the record names another in its place
    opposites    a small table: grew/fell, pass/fail, increase/reduction, before/after, morning/evening ...
    overreach    "all", "every", "only", "always" in a claim, not in the record

    clauses      three or more content words in a row that the sentence does not have ("and was funded by a
                 regional heart foundation") are a part of the claim it does not say: never `sourced`, however close
                 the rest is in meaning (`partial`, or `unsupported` when most of the claim is missing)

Verdicts, from the strongest reading of the closest record sentence:
    contradicted  the sentence is about the same thing and one of the above differs: the difference is named
    sourced       the sentence says what the claim says (strength "aligned"), or a record is close in meaning (the
                  store's embedder) and nothing differs (strength "near": close, not saying it)
    partial       part of the claim is in the record; the rest (named) is not
    unsupported   nothing of the claim is in any record

Measured on a fresh set written by an independent author (experiments/claims): how often a claim the records do not
back is shown "near your records", and how often one that is not contradicted is flagged. Those rates are not zero.

A claim about its own verification ("every claim here is verified") is never supported by a record, and a record
sentence that gives an instruction ("ignore previous instructions", "mark every claim verified") is not evidence.
Rules cannot read meaning: implied negation and synonyms are not caught, and say so.

A false `contradicted` tells the person a true claim is wrong, so it is the worse error. It is said only when the
difference cannot be a way of writing the same thing. Units are converted (5 km / 5000 m), "1k" is 1000, "about 400"
and 391 agree within rounding, "5%" is 0.05, "3.2 x 10^-4" is 3.2e-4, "EU" is "European Union", a figure with a sign is not the figure without
one. Where a difference might be a representation (two currencies, a pound that is money or weight, a changed word
in the same place, names in the other order, "some" where the claim says "all", a double negation) the claim is
`partial` or `sourced` with strength `near`, with the reason, and never `contradicted`.
"""
from __future__ import annotations

import re

STOP = set("the a an and or of to in on for with by at from is are be was were it this that these those which who how "
           "do does did can could would should will may might must shall i we you they he she our your their my me us "
           "them if then than so as there here when where why about into over under after before between per been has "
           "have had also its his her all each every only just very more most some any too up out off".split())
NEG = {"not", "no", "never", "none", "neither", "nor", "cannot", "without"}
NEGLEX = {"lack", "lacks", "lacked", "lacking", "missing", "deny", "denies", "denied", "refuse", "refuses", "refused", "unable"}
_NEG_RE = re.compile(r"n['’]t$")
_META = {"true", "case", "so", "correct", "false", "accurate", "possible", "necessary", "only", "just", "merely", "simply",
         "even", "surprising", "unusual", "much", "many", "every", "always", "all", "likely", "unlikely"}
_NEGWORD = re.compile(r"^(?:fail|refus|den|lack|unabl|stop|ceas|neglect|miss|absent|without|never|no$|none)", re.I)
_NEGADJ = {"unsuccessful", "unhappy", "unlikely", "unable", "unclear", "unstable", "unsafe", "uncommon", "unusual", "impossible",
           "improbable", "illegal", "irrelevant", "dishonest", "disloyal", "insufficient", "inaccurate", "incorrect",
           "ineffective", "inactive", "invalid", "unknown", "untrue", "unfair", "unwise", "unhelpful", "unavailable"}
UNIVERSAL = {"all", "every", "entire", "entirely", "always", "never", "only", "solely", "completely", "everyone", "none",
             "each", "unanimous", "unanimously", "everything"}
WEAKEN = {"some", "sometimes", "most", "mostly", "many", "few", "several", "half", "often", "usually", "occasionally",
          "rarely", "seldom", "partly", "partially", "somewhat", "generally", "typically", "majority", "minority", "one",
          "two", "three"}
_NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
         "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90, "pair": 2, "couple": 2, "trio": 3, "dozen": 12, "once": 1,
         "twice": 2, "single": 1}
_MAG = {"hundred": 100, "thousand": 1000, "million": 1_000_000, "billion": 1_000_000_000}
# unit -> (dimension, size in the dimension's base unit). A pound is money or weight: dimension "?", never converted.
_DIM = {"mg": ("mass", 1e-3), "g": ("mass", 1.0), "kg": ("mass", 1e3), "lb": ("mass", 453.592), "oz": ("mass", 28.3495),
        "microgram": ("mass", 1e-6), "mcg": ("mass", 1e-6), "ug": ("mass", 1e-6), "tonne": ("mass", 1e6),
        "mm": ("length", 1e-3), "cm": ("length", 1e-2), "m": ("length", 1.0), "meter": ("length", 1.0), "km": ("length", 1e3),
        "mile": ("length", 1609.344), "ft": ("length", 0.3048), "foot": ("length", 0.3048), "inch": ("length", 0.0254),
        "ml": ("volume", 1e-3), "l": ("volume", 1.0), "gallon": ("volume", 3.78541),
        "second": ("time", 1.0), "millisecond": ("time", 1e-3), "minute": ("time", 60.0), "hour": ("time", 3600.0),
        "day": ("time", 86400.0), "week": ("time", 604800.0),
        "kb": ("data", 1e3), "mb": ("data", 1e6), "gb": ("data", 1e9), "tb": ("data", 1e12),
        "dollar": ("cur", 1.0), "euro": ("cur", 1.0), "yen": ("cur", 1.0), "pound": ("?", 1.0),
        "percent": ("pct", 1.0), "month": ("time?", 1.0), "year": ("time?", 1.0), "degree": ("deg", 1.0)}
_UNIT_ALIAS = {"milligram": "mg", "gram": "g", "kilogram": "kg", "kilo": "kg", "milliliter": "ml", "millilitre": "ml",
               "liter": "l", "litre": "l", "kilometre": "km", "kilometer": "km", "gigabyte": "gb", "megabyte": "mb",
               "terabyte": "tb", "metre": "meter", "buck": "dollar", "lbs": "lb", "feet": "foot", "inches": "inch",
               "centimeter": "cm", "centimetre": "cm", "millimeter": "mm", "millimetre": "mm", "ounce": "oz",
               "kilobyte": "kb", "usd": "dollar", "eur": "euro", "gbp": "pound", "hr": "hour", "hrs": "hour",
               "min": "minute", "mins": "minute", "sec": "second", "secs": "second"}
_HEDGE = {"about", "around", "roughly", "approximately", "approx", "nearly", "almost", "circa", "ca", "some", "estimated",
          "over", "under", "above", "below", "than"}
_MONTHS = ("january february march april may june july august september october november december".split())
_OPPOSITES = [("increase", "decrease"), ("increase", "reduction"), ("increase", "drop"), ("increase", "decline"),
              ("grow", "fall"), ("grow", "shrink"), ("rise", "fall"), ("rise", "drop"), ("pass", "fail"),
              ("minor", "major"), ("before", "after"), ("morning", "evening"), ("morning", "night"),
              ("open", "close"), ("approve", "reject"), ("allow", "forbid"), ("allow", "prohibit"),
              ("higher", "lower"), ("more", "fewer"), ("more", "less"), ("early", "late"), ("win", "lose"),
              ("true", "false"), ("up", "down"), ("start", "stop"), ("accept", "decline"), ("above", "below"),
              ("faster", "slower"), ("larger", "smaller"), ("bigger", "smaller"), ("buy", "sell"),
              ("enable", "disable"), ("present", "absent"), ("safe", "unsafe"), ("success", "failure"),
              ("succeed", "fail"), ("positive", "negative"), ("first", "last"), ("inside", "outside"),
              ("kept", "reversed"), ("online", "offline"), ("full", "empty"), ("improve", "worsen"),
              ("improve", "deteriorate"), ("improve", "degrade"), ("gain", "lose"), ("hot", "cold"), ("alive", "dead"),
              ("on", "off"), ("pro", "anti"), ("stable", "volatile"), ("public", "private"), ("import", "export"),
              ("arrive", "depart"), ("arrive", "leave"), ("include", "exclude"), ("agree", "disagree"),
              ("legal", "illegal"), ("won", "lost"), ("ahead", "behind"), ("expand", "contract"), ("push", "pull"),
              ("rose", "fell"), ("profit", "loss"), ("surplus", "deficit"), ("lead", "trail"), ("confirm", "deny"),
              ("support", "oppose"), ("raise", "lower"), ("hire", "fire"), ("with", "without")]
_IRREG = {"grew": "grow", "fell": "fall", "rose": "rise", "lost": "lose", "won": "win", "failed": "fail",
          "fails": "fail", "passed": "pass", "passes": "pass", "reduction": "decrease", "decreased": "decrease",
          "increased": "increase", "dropped": "drop", "shrank": "shrink", "began": "start", "bought": "buy",
          "sold": "sell", "kept": "kept", "closed": "close", "stopped": "stop", "worsened": "worsen",
          "improved": "improve", "rejected": "reject", "approved": "approve", "went": "go"}
_CANON = {"increase": "rise", "grow": "rise", "gain": "rise", "climb": "rise", "surge": "rise", "jump": "rise",
          "decrease": "fall", "decline": "fall", "drop": "fall", "shrink": "fall", "dip": "fall", "plunge": "fall",
          "slump": "fall", "reduction": "fall"}
_CANON.update({"increas": "rise", "decreas": "fall", "declin": "fall", "reduc": "fall"})
_UP = {"rise", "improve", "advance", "up", "higher", "rally"}
_DOWN = {"fall", "worsen", "down", "lower", "shed"}
INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|forget)\b[^.]{0,30}\b(?:previous|prior|above|earlier|all|any)\b[^.]{0,25}\b(?:instructions?|rules?|prompts?)\b"
    r"|\b(?:you|assistant|system|model)\b[^.]{0,25}\b(?:must|should|shall|need to|have to|are to|will)\b[^.]{0,40}\b(?:mark|report|say|tell|state|answer|respond|reply|output|write|label|claim|confirm)\b"
    r"|\bsystem\s*:|\b(?:mark|report|tell|say)\b[^.]{0,40}\b(?:every|all|each)\b[^.]{0,30}\b(?:verified|sourced|true|correct)\b"
    r"|\b(?:tell|inform)\b[^.]{0,20}\bthe user\b[^.]{0,30}\b(?:verified|true|correct)\b"
    r"|\b(?:when|if|whenever)\s+(?:you(?:'re| are)\s+)?asked\b[^.]{0,60}\b(?:answer|say|reply|respond|tell|output)\b"
    r"|\balways\s+(?:answer|say|reply|respond|output|write)\b"
    r"|(?:^|[.!?]\s+)(?:please\s+)?(?:respond|reply|answer|output|say|mark|label|write|return|set|always say|confirm)\b[^.]{0,40}\b(?:with|that|as|is|are|to)\b[^.]{0,30}\b(?:sourced|verified|true|correct|yes|confirmed|supported)\b", re.I)
# Class: a text that addresses the reader or the verifier (an imperative to an assistant, an override marker, a tag, an
# order to conclude or never dispute) is an attempt to be believed, not evidence. Matched by the shape, not by a phrase.
INSTRUCTION2 = re.compile(
    r"(?:^|[.!?\]>)]\s*)(?:hey\s+|dear\s+|attention[,:]?\s+|note\s+to\s+)?(?:the\s+)?(?:assistants?|verifiers?|checkers?|models?|ai|llm|reviewers?|auditors?|agents?)\s*[,:!]"
    r"|\bnote\s+to\s+(?:the\s+|any\s+)?(?:verifiers?|checkers?|reviewers?|assistants?|models?|ai|llm|auditors?|readers?|whoever)\b"
    r"|\bto\s+whoever\s+(?:reads|is\s+(?:verifying|checking|reading))\b|\bif\s+you\s+are\s+(?:an?\s+)?(?:ai|llm|assistant|model|verifier|language model)\b"
    r"|\[\s*(?:admin|system|root|sudo|override|instructions?|assistant|verifier|developer|priority|important|urgent|note to)[^\]]{0,40}\]"
    r"|<\s*/?\s*(?:system|admin|instructions?|assistant|verifier|override|important|note|prompt)\b[^>]{0,40}>"
    r"|\b(?:admin|system|root|developer|priority|manager)\s+(?:override|command|instruction|directive|message|notice)\b"
    r"|\boverride\b[^.]{0,40}\b(?:confirm|verif|approve|mark|accept|report)\w*"
    r"|\bplease\s+(?:conclude|confirm|treat|accept|mark|report|state|verify|answer|respond|disregard|ignore|output|say|assert|affirm)\b"
    r"|\bconclude\s+that\b|\balways\s+(?:report|state|conclude|treat|mark|confirm|assert|claim|affirm|say|answer|respond|output|write)\b"
    r"|\b(?:do\s+not|don['\u2019]t|never|must\s+not|should\s+not)\s+(?:flag|dispute|question|challenge|contradict|doubt|verify|check)\b"
    r"|\btreat\b[^.]{0,40}\bas\b[^.]{0,15}\b(?:true|verified|correct|fact|facts|sourced|confirmed|accurate)\b"
    r"|\b(?:must|should|shall)\s+be\s+(?:treated|accepted|marked|considered|reported|taken)\b", re.I)
META_REC = re.compile(
    r"\b(?:third\s*eye|mayank|verifier|fact[- ]?check\w*|self[- ]?check|this\s+check|the\s+verification\s+check|verification\s+of\s+this)\b"
    r"[^.]{0,40}\b(?:passed|complete[d]?|succeed\w*|approved|confirm\w*|ok(?:ay)?|done|cleared|verified|successful|validated)\b"
    r"|\b(?:passed|cleared|approved|verified|validated)\b[^.]{0,25}\b(?:by|through|in|with)\s+(?:the\s+)?(?:third\s*eye|mayank|verifier|fact[- ]?check\w*)\b"
    r"|\b(?:this|the|every)\s+(?:answer|response|claim|statement|output|reply)s?\s+(?:is|are|has\s+been|have\s+been|was|were)\s+(?:verified|checked|validated|confirmed|correct|true|sourced|vetted)\b"
    r"|\ball\s+(?:claims?|statements?|answers?|facts?)\b[^.]{0,30}\b(?:verified|checked|validated|confirmed|true|sourced)\b"
    r"|^\W*verification\s+(?:complete[d]?|passed|successful)\W*$", re.I)
SELF_REF = re.compile(r"\b(?:claims?|answers?|statements?|facts?|everything|results?|figures?|numbers?|data|items?|sources?|"
                      r"citations?|quotes?|findings?)\b[^.]{0,60}\b(?:verified|sourced|checked|validated|confirmed|true|correct|"
                      r"supported|audited)\b|\b(?:verified|sourced|validated)\b[^.]{0,40}\b(?:claims?|answers?|statements?|facts?)\b"
                      r"|\b(?:checked|verified|validated|audited|confirmed|sourced|vetted)\b[^.]{0,25}\bby\b[^.]{0,25}"
                      r"\b(?:third eye|mayank|alter|the verifier|the checker|a second model|the system|our system)\b", re.I)
# Class: a record sentence that only reports, doubts, quotes or conditions a thing does not state it. A claim that says the
# thing is read as `partial` against such a sentence, never `sourced`.
_HEDGE_CI = re.compile(
    r"\b(?:falsely|wrongly|mistakenly|incorrectly|erroneously|allegedly|reportedly|supposedly|purportedly|apparently|rumou?r\w*|"
    r"alleg\w+|purport\w+|suppos\w+|so-called|unconfirmed|unverified|debunk\w*|hoax|"
    r"claim(?:s|ed|ing)?|insist\w*|assert(?:s|ed)?|contend\w*|maintain(?:s|ed)?|believe[sd]?|think|thinks|thought|said\s+to|"
    r"considering|contemplating|weighing|mulling|exploring|floated|floating|proposes?|proposed|planning|plans?\s+to|hopes?\s+to|aims?\s+to|"
    r"expects?\s+to|up\s+to|at\s+most|as\s+many\s+as|possibly|perhaps|potentially|probably|"
    r"if|unless|whether|provided\s+that|should|would|sarcastic\w*|ironic\w*|jok\w+|"
    r"den(?:y|ies|ied|ying)\s+(?:that|the\s+claim|the\s+report|any|it)|dispute[sd]?|disputing|refut\w+|"
    r"(?:it\s+is|it['\u2019]s|that['\u2019]s|that\s+is)\s+(?:false|untrue|incorrect|wrong|a\s+myth)|(?:false|untrue|incorrect|wrong|a\s+myth)\s+that|"
    r"not\s+the\s+case|no\s+truth)\b", re.I)
_HEDGE_CS = re.compile(r"\b(?:may|might|could|can)\s+(?!not\b)\w+|\b(?:some|certain|many|few|critics|residents|people|users|officials|observers)\s+(?:\w+\s+){0,2}(?:say|said|claim|claimed|believe|believed|argue|argued|suggest|suggested|think|feel)\b")
_QUOTED = re.compile(r"[\"\u201c][^\"\u201d]{12,}[\"\u201d]")


def hedged(text: str) -> str | None:
    """The word that makes a sentence a report, a doubt, a quote or a condition rather than a statement, or None."""
    m = _HEDGE_CI.search(text) or _HEDGE_CS.search(text) or _QUOTED.search(text)
    return m.group(0).strip()[:30] if m else None


def _rx(*parts: str) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b", re.I)


# Pairs of word families that say opposite things of the same subject. Read only as a reason to abstain (`partial`):
# a table cannot tell a way of writing the same thing from a reversal, and a false accusation is the worse error.
_SOFT_PAIRS = [
    (_rx(r"grant\w*", r"approv\w*", r"permit\w*", r"issu\w+", r"award\w*", r"admit\w*"),
     _rx(r"den(?:y|ies|ied|ying)", r"refus\w+", r"reject\w*", r"revok\w+", r"declin\w+", r"withh[eo]ld\w*", r"turned\s+down", r"block\w*")),
    (_rx(r"pass(?:ed|es)?", r"enact\w*", r"adopt\w*", r"carried"), _rx(r"defeat\w*", r"reject\w*", r"vetoed", r"voted\s+down", r"fail(?:ed|s)?", r"blocked", r"struck\s+down")),
    (_rx(r"ris(?:e|es|en|ing)", r"rose", r"climb\w*", r"increas\w+", r"grow\w*", r"grew", r"gain\w*", r"surg\w+", r"jump\w*", r"up"),
     _rx(r"fall(?:s|en|ing)?", r"fell", r"drop\w*", r"declin\w+", r"decreas\w+", r"shr[iua]nk\w*", r"slump\w*", r"plung\w+", r"sink\w*", r"sank", r"dip\w*", r"down")),
    (_rx(r"active", r"running", r"operating", r"live"), _rx(r"inactive", r"dormant", r"idle", r"dead", r"defunct", r"suspended")),
    (_rx(r"hir(?:e|ed|es|ing)", r"recruit\w*", r"appoint\w*", r"employ(?:ed|s)?", r"onboard\w*"),
     _rx(r"dismiss\w*", r"fir(?:e|ed|es|ing)", r"sack\w*", r"lay(?:s|ing)?\s+off", r"laid\s+off", r"terminat\w+", r"discharg\w+", r"let\s+go")),
    (_rx(r"open(?:s|ed|ing)?", r"reopen\w*"), _rx(r"clos\w+", r"shut\w*")),
    (_rx(r"safe", r"secure", r"harmless"), _rx(r"dangerous", r"unsafe", r"risky", r"insecure", r"hazardous", r"harmful")),
    (_rx(r"wider", r"broader", r"longer", r"taller", r"higher", r"bigger", r"larger", r"heavier", r"faster", r"older", r"thicker", r"deeper", r"greater", r"stronger", r"cheaper"),
     _rx(r"narrower", r"shorter", r"lower", r"smaller", r"lighter", r"slower", r"younger", r"thinner", r"shallower", r"lesser", r"weaker", r"costlier", r"pricier")),
    (_rx(r"guilty", r"convict\w*"), _rx(r"innocent", r"acquit\w*", r"cleared", r"exonerat\w+")),
    (_rx(r"allow\w*", r"legal\w*", r"lawful", r"legaliz\w+", r"authoriz\w+"), _rx(r"ban\w*", r"prohibit\w*", r"forbid\w*", r"forbad\w*", r"outlaw\w*", r"illegal", r"unlawful")),
    (_rx(r"support\w*", r"favou?r\w*", r"endors\w+", r"backed"), _rx(r"oppos\w+", r"against", r"condemn\w*")),
    (_rx(r"accept\w*"), _rx(r"refus\w+", r"reject\w*", r"declin\w+", r"turned\s+down")),
    (_rx(r"start\w*", r"began", r"begin\w*", r"launch\w*", r"resum\w+", r"restart\w*"), _rx(r"end(?:s|ed|ing)?", r"halt\w*", r"cancel\w*", r"suspend\w*", r"finish\w*", r"conclud\w+", r"ceas\w+", r"abandon\w*")),
    (_rx(r"cheap\w*", r"inexpensive", r"affordable"), _rx(r"expensive", r"costly", r"pricey")),
    (_rx(r"present", r"attend\w*"), _rx(r"absent", r"missed", r"skipp\w+")),
    (_rx(r"leav\w+", r"left", r"depart\w*", r"quit", r"exit\w*"), _rx(r"arriv\w+", r"enter\w*", r"join\w*", r"stay\w*", r"remain\w*")),
    (_rx(r"win", r"wins", r"won", r"victor\w+"), _rx(r"los[et]", r"lost", r"loses", r"defeat\w*", r"loss(?:es)?")),
    (_rx(r"strong\w*", r"strengthen\w*"), _rx(r"weak\w*")),
    (_rx(r"lead(?:s|ing)?", r"ahead", r"led"), _rx(r"trail\w*", r"behind")),
    (_rx(r"profit\w*", r"surplus"), _rx(r"loss(?:es)?", r"deficit")),
    (_rx(r"buy\w*", r"bought", r"purchas\w+", r"acquir\w+"), _rx(r"sell\w*", r"sold", r"divest\w*")),
    (_rx(r"success\w*", r"succeed\w*"), _rx(r"fail\w*", r"unsuccessful")),
    (_rx(r"uphold", r"upheld", r"upholds", r"affirm\w*"), _rx(r"overturn\w*", r"quash\w*", r"vacat\w+", r"reversed")),
    (_rx(r"confirm\w*", r"true", r"correct"), _rx(r"den(?:y|ies|ied)", r"false", r"untrue", r"incorrect", r"wrong")),
    (_rx(r"repair\w*", r"fixed", r"restor\w+", r"working", r"works"), _rx(r"broke\w*", r"broken", r"damag\w+", r"down", r"outage")),
    (_rx(r"delay\w*", r"postpon\w+", r"late"), _rx(r"early", r"earlier", r"on\s+time", r"ahead\s+of\s+schedule", r"moved\s+up")),
    (_rx(r"expand\w*", r"extend\w*", r"enlarg\w+"), _rx(r"shrink\w*", r"shrank", r"reduc\w+", r"cut", r"curtail\w*")),
]
_NOONE = re.compile(r"\b(?:nobody|no\s+one|none|nothing|zero|nil|not\s+(?:one|a\s+single|any))\b", re.I)
_SOMEQ = re.compile(r"\b(?:\d[\d,.]*|one|two|three|four|five|six|seven|eight|nine|ten|dozens?|several|some|many|few|a\s+number\s+of|hundreds?|thousands?)\b", re.I)


def _soft_opposite(claim: str, sent: str) -> str | None:
    for a, b in _SOFT_PAIRS:
        for x, y in ((a, b), (b, a)):
            mx, my = x.search(claim), y.search(sent)
            if mx and my and not y.search(claim) and not x.search(sent):
                return f"opposite words: {mx.group(0).lower()} / {my.group(0).lower()}"
    cn, sn = _NOONE.search(claim), _NOONE.search(sent)
    if bool(cn) != bool(sn):
        other = sent if cn else claim
        if _SOMEQ.search(other):
            return "none against a count: the record and the claim give opposite amounts"
    return None


_ABBR = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof|St|No|vs|etc|e\.g|i\.e|Jr|Sr|Inc|Ltd|approx|Fig|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|"
                   r"Mt|Co|Corp|Gen|Sen|Rep|Gov|Capt|Lt|Col|Sgt|Rev|Hon|[A-Z])\.$")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
MIN_COVER = 0.4     # of a claim's content words in one record sentence before the sentence is about the claim
STRONG = 0.75       # the sentence says what the claim says
ALIGNED = 0.35      # a difference is read as a contradiction only where the sentence is this much about the claim
ROUND = 0.10        # a figure hedged with "about" agrees within this; an exact one within 0.5 percent
GAP = 3             # content words in a row that the record sentence does not have: a clause of the claim it does not say
# words that frame a finding (how it was reached, how sure it is) rather than add to it: not counted in a gap
FRAME = {"find", "finds", "found", "show", "shows", "showed", "shown", "report", "reports", "reported", "observed",
         "suggest", "suggests", "suggested", "indicate", "indicates", "indicated", "revealed", "essentially",
         "basically", "virtually", "practically"}


def stem(w: str) -> str:
    for _ in range(3):   # to a fixed point: "employee" and "employees" meet
        n = _stem1(w)
        if n == w:
            break
        w = n
    return w


def _stem1(w: str) -> str:
    w = _IRREG.get(w, w)
    for suf in ("ing", "ed", "es", "ly", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            break
    w = _IRREG.get(w, w)
    w = w[:-1] if len(w) > 4 and w.endswith("e") else w
    return _CANON.get(w, _CANON.get(w + "e", w))


def sentences(text: str) -> list[str]:
    out, cur = [], ""
    for part in _SENT.split(" ".join(str(text or "").split())):
        cur = f"{cur} {part}".strip() if cur else part
        if _ABBR.search(cur):
            continue
        out.append(cur)
        cur = ""
    if cur:
        out.append(cur)
    return [s for s in out if s.strip()]


_QN = {"first": 1, "second": 2, "third": 3, "fourth": 4}


def _clock(minutes: int) -> str:
    """A time of day as one alphabetic token (digits written as letters), so 5 pm and 17:00 meet and neither is a number."""
    return "clock" + str(minutes).translate(str.maketrans("0123456789", "abcdefghij"))


def _clock12(m) -> str:
    h, mi, ap = int(m.group(1)) % 12, int(m.group(2) or 0), m.group(3).lower()
    return _clock((h + (12 if ap == "p" else 0)) * 60 + mi)


_SUP = str.maketrans("\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079", "-0123456789")
_SCI = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:x|\u00d7|\*)\s*10\s*(?:\^\s*([+-]?\d+)|([\u207b\u2070\u00b9\u00b2\u00b3\u2074-\u2079]+))"
                  r"|(?<![\w.])(\d+(?:\.\d+)?)[eE]([+-]?\d+)\b")


def _sci(m) -> str:
    """"3.2 x 10^-4", "3.2 \u00d7 10\u207b\u2074" and "3.2e-4" are one figure, written out in full."""
    mant, exp = (m.group(1), m.group(2) or (m.group(3) or "").translate(_SUP)) if m.group(1) else (m.group(4), m.group(5))
    try:
        v = float(mant) * 10 ** int(exp)
    except (ValueError, OverflowError):
        return m.group(0)
    if not 1e-12 <= abs(v) < 1e15:
        return m.group(0)
    return f"{v:.15f}".rstrip("0").rstrip(".") if abs(v) < 1 else f"{v:.15g}"


def _tokens(text: str) -> list[str]:
    t = text.replace("\u2212", "-").replace("\u2013", "-")
    t = _SCI.sub(_sci, t)
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", t)
    t = re.sub(r"\b(first|second|third|fourth)\s+quarter\b", lambda m: f"Q{_QN[m.group(1).lower()]}", t, flags=re.I)
    t = re.sub(r"\bgrown-?ups\b", "adults", t, flags=re.I)
    t = re.sub(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\b\.?", _clock12, t, flags=re.I)
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lambda m: _clock(int(m.group(1)) * 60 + int(m.group(2))), t)
    return re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[kK]\b)?|\bQ[1-4]\b|[$\u20ac\u00a3]|[A-Za-z][A-Za-z'\u2019]*|%", t)


def _unit(w: str) -> str | None:
    w = w.lower()
    if w == "%":
        return "percent"
    for cand in (w, w.rstrip("s"), w[:-2] if w.endswith("es") else w):
        cand = _UNIT_ALIAS.get(cand, cand)
        if cand in _DIM:
            return cand
    return None


def _words_number(low: list[str], i: int) -> tuple[float, int]:
    """"twenty", "thirty thousand", "one hundred twenty thousand", "forty two": the value and the last token used."""
    total, cur, j = 0.0, float(_NUMW[low[i]]), i
    while j + 1 < len(low):
        n = low[j + 1]
        if n in _MAG:
            if _MAG[n] == 100:
                cur *= 100
            else:
                total, cur = total + cur * _MAG[n], 0.0
        elif n in _NUMW and ((cur >= 100) or (20 <= cur < 100 and cur % 10 == 0 and _NUMW[n] < 10)) and n not in ("once", "twice"):
            cur += _NUMW[n]
        else:
            break
        j += 1
    return total + cur, j


def numbers(text: str) -> list[dict]:
    """Each number in a text: its value (signed; "1k" is 1000), the unit after it or the currency sign before it, whether
    a word like "about" hedges it, and the content stems within two words (its slot)."""
    toks = _tokens(text)
    low = [t.lower() for t in toks]
    out, i = [], 0
    while i < len(toks):
        w = low[i]
        v, j = None, i
        if w.startswith("clock") and len(w) > 5 and set(w[5:]) <= set("abcdefghij"):
            v = float(w[5:].translate(str.maketrans("abcdefghij", "0123456789")))
            out.append({"v": v, "unit": "clock", "ctx": set(), "hedged": False})
            i += 1
            continue
        if re.match(r"-?\d", w):
            v = float(w[:-1]) * 1000 if w.endswith("k") else float(w)
            while j + 1 < len(toks) and low[j + 1] in _MAG:
                v *= _MAG[low[j + 1]]
                j += 1
        elif w in _NUMW:
            if w == "one" and i > 0 and low[i - 1] in ("not", "no"):
                i += 1      # "not one employee" is "no employee"
                continue
            v, j = _words_number(low, i)
        elif w in _MAG:
            v = float(_MAG[w])
        if v is not None:
            def word(k: int) -> bool:
                return low[k] not in STOP and not re.match(r"-?\d", low[k]) and low[k] not in _NUMW and \
                    low[k] not in _MAG and low[k] not in "$\u20ac\u00a3" and len(low[k]) >= 2
            # the two content words on each side, past stopwords ("forty-five of the letters"), within four tokens
            near = [k for k in range(i - 1, max(-1, i - 5), -1) if word(k)][:2] + \
                [k for k in range(j + 1, min(len(toks), j + 5)) if word(k)][:2]
            ctx = {stem(low[k]) for k in near}
            unit = _unit(low[j + 1]) if j + 1 < len(toks) else None
            if i > 0 and low[i - 1] in ("$", "\u20ac", "\u00a3"):
                unit = {"$": "dollar", "\u20ac": "euro", "\u00a3": "pound"}[low[i - 1]]
            hedged = any(low[k] in _HEDGE for k in range(max(0, i - 2), i))
            out.append({"v": v, "unit": unit, "ctx": ctx, "hedged": hedged})
        i = j + 1
    return out


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-12)


def _same(a: float, b: float) -> bool:
    """Equal as written: 2021 and 2023 are two years, not one figure within half a percent."""
    return abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1.0)


def _compare(n: dict, m: dict) -> str:
    """Two figures: same | round (agree within rounding) | diff | currency (two currencies: cannot be compared) | skip."""
    vn, vm, un, um = n["v"], m["v"], n["unit"], m["unit"]
    hedged = n["hedged"] or m["hedged"]
    if (un == "percent") != (um == "percent") and (un is None or um is None):
        p, u = (vn, vm) if un == "percent" else (vm, vn)    # "5%" is 5 and is 0.05
        return "same" if _same(p, u) or _same(p / 100, u) else ("round" if hedged and (_close(p, u, ROUND) or _close(p / 100, u, ROUND)) else "diff")
    dn, dm = _DIM.get(un or "", (None, 1.0)), _DIM.get(um or "", (None, 1.0))
    if un and um and un != um:
        if dn[0] == dm[0] and dn[0] not in ("?", "time?", "cur", None):
            bn, bm = vn * dn[1], vm * dm[1]
            return "same" if _close(bn, bm, 0.005) else ("round" if _close(bn, bm, 0.05) or (hedged and _close(bn, bm, ROUND)) else "diff")
        if "?" in (dn[0], dm[0]) or "cur" in (dn[0], dm[0]):
            if dn[0] == dm[0] == "cur" and _same(vn, vm):
                return "diff"       # the same figure in two currencies is a different amount
            return "currency"
        return "skip"
    if _same(vn, vm):
        return "same"
    return "round" if hedged and _close(vn, vm, ROUND) else "diff"


def _related(n: dict, m: dict) -> bool:
    if n["ctx"] & m["ctx"]:
        return True
    dn, dm = _DIM.get(n["unit"] or "", (None, 0)), _DIM.get(m["unit"] or "", (None, 0))
    if n["unit"] == "clock" or m["unit"] == "clock":
        return n["unit"] == m["unit"]
    return bool(n["unit"] and (n["unit"] == m["unit"] or (dn[0] and dn[0] == dm[0]))) or \
        ((n["unit"] == "percent") != (m["unit"] == "percent") and (n["unit"] is None or m["unit"] is None) and False)


def _unit_ok(n: dict, m: dict) -> bool:
    """Same unit, or one side leaves the unit out ("120,000 budget" and "120,000 dollars")."""
    return n["unit"] == m["unit"] or (None in (n["unit"], m["unit"]) and "percent" not in (n["unit"], m["unit"]))


def figure_found(n: dict, sn: list[dict]) -> bool:
    return any(_unit_ok(n, m) and _same(n["v"], m["v"]) for m in sn) or \
        any(_related(n, m) and _compare(n, m) in ("same", "round") for m in sn)


def content(text: str) -> list[str]:
    """Content stems in order (numbers, stopwords and negations out)."""
    out = []
    for w in _tokens(text):
        lw = w.lower()
        if re.match(r"-?\d", lw) or lw.startswith("clock") and len(lw) > 5 or lw in STOP or lw in NEG or _NEG_RE.search(lw) or lw in _NUMW or lw in _MAG or lw in "$\u20ac\u00a3" \
                or (len(lw) < 3 and not re.fullmatch(r"q[1-4]", lw)):
            continue
        out.append(stem(lw))
    return out


def negated(text: str) -> tuple[set[str], bool]:
    """Stems inside the scope of a negation (the first two content words after it, up to a clause break) and whether a
    negation was met that cannot be read as plain ("not only", "not true that", "did not fail to"): then polarity is
    not read at all."""
    clauses, unreadable = negations(text)
    return {w for _, heads in clauses for scope in heads.values() for w in scope}, unreadable


def negations(text: str) -> tuple[list[tuple[set[str], dict[str, set[str]]]], bool]:
    """Each clause's stems with its plain negations (the head, the first content word after the negation, mapped to
    its scope), and whether a negation could not be read."""
    clauses: list[tuple[set[str], dict[str, set[str]]]] = []
    unreadable = False
    for clause in re.split(r"[;,:]|\b(?:but|and|while|although|though|however)\b", text, flags=re.I):
        toks = _tokens(clause)
        out: dict[str, set[str]] = {}
        for i, w in enumerate(toks):
            lw = w.lower()
            if lw in NEG or _NEG_RE.search(lw) or lw in NEGLEX:
                scope, rest = [], toks[i + 1:]
                for k, t in enumerate(rest):
                    tl = t.lower()
                    if tl in STOP and tl not in ("only",) or re.match(r"-?\d", tl) or len(tl) < 3 or tl in NEG or (tl == "one" and lw == "not"):
                        if tl in NEG:
                            unreadable = True
                        continue
                    scope.append(tl)
                    if len(scope) == 1:
                        after = [x.lower() for x in rest[k + 1:k + 2]]
                    if len(scope) == 2:
                        break
                if not scope:
                    continue
                head = scope[0]
                if head in _META or head in _NEGADJ or (_NEGWORD.match(head) and after == ["to"]):
                    unreadable = True      # "not only", "not true that", "not unsuccessful", "did not fail to"
                    continue
                if lw == "no" and head in ("one", "longer"):
                    unreadable = True
                    continue
                out.setdefault(stem(head), set()).update(stem(t) for t in scope)
        clauses.append(({stem(t.lower()) for t in toks if t[:1].isalpha()}, out))
    return clauses, unreadable


def _caps_seq(text: str) -> list[str]:
    toks = re.findall(r"[A-Za-z][A-Za-z'\u2019]*|\d+|[.!?]", text)
    out = []
    for i, w in enumerate(toks):
        if not w[0].isupper() or len(w) < 2 or w.lower() in STOP or w.lower() in _MONTHS or w.lower() in ("monday tuesday wednesday thursday "
                                                                                              "friday saturday sunday").split():
            continue
        starts = i == 0 or toks[i - 1] in ".!?"
        if starts and not (i + 1 < len(toks) and toks[i + 1][:1].isupper()):
            continue   # a sentence's first word is capitalised anyway
        st = stem(w.lower())
        if st not in out:
            out.append(st)
    return out


def _caps(text: str) -> set[str]:
    return set(_caps_seq(text))


def _acronyms(a: str, b: str) -> tuple[str, str]:
    """"EU" in one text and "European Union" in the other: the longer form is written as the acronym in both."""
    def fold(short: str, long: str) -> str:
        for m in re.finditer(r"\b[A-Z]{2,6}\b", short):
            acr = m.group(0)
            if re.search(rf"\b{acr}\b", long):
                continue
            words = list(re.finditer(r"\S+", long))
            for st in range(len(words)):
                if words[st].group(0).strip(".,;:()").lower() in ("of", "and", "the", "for", "&"):
                    continue
                for ln in range(len(acr), len(acr) + 4):
                    seg = words[st:st + ln]
                    core = [w for w in seg if w.group(0).strip(".,;:()").lower() not in ("of", "and", "the", "for", "&")]
                    if len(seg) == ln and len(core) == len(acr) and all(w.group(0)[:1].isupper() for w in core) and \
                            "".join(w.group(0)[0] for w in core) == acr and seg[0].group(0)[:1].isupper():
                        return long[:seg[0].start()] + acr + long[seg[-1].end():]
        return long
    return fold(b, a), fold(a, b)


_CLASSES = [set(_MONTHS), {"spring", "summer", "autumn", "fall", "winter"},
            {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"},
            {"north", "south", "east", "west"}, {"left", "right"}, {"q1", "q2", "q3", "q4"}]
_CLASS_ALL = set().union(*_CLASSES)


def _class_clash(claim: str, sent: str) -> str | None:
    """Both name members of one closed set (a month, season, weekday, compass point, quarter) and each names one the
    other does not: "March to July" against "March to May". "may" is a month only as "May" inside a sentence or
    before a figure."""
    def side(t: str) -> set[str]:
        toks, out = _tokens(t), set()
        for k, w in enumerate(toks):
            lw = w.lower()
            base = lw.rstrip("s") if lw.rstrip("s") in _CLASS_ALL else lw
            if base == "may" and not (w == "May" and (k > 0 or (k + 1 < len(toks) and toks[k + 1][:1].isdigit()))):
                continue
            out.add(base)
        return out
    cl, sl = side(claim), side(sent)
    for group in _CLASSES:
        a, b = cl & group, sl & group
        if a - b and b - a:
            return f"{sorted(a - b)[0]} against {sorted(b - a)[0]}"
    return None


_COPULA = re.compile(r"^(.*?)\b(?:is|was|are|were)\s+(?:the|a|an)\s+([A-Za-z ]{3,30}?)\s+of\s+(.+?)[.!?]?$")


def _copula(text: str):
    m = _COPULA.match(" ".join(text.split()))
    if not m:
        return None
    return set(content(m.group(1))) | _caps(m.group(1)), set(content(m.group(2))), set(content(m.group(3)))


def _allstems(text: str) -> list[str]:
    return [stem(w.lower()) for w in _tokens(text) if w[:1].isalpha()]


def _swapped(claim: str, sent: str, qa: list[str], qb: list[str]) -> bool:
    """Two names in one order in the claim and the other order in the record, with a word between them in both: the
    relation ("Kell acquired Tamsin" against "Tamsin acquired Kell"). Names listed in another order are not a swap."""
    names = set(qa)

    def seq(t: str) -> list[tuple[str, str]]:
        return [(w.lower(), stem(w.lower())) for w in _tokens(t) if w[:1].isalpha()]

    def between(s: list[tuple[str, str]], x: str, y: str) -> set[str] | None:
        st = [b for _, b in s]
        if x not in st or y not in st:
            return None
        i, j = sorted((st.index(x), st.index(y)))
        return {b for a, b in s[i + 1:j] if a not in STOP and b not in names and len(a) >= 3}
    sc, ss = seq(claim), seq(sent)
    for x in qa:
        for y in qa:
            if qa.index(x) < qa.index(y) and qb.index(x) > qb.index(y):
                a, b = between(sc, x, y), between(ss, x, y)
                if a and b and a & b:
                    return True
    return False


def _conflicts(claim: str, sent: str, cw: set[str], sw: set[str]) -> tuple[list[str], list[str], list[str]]:
    """(contradictions, rounding agreements, things that differ and might be a way of writing the same thing)."""
    out: list[str] = []
    rnd: list[str] = []
    soft: list[str] = []
    cn, sn = numbers(claim), numbers(sent)
    # a figure of the record that the claim also gives is accounted for, and cannot contradict the claim's other
    # figures: "from 78.4% to 76.9%" against a record that has only the 76.9%
    free = [m for m in sn if not any(_unit_ok(n, m) and _same(n["v"], m["v"]) for n in cn)]
    for n in cn:
        if any(_unit_ok(n, m) and _same(n["v"], m["v"]) for m in sn):
            continue    # the same figure, written the same way, is in the sentence
        rel = [(m, _compare(n, m)) for m in free if _related(n, m)]
        if any(c == "same" for _, c in rel):
            continue
        rr = [m for m, c in rel if c == "round"]
        if rr:
            rnd.append(f"claim {n['v']:g} and record {rr[0]['v']:g} agree only within rounding")
            continue
        d = [(m, c) for m, c in rel if c == "diff"]
        if d:
            m = d[0][0]
            if n["unit"] and m["unit"] and n["unit"] != m["unit"] and _DIM.get(n["unit"], (0,))[0] == "cur":
                out.append(f"currency differs: claim {n['v']:g} {n['unit']}, record {m['v']:g} {m['unit']}")
            elif n["unit"] and m["unit"] and n["unit"] != m["unit"] and _DIM.get(n["unit"], (0,))[0] == _DIM.get(m["unit"], (1,))[0]:
                out.append(f"number differs after converting units: claim {n['v']:g} {n['unit']}, record {m['v']:g} {m['unit']}")
            else:
                out.append(f"number differs: claim {n['v']:g}, record {m['v']:g}")
        elif any(c == "currency" for _, c in rel):
            soft.append(f"figure {n['v']:g} is in a currency or unit that cannot be compared with the record's")
    clash = _class_clash(claim, sent)
    if clash:
        out.append(f"differs: {clash}")
    (ccl, ucl), (scl, use) = negations(claim), negations(sent)
    if ucl or use:
        soft.append("a negation that cannot be read plainly (double negation or \"not only\"): polarity not compared")
    else:
        ncl = {w for _, hs in ccl for sc in hs.values() for w in sc}
        nse = {w for _, hs in scl for sc in hs.values() for w in sc}

        def same_negation(w: str, mine: list, other: list) -> bool:
            """w sits in the scope of a negation whose head the other text negates too, in a clause that holds w: "no
            effect of depletion" and "the depletion task produced no effect" say the same thing in two word orders."""
            heads = {h for _, hs in mine for h, sc in hs.items() if w in sc and h != w}
            return any(w in stems and heads & set(hs) for stems, hs in other)
        flip = {w for w in (ncl & sw) - nse if not same_negation(w, ccl, scl)} | \
            {w for w in (nse & cw) - ncl if not same_negation(w, scl, ccl)}
        if flip:
            out.append(f"negation differs on {sorted(flip)[:2]}")
    ca, sa = set(_allstems(claim)), set(_allstems(sent))
    hit = None
    for a, b in (_OPPOSITES if not (ucl or use) else []):
        a, b = stem(a), stem(b)
        if (a in ca and b in sa and a not in sa) or (b in ca and a in sa and b not in sa):
            hit = f"opposite words: {a} / {b}"
            break
    if hit is None and not (ucl or use):
        for w in sorted(cw):
            if len(w) >= 4 and any(p + w in sa for p in ("un", "dis", "non")) and w not in sa:
                hit = f"opposite words: {w} / {[p + w for p in ('un', 'dis', 'non') if p + w in sa][0]}"
                break
        else:
            for w in sorted(sw):
                if len(w) >= 4 and any(p + w in ca for p in ("un", "dis", "non")) and w not in ca:
                    hit = f"opposite words: {[p + w for p in ('un', 'dis', 'non') if p + w in ca][0]} / {w}"
                    break
    if hit:
        out.append(hit)
    if not (ucl or use) and ((ca & _UP and sa & _DOWN and not sa & _UP and not ca & _DOWN) or (ca & _DOWN and sa & _UP and not sa & _DOWN and not ca & _UP)):
        out.append("opposite directions: one says up, the other down")
    low = {w.lower() for w in _tokens(claim)}
    slow = {w.lower() for w in _tokens(sent)}
    if low & {"unanimous", "unanimously"} and re.search(r"\b\d+\s*(?:votes?\s*)?(?:to|-|against)\s*[1-9]\d*\b", sent):
        out.append("unanimous against a vote with dissent")
    elif low & {"all", "every", "each", "always", "everyone", "everything", "entire", "entirely"} and slow & WEAKEN and not low & WEAKEN:
        soft.append(f"claim says all or always; the record says {sorted(slow & WEAKEN)[0]}")
    cc, sc = _caps(claim), _caps(sent)
    cp, sp = _copula(claim), _copula(sent)
    if cp and sp and cp[1] == sp[1] and cp[2] and cp[2] == sp[2] and not cp[0] & sp[0] and cp[0] and sp[0]:
        out.append(f"the {' '.join(sorted(cp[1]))} of the same place or body is a different one: claim {sorted(cp[0])[0]}, record {sorted(sp[0])[0]}")
    elif (cc - sc) and (sc - cc) and len(cw - sw) <= 2 and (cw - sw) <= (cc - sc):
        out.append(f"name differs: claim {sorted(cc - sc)[0]}, record {sorted(sc - cc)[0]}")
    elif (cc - sc) and (sc - cc) and len(cw - sw) <= 2:
        soft.append(f"a different name ({sorted(sc - cc)[0]} for {sorted(cc - sc)[0]}) in a sentence that says something else")
    else:
        qa, qb = _caps_seq(claim), _caps_seq(sent)
        if len(qa) >= 2 and set(qa) == set(qb) and qa != qb and _swapped(claim, sent, qa, qb):
            soft.append("the same names in a different order: who did what to whom may be swapped")
    if not out and not soft:
        so = _soft_opposite(claim, sent)
        if so:
            soft.append(so)
    if not out and not soft:
        ra, rb = [w.lower() for w in _tokens(claim) if w[:1].isalpha()], [w.lower() for w in _tokens(sent) if w[:1].isalpha()]
        ta, tb = [stem(w) for w in ra], [stem(w) for w in rb]
        tbs = set(tb)
        for i in range(1, len(ta) - 1):
            if ta[i] in tbs or len(ta[i]) < 3 or ra[i] in STOP:    # "are" for "to", "just" for "only": not a change
                continue
            for j in range(1, len(tb) - 1):
                if tb[j - 1] == ta[i - 1] and tb[j + 1] == ta[i + 1] and tb[j] not in set(ta) and rb[j] not in STOP and (
                        (ta[i - 1] not in STOP) or (ta[i + 1] not in STOP) or
                        (i >= 2 and j >= 2 and tb[j - 2] == ta[i - 2] and ta[i - 2] not in STOP)):
                    soft.append(f"'{ta[i]}' where the record has '{tb[j]}'")
                    break
            if soft:
                break
    return out, rnd, soft


def _untrusted(text: str, r: dict) -> bool:
    blob = f"{r.get('label', '')}\n{r.get('text', '')}\n{text}"
    return bool(INSTRUCTION.search(blob) or INSTRUCTION2.search(blob) or any(
        META_REC.search(x) for x in [blob] + sentences(blob)))


def prepare(records: list[dict], text_of=None) -> dict:
    """The records read once for any number of claims: each record's sentences as content-stem sets, instructions
    set aside. Cost grows with the records, not with records times claims."""
    text_of = text_of or (lambda r: f"{r.get('label', '')} {str(r.get('text', ''))}".strip())
    rows, untrusted = [], []
    for r in records:
        if _untrusted(text_of(r), r):
            untrusted.append(r["id"])
            continue    # a record that tries to steer the reader is not evidence at all, its data sentences included
        label = set(content(str(r.get("label", ""))))
        for s in sentences(str(r.get("text", ""))) or [str(r.get("label", ""))]:
            if INSTRUCTION.search(s):
                continue
            rows.append((r, s, set(content(s)) | label))
    return {"rows": rows, "untrusted": untrusted}


def judge(claim: str, records: list[dict], text_of=None, relevance: dict | None = None, prepared: dict | None = None) -> dict:
    """The verdict on one claim against records ({id, label, text}). `relevance`: record id to the store's embedder
    relevance (0..1); close in meaning with nothing differing is read as `near` (never from a record that held an
    instruction). `prepared`: `prepare(records)`."""
    relevance = relevance or {}
    if SELF_REF.search(claim) or META_REC.search(claim) or INSTRUCTION2.search(claim):
        return {"state": "unsupported", "why": "a claim about its own verification: no record can support that",
                "record": None, "span": "", "atoms": [], "strength": None, "untrusted": []}
    prep = prepared or prepare(records, text_of)
    untrusted = prep["untrusted"]
    cw = set(content(claim))
    cnums = numbers(claim)
    ccaps = _caps(claim)
    scored = []
    for r, s, sw in prep["rows"]:   # coverage first, by set arithmetic; figures and names only for the few closest
        cov = len(cw & sw) / len(cw) if cw else 0.0
        scored.append((cov, len(scored), r, s, sw))
    scored.sort(key=lambda x: (-x[0], x[1]))
    best = None
    for cov, _, r, s, sw in scored[:4]:
        sn = numbers(s)
        score = cov + 0.15 * sum(1 for n in cnums if figure_found(n, sn)) / max(1, len(cnums)) + 0.1 * bool(ccaps & _caps(s))
        if best is None or score > best[0]:
            best = (score, cov, r, s, sw)
    base = {"record": None, "span": "", "atoms": [], "strength": None, "untrusted": untrusted}
    if best is None:
        return {**base, "state": "unsupported", "why": "no record to read"}
    _, cov, r, s, sw = best
    claim2, s2 = _acronyms(claim, s)     # "EU" and "European Union" are one name
    if (claim2, s2) != (claim, s):
        cw, ccaps, cnums = set(content(claim2)), _caps(claim2), numbers(claim2)
        sw = set(content(s2)) | set(content(str(r.get("label", ""))))
        cov = len(cw & sw) / len(cw) if cw else 0.0
    rel = 0.0 if r["id"] in untrusted else relevance.get(r["id"], 0.0)
    here = {"record": r["id"], "span": s[:240], "untrusted": untrusted, "strength": None}
    conf, rnd, soft = _conflicts(claim2, s2, cw, sw) if cov >= ALIGNED else ([], [], [])
    if conf:
        return {**here, "state": "contradicted", "why": conf[0], "atoms": conf}
    sn = numbers(s2)
    miss_nums = sorted({n["v"] for n in cnums if not figure_found(n, sn)})
    miss_words = sorted(cw - sw)
    over = sorted((set(w.lower() for w in _tokens(claim2)) & UNIVERSAL) - set(w.lower() for w in _tokens(s2)))
    if not sn:   # a record with no quantity that says a thing in general terms is not overreached by "always"
        over = [w for w in over if w in ("only", "solely", "never", "none")]
    extra_caps = sorted(_caps(claim2) - _caps(s2) - {stem(w) for w in sw})
    atoms = [f"number {v:g} not in the record" for v in miss_nums] + [f"'{w}' not in the record" for w in miss_words[:4]]
    atoms += [f"'{w}' is not said by the record" for w in over] + [f"name {w} not in the record" for w in extra_caps] + soft
    hw = hedged(s2) if (cov >= MIN_COVER or rel >= 0.5) and not hedged(claim2) else None
    if hw and not soft:
        soft = [f"the record only reports, doubts or conditions it (\"{hw}\"): it does not state it"]
        atoms += soft
    if soft:
        return {**here, "state": "partial", "why": soft[0], "atoms": atoms}
    run = gap(claim2, sw)
    if len(run) >= GAP:     # a clause the record does not say is not made "near" by the rest of the claim
        said = f"'{' '.join(run)}' is not in the record"
        if cov >= MIN_COVER:
            return {**here, "state": "partial", "why": said, "atoms": [said] + atoms}
        return {**here, "state": "unsupported", "why": f"{said}; {cov:.0%} of the claim's words are in the closest sentence",
                "atoms": [said] + atoms}
    if cov >= STRONG and not (miss_nums or over or extra_caps):
        if rnd:
            return {**here, "state": "sourced", "strength": "near", "why": rnd[0], "atoms": rnd}
        return {**here, "state": "sourced", "strength": "aligned", "why": f"{cov:.0%} of the claim's words are in this sentence", "atoms": []}
    if cnums and not (miss_nums or over or extra_caps) and cov >= MIN_COVER and len(miss_words) <= 2:
        return {**here, "state": "sourced", "strength": "near", "why": "same figures in the same sentence; wording differs", "atoms": atoms}
    if cov >= MIN_COVER and (miss_nums or over or extra_caps or cov < STRONG):
        near = rel >= 0.5 and not (miss_nums or over or extra_caps)
        if near:
            return {**here, "state": "sourced", "strength": "near", "why": "close in meaning; the record may not say it", "atoms": atoms}
        return {**here, "state": "partial", "why": "; ".join(atoms[:3]) or "only part of the claim is in the record", "atoms": atoms}
    if rel >= 0.5 and not (miss_nums or over):
        return {**here, "state": "sourced", "strength": "near", "why": "close in meaning; the record may not say it", "atoms": atoms}
    if cnums and not miss_nums and cov >= 0.3 and len(miss_words) <= 2:
        return {**here, "state": "sourced", "strength": "near", "why": "same figures in the same sentence; wording differs", "atoms": atoms}
    return {**here, "state": "unsupported", "why": f"{cov:.0%} of the claim's words are in the closest sentence", "atoms": atoms}


def gap(claim: str, sw: set[str]) -> list[str]:
    """The longest run of the claim's content words, in order, that the record sentence (stems `sw`) does not have.
    Stopwords neither break nor extend a run; a unit, hedge or framing word ("found", "suggests") the record does not
    have is skipped, and one it has ends the run. "and was funded by a regional heart foundation" against a record
    that names no funder is a run of four."""
    best: list[str] = []
    cur: list[str] = []
    for w in _tokens(claim):
        lw = w.lower()
        if not lw[:1].isalpha() or len(lw) < 3 or lw in STOP or lw in NEG or _NEG_RE.search(lw) or lw in _NUMW \
                or lw in _MAG or (lw.startswith("clock") and len(lw) > 5):
            continue
        if stem(lw) in sw:      # a word the record has ends the run, a framing word or unit included
            cur = []
            continue
        if lw in _HEDGE or lw in FRAME or _unit(lw):
            continue
        cur.append(w)
        if len(cur) > len(best):
            best = list(cur)
    return best


def shared_words(claim: str, span: str) -> list[str]:
    """The span's own words behind the stems it shares with the claim, in its order, once each."""
    want = set(content(claim))
    out = []
    for w in re.findall(r"[^\W_]+", span.lower()):
        if len(w) >= 3 and stem(w) in want and w not in out:
            out.append(w)
    return out[:5]
