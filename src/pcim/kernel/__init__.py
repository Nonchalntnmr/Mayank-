"""MAYANK's kernel: twenty specialist agents over one store, one event bus and one scheduler.

    from pcim.kernel import Kernel
    k = Kernel.open()                          # ALTER's identity, memory and models when set up
    k.run("what is 15% of 80")                 # local: no model needed, checked a second way
    k.run("draft a note to my landlord", allow_models=True)

core.py (contract, store, bus, scheduler) · decide.py (the mathematics) · agents.py (the twenty) ·
solvers.py (local computation) · runtime.py (a run) · cli.py (`mayank`) · scenarios.py and bench.py
(the evaluation suite).
"""


def __getattr__(name):   # `Kernel` loads on first use: `mayank do --background` and `mayank queue` start without it
    if name == "Kernel":
        from .runtime import Kernel
        return Kernel
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
