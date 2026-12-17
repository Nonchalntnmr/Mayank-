"""MAYANK's terminal and its shared runtime: one cognitive runtime, two windows onto it.

    design    the website's tokens (colours, wordmark), shared by the terminal and the page
    bus       the session: an event log both windows write and read (sealed in the store)
    session   the current turn rebuilt from those events (the page has the same reducer)
    runtime   a question from intent to verified claims, one event per step
    verify    Third Eye for an answer: each claim, its evidence, and how that was found
    nucleus   the person's records as particles, moved only by events
    braille   the Unicode Braille canvas the nucleus draws on
    blocks    an answer as intelligence objects (no raw Markdown)
    screen    a diffing cell buffer, truecolor / 256 / none
    tui       `mayank`: the terminal itself
"""
