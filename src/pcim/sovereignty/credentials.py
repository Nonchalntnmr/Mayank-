"""Credential tripwire for text CI is about to send to a model vendor.

A request typed into `ci` goes to whichever vendor routing picks. Memory that is SECRET never
leaves the device (consent.py), but a credential pasted into the request itself would. This
scan runs on the request before routing: if it finds something credential-shaped, routing
offers only vendors that keep data on this machine (`local`, test doubles), and says why.

Patterns are the published shapes of common keys, plus assignments to a secret-named variable
anywhere in a line (`export DEPLOY_TOKEN=…`, `x=1; API_KEY="…"`, `api_key: "…"`). An assignment
counts only when its value looks like a secret, not a stand-in for one (`_STAND_IN`): a match
withholds every cloud vendor from a `ci ask`, so `api_key: ${API_KEY}` in a pasted config must
not. It is a tripwire, not a guarantee: a credential with no recognisable shape passes. It
reports the *kind* found, never the value.
"""

from __future__ import annotations

import re

# The value of an assignment that is a stand-in, not a secret. Checked where the value starts, by
# every assignment pattern below (all case-insensitive):
# - a reference, template, mask, path or tag: $VAR ${VAR} $(cmd) <your-key> {{ x }} [REDACTED:…]
#   %VAR% *** ... ~/f /f !ENV, or a comparison (`token == x`, `token := x`);
# - x-runs and truncations anywhere in it: xxxx-xxxx, sk-...;
# - a placeholder word: your-…, changeme, example…, placeholder, redacted, dummy, replace…, insert…;
#   or None, null, nil, true, false, undefined;
# - code: a call or subscript (os.environ[...], get_token()) or a dotted name (self.token);
# - no letter at all: a number (TOKEN_LIMIT=10).
# Every look into the value is bounded (256 characters), so a long run such as `TOKEN=TOKEN=…`,
# where each name is a new place to try, costs linear time, not quadratic.
_STAND_IN = (
    r"(?![$<{\[(%*.~/!#@^=&|\\])"
    r"(?![^\s'\"`]{0,255}?(?:xxx|\.\.\.))"
    r"(?!(?:your|changeme|change[_-]me|example|placeholder|redacted|dummy|replace|insert)"
    r"|(?:none|null|nil|true|false|undefined)(?![\w-]))"
    r"(?![A-Za-z_][\w.]{0,127}[(\[])"
    r"(?![A-Za-z_]\w{0,63}(?:\.\w{1,63}){1,8}(?![\w.\-+/=~!@#%^*]))"
    r"(?=[^\s'\"`]{0,255}?[A-Za-z])"
)
# Characters of a secret written without quotes; anything else ends it. A value is 8 to 255 of them
# that stop there, not running on into a URL, a call or a template (`https:`, `get(`, `a${b}`), or
# 256 and more (a base64 key, say), matched whole whatever follows.
_TOKEN_CHARS = r"[A-Za-z0-9_\-+/=.~!@#%^*]"
_VALUE = rf"(?:{_TOKEN_CHARS}{{8,255}}(?![A-Za-z0-9_\-+/=.~!@#%^*:$(\[{{<])|{_TOKEN_CHARS}{{256,}})"
_PASSWORD_WORD = r"(?:PASSWORD|PASSWD|PWD|PASSPHRASE)"
_SECRET_WORD = rf"(?:{_PASSWORD_WORD}|SECRET|TOKEN|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY)"
_ENV_NAME = rf"(?-i:[A-Z0-9_]{{0,64}}?{_SECRET_WORD}(?:_KEY)?)"  # DB_PASSWORD, AWS_SECRET_ACCESS_KEY, SECRET_KEY

_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI-style secret key", re.compile(r"\bsk-(?!ant-)(?:proj-)?[A-Za-z0-9_-]{32,}")),
    ("AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Stripe secret key", re.compile(r"\b[rs]k_live_[0-9A-Za-z]{20,}")),
    ("JSON web token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("password assignment", re.compile(
        r"(?i)\b(?:password|passwd|api[_-]?key|secret)\s*[:=]\s*['\"]?" + _STAND_IN + r"(?P<v>[^\s'\"]{8,})")),
    # A name containing PASSWORD, PASSWD, PWD, PASSPHRASE, SECRET, TOKEN, API_KEY, ACCESS_KEY or
    # PRIVATE_KEY, given a value anywhere in a line (`export GITHUB_TOKEN=…`, `x=1; API_KEY="…"`).
    # 1. The .env, shell and compose shape: an upper-case name that ends in the word, then `=`
    #    (DB_PASSWORD=…), or `:` at the start of a line (POSTGRES_PASSWORD: …; mid-line, `GITHUB_TOKEN:
    #    required` is prose). Any value that is not a stand-in, letters alone included.
    # 2. A name that ends in a password word, then a quoted value, as code writes it
    #    (db_password = "…", "admin_pwd": "…"): letters alone count too. Not password_label = "Password".
    # 3. Any other name or spacing, as code writes them (cost_per_token = …, "deploy_token": "…"). Code
    #    holds such names all the time, so the value must look generated: a letter and a digit
    #    (MAX_TOKENS=128000 and TOKEN_LIMIT=10 are not secrets, nor is token = other_token).
    # The value is group `v`, so a caller can withhold it and leave the name in place.
    ("secret in an assignment", re.compile(
        rf"(?i)(?:(?<![A-Za-z0-9_]){_ENV_NAME}=['\"]?|(?m:^)[ \t]*{_ENV_NAME}:[ \t]*['\"]?"
        rf"|(?<![A-Za-z0-9_])[A-Za-z0-9_]{{0,64}}?{_PASSWORD_WORD}['\"]?[ \t]*[=:][ \t]*['\"]"
        rf"|(?<![A-Za-z0-9_])[A-Za-z0-9_]{{0,64}}?{_SECRET_WORD}(?:_[A-Za-z0-9]+)*['\"]?[ \t]*[=:][ \t]*['\"]?"
        rf"(?={_TOKEN_CHARS}{{0,255}}?[0-9]))"
        rf"{_STAND_IN}(?P<v>{_VALUE})")),
    ("secret in JSON or YAML", re.compile(
        r"(?i)[\"']?\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|"
        r"private[_-]?key)[\"']?[ \t]*:[ \t]*[\"']" + _STAND_IN + r"(?P<v>[^\"'\s]{6,})[\"']")),
    ("password in a URL", re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]{1,20}://[^\s/:@]{1,64}:(?P<v>[^\s/@]{3,128})@[^\s/]{2,}")),
)

LOCAL_VENDORS = frozenset({"local", "mock"})


def redact(text: str) -> tuple[str, list[str]]:
    """`text` with every credential-shaped match replaced by [REDACTED:<kind>], and the kinds."""
    out, kinds = text or "", []
    for kind, pat in _PATTERNS:
        out, n = pat.subn(f"[REDACTED:{kind}]", out)
        if n:
            kinds.append(kind)
    return out, kinds


def find_credentials(text: str) -> list[str]:
    """Kinds of credential-shaped strings in `text`, in pattern order, without the values."""
    return [kind for kind, pat in _PATTERNS if pat.search(text or "")]


# What the agent puts where a credential was (agent.py): a number per value per session, and the kind.
WITHHELD = re.compile(r"\[withheld credential #(\d{1,6}): [A-Za-z ]{1,40}\]")


def withhold(text: str, placeholder) -> tuple[str, list[str]]:
    """`text` with the value of every credential-shaped match replaced by `placeholder(value, kind)`, and
    the kinds replaced, in order. Unlike `redact`, the name in an assignment stays (`DB_PASSWORD=` then
    the placeholder), so a model can still read the code around it; the caller keeps the values."""
    out, kinds = text or "", []
    for kind, pat in _PATTERNS:
        def sub(m: re.Match, kind: str = kind, has_v: bool = "v" in pat.groupindex) -> str:
            s, e = m.span("v") if has_v and m.start("v") >= 0 else m.span()
            kinds.append(kind)
            return m.string[m.start():s] + placeholder(m.string[s:e], kind) + m.string[e:m.end()]
        out = pat.sub(sub, out)
    return out, kinds
