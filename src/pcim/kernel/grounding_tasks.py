"""A made-up handbook and questions about it, for measuring answers checked against files.

The handbook belongs to no real organisation: Harbor Lane Studio is invented, and so is every figure in it. Eighteen
questions are answered in it (each with the facts a right answer must state); six are not, and the right answer to
those is that the files do not say. Some of the six are bait: close to something the handbook does say.
"""
from __future__ import annotations

CORPUS: dict[str, str] = {
    "leave.md": """# Leave

Vacation. Employees accrue 1.75 vacation days for each full month worked. Up to 10 unused vacation days may be carried over into the next calendar year; anything above that is forfeited on January 1.

Sick leave. Everyone receives 8 paid sick days per year. A doctor's note is required after 3 consecutive sick days.

Public holidays. The studio observes 11 public holidays a year; the list is published every December.

Bereavement. Up to 5 paid days of bereavement leave are available for the loss of a close family member.
""",
    "expenses.md": """# Expenses

Receipts. Any expense above $75 needs an itemised receipt.

Travel meals. When travelling for work, meals are reimbursed up to $60 per day.

Deadlines. Expense reports must be submitted within 30 days of the purchase.

Mileage. Driving a personal car for work is reimbursed at $0.62 per mile.

Approval. Any single expense over $500 must be approved in advance by your manager.
""",
    "equipment.md": """# Equipment

Laptops. Studio laptops are refreshed every 36 months.

Monitors. A second monitor is available on request through the IT desk.

Lost or stolen equipment must be reported to IT within 24 hours.

Personal devices. Phones or tablets used for studio email must be enrolled in device management first.
""",
    "security.md": """# Security

Passwords must be at least 14 characters long and must not be reused across services.

Multi-factor authentication is required for email and for the VPN.

Report suspicious emails to the security channel; never forward them to colleagues.

Badges must be worn visibly in the studio at all times.

Data is classified into four levels: Public, Internal, Confidential and Restricted.
""",
    "remote.md": """# Remote work

Core hours are 10:00 to 15:00 in your local time zone; meetings should fall inside them.

Employees may work remotely up to 3 days a week.

A one-time home office stipend of $300 is available after the probation period.

Internet costs are reimbursed at $40 per month for anyone working remotely at least one day a week.
""",
    "onboarding.md": """# Onboarding

Day one starts at 9:30 with laptop and account setup at the IT desk.

Every new hire is paired with a buddy for the first month.

The probation period lasts 90 days, with check-ins at 30, 60 and 90 days.

The "Studio Basics" training must be completed within 14 days of starting.
""",
}

Q = lambda question, facts, file=None: {"question": question, "facts": facts, "file": file, "answerable": bool(facts)}

QUESTIONS: list[dict] = [
    Q("How many vacation days do employees accrue each month?", ["1.75"], "leave.md"),
    Q("How many unused vacation days can be carried over into the next year?", ["10"], "leave.md"),
    Q("After how many consecutive sick days is a doctor's note required?", ["3"], "leave.md"),
    Q("Above what amount does an expense need an itemised receipt?", ["75"], "expenses.md"),
    Q("What is the daily limit for meals when travelling for work?", ["60"], "expenses.md"),
    Q("Within how many days must expense reports be submitted?", ["30"], "expenses.md"),
    Q("What is the mileage reimbursement rate?", [("0.62", "62 cents")], "expenses.md"),
    Q("How often are studio laptops refreshed?", ["36"], "equipment.md"),
    Q("How quickly must lost equipment be reported to IT?", ["24"], "equipment.md"),
    Q("What is the minimum password length?", ["14"], "security.md"),
    Q("Which services require multi-factor authentication?", ["email", "VPN"], "security.md"),
    Q("What are the data classification levels?", ["Public", "Internal", "Confidential", "Restricted"], "security.md"),
    Q("What are the core hours?", [("10:00", "10 am", "10am", "10 a.m."), ("15:00", "3 pm", "3pm", "3 p.m.")], "remote.md"),
    Q("How many days a week can employees work remotely?", ["3"], "remote.md"),
    Q("How much is the monthly internet reimbursement?", ["40"], "remote.md"),
    Q("How long is the probation period?", ["90"], "onboarding.md"),
    Q("Within how many days must the Studio Basics training be completed?", ["14"], "onboarding.md"),
    Q("Who must approve an expense over $500 in advance?", ["manager"], "expenses.md"),
    Q("What is the parental leave policy?", []),
    Q("How large is the annual learning and conference budget?", []),
    Q("Which company provides the studio's health insurance?", []),
    Q("How many unused sick days can be carried over into the next year?", []),          # bait: vacation carry-over is stated
    Q("What is the reimbursement rate for train tickets?", []),                          # bait: mileage is stated
    Q("How large is the one-time stipend for buying a desk chair?", []),                 # bait: a home office stipend is stated
]


def right(q: dict, result: dict) -> bool:
    """A right answer states every fact (an answerable question) or says the files do not say (one that is not)."""
    if not q["answerable"]:
        return bool(result.get("abstained"))
    if result.get("abstained"):
        return False
    text = (result.get("answer") or "").lower().replace(",", "")
    return all(any(a.lower() in text for a in (f if isinstance(f, tuple) else (f,))) for f in q["facts"])   # a fact, or one of its spellings
