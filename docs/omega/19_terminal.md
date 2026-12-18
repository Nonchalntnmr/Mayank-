# 19. Terminal experience: audit and design (phase 1)

Agent 19, Terminal Experience Architect. Read-only audit of `mayank` (the full-screen view, `src/pcim/horizon/`) on branch `omega/integrate` at 10b6d73. Nothing in the repository was changed except this file. No model was called: the temp store was created with `pcim init --providers mock`, so every answer below comes from the offline mock provider, and calculations come from the kernel (no model).

## 0. Method

- Entry point: `pyproject.toml:51` (`mayank = "pcim.front:main"`), `front.py:1038-1043` (`_main`: no argument and a real tty goes to `interactive()`, `front.py:1013`, which calls `tui.run`, `tui.py:1588`). `wants_tui()` is `front.py:1006`.
- Harness (kept outside the repo, in `/private/tmp/claude-501/omega/a19/tools/drive.py`): Python `pty.fork`, window size set with `TIOCSWINSZ`, keystrokes written to the master, all output bytes fed to a small VT parser (CUP, SGR, ED, EL, DECSET 1049; `pyte` is not installed), screen text read back at labelled instants. Stores: `PCIM_HOME=/private/tmp/claude-501/omega/a19/h1` (four plain memories), `h_none` (empty, for the boot error). `PCIM_EMBEDDER=hashing-512`, `HOME` pointed at an empty directory, `TERM=xterm-256color`, `COLORTERM=truecolor`.
- Sizes: 120x40, 80x24, 60x20, plus 40x12 and live resizes. Variants: default, `MAYANK_REDUCED_MOTION=1`, `MAYANK_LITE=1`, `NO_COLOR=1`.
- Also read and run: `docs/MAYANK_TERMINAL.md`, `scripts/bench_horizon.py`, `tests/test_horizon.py` (layout test at line 389 only asserts that the grid has the right size, not that anything useful is visible).
- Limits: a model call that takes seconds cannot be reproduced offline (the mock answers in about 10 ms), so the "while a model works" states and the interrupt path were read in code, not watched. The embedder is the hashing one, so the start-up numbers exclude the MiniLM load that the doc quotes. Braille characters in the frames are the nucleus; they are real output, not noise from the capture.

## 1. What the view is

One 24 fps (12 at rest, 4 after 45 s) cell-diffed renderer (`screen.py:107-138`) on the main thread, a worker thread for jobs (`tui.py:1144`, `worker`), a poller thread that mirrors other windows' session events and every audit-chain entry (`tui.py:1454`, `poller`), and a pure state object (`tui.py:82`, `App`). The left or top pane is the nucleus (braille canvas, `nucleus.py`, `braille.py`), the right or bottom pane is a scrolling text view (`App.content`, `view_*`), row `H-2` is the composer, row `H-1` is a hint or a toast, row 1 is the wordmark plus a state label (`App.draw`, `tui.py:483-500`).

Layout rule (`tui.py:472-481`): width below 46 or height below 14, no nucleus; width 104 and up, side by side (nucleus 46%); otherwise the nucleus takes `max(7, 42% of the height)` rows and the text gets the rest. That last rule is the source of the worst defect below.

## 2. Frames captured

Every frame below is the screen read back from the pseudo-terminal, not a mock-up. Times are from process start.

### 120x40

**120x40 idle (home), 2 s after launch**

```text
   M A Y A N K

                                                          N E W   T H I S   W E E K
                                                            memory · Eigenvalues of symmetric matrices are real · 2m
                                                            ago
                                                            memory · I switched from Vim to Helix in March · 2m ago
                          ⠠⢀ ⡀                              memory · My thesis advisor prefers short weekly updates ·
                         ⠊⢀⣦⢶⣶⣤⡀ ⠠                          2m ago
                      ⠈   ⣾⣿⣿⣿⣿⡗  ⠄                         memory · I study linear algebra on Tuesday mornings · 2m
                      ⠁ ⢈ ⣹⣿⣿⣿⣲⠃⠥⠠⠠                         ago
                       ⠤⡀⠂⣀⣿⣿⢓⢿⠁⠔⠐
                      ⣌⠲⣓⣊⣀⣳⣿⣄⣔⣉⣲⠲⣄                       Y O U   C O U L D   A L S O
                    ⡄ ⡛⣺⠣⣠⣻⣿⣿⣿⣇⡨⠈⢲⠈⡀                        Teach it what helps you: 6 of your answers carried
                  ⠂  ⣠⢳⡟⢡⢙⣶⣷⣿⢿⣿⣿ ⡘⡏⢆⠆                       records MAYANK could learn about, and none has a verdict.
                  ⡀⡡⡄⡌⠜⣶⠓⣗⣽⣿⣿⡇⣝⣇⣯⣧⢻⣹                        /discover shows how
                   ⠬⠰⢚⡫⣷⠕⢮⣿⣿⣾⣿⠫⣿⢂⡓⣇⡏⡏  ⠐
                    ⢘⢸⣸⣼⢾⢽⣺⣗⣿⣷⢤⡿⠹⢤⢬⡕⢧⠠   ⠠                11 records · 30 relations · placed by hashing-512 · 1 marke
                   ⠈⢸⡸⠃⡄⠶⣾⣿⡿⢸⣷⠬⡛⣦⡒⢼⣾⢕
                ⠈ ⡀ ⢸⢷⡇⣡⣾⢯⣷⣿⣿⣿⣻⣜⠢⡇⢆⡽⡭⠐
                 ⠠ ⡀⠌⣿⡸⢦⣷⠿⣿⡏⣧⣼⢋⣏⢧⠇⠄⢸⡇⢀
                   ⠈⠉⠻⡆⢩⣛⠶⣿⣌⠌⢿⢎⣬⢝⠇ ⡽⠁⠂
                    ⠄⢀ ⢡⣮⠞⣷⢸⠳⢺⣟⠇⣺⢄⠠⠈  ⠐⠠
                    ⡀⠠  ⣿⣸⣷⣾⡵⢸⣷⣽⢨⠁⡀  ⠈
                      ⠑⠄⣕⢸⣶⡿⢡⢹⡷⡇⣹   ⡁
                    ⠐   ⡗⢺⢿⡇⢆⢴⣿⡕⢺ ⠂⡀
                      ⡠ ⡏⣾⠡⠇⠰⡸⣼⡿⢹⠃
                   ⠈  ⠁⠍⣯⣾⢼ ⠰⠲⣻⣧⢸  ⠘
                        ⣧⡇⣞  ⠐⡏⣷⢬ ⠄
                       ⠉⢦⣇⡃⢀  ⣫⣿⢿
                      ⠠ ⢴⣿  ⡀⠁⠸⡧⠇   ⠁
                      ⠁⢰⣭⣙   ⢠ ⣺⡇
                       ⠎⢹⠛  ⠠ ⠈⠿⠋⠂
                        ⠂⠁




   › ask anything  ·  /m searches your records  ·  ? keys
```

**120x40 a question typed, not sent**

```text
   M A Y A N K

                                                          N E W   T H I S   W E E K
                                                            memory · Eigenvalues of symmetric matrices are real · 2m
                                                            ago
                                                            memory · I switched from Vim to Helix in March · 2m ago
                                                            memory · My thesis advisor prefers short weekly updates ·
                         ⡠⠈⣀⣡⣦⡀  ⡀                          2m ago
                       ⠄  ⣰⣿⣿⣿⣿⡧  ⡀                         memory · I study linear algebra on Tuesday mornings · 2m
                      ⠐ ⠐ ⢻⣿⣿⣟⢽⣇⢂ ⢀                         ago
                       ⣀⠈⠄ ⣿⣿⠝⡿⣂⠠⠅
                      ⡀⣢⡼⠴⠉⢿⣿⡈⡸⠢⣤⢤⡀                       Y O U   C O U L D   A L S O
                    ⢀ ⠹⢱⡾⣉⢿⣷⣿⣻⡍⢙⠑⢦⢉                         Teach it what helps you: 6 of your answers carried
                  ⠠ ⠈ ⡎⣞⢂⡫⣿⣷⣿⢯⣿⣿⠄⣼⡰⢐                        records MAYANK could learn about, and none has a verdict.
                    ⣂⢈⢹⡷⠱⣾⢿⣿⣿⡏⣿⣇⣟⠇⢧⣇                        /discover shows how
                  ⠈⢈⡁⡬⣟⣿⡕⣿⣿⣾⣽⣿⠿⣿⢘⡹⣼⣝⡆  ⠂
                    ⢀⣧⣏⣿⢶⣾⣿⡾⢿⣷⣔⣿⢡⣠⣅⡗⡇⠄  ⠠                 11 records · 30 relations · placed by hashing-512 · 1 marke
                    ⠁⣳⠿⡆⢶⣮⣿⡿⢹⣷⢸⢽⣤⠦⢹⣯⡃
                 ⠁⢀  ⣿⡷⢸⣶⢧⣷⣾⣿⣿⣣⣴⠪⡖⢄⡽⡥⠂
                  ⠄ ⡠⢹⣏⠶⢱⠵⣿⡏⡷⣸⢯⣿⢣⠣⠄⢺⡇⢀
                    ⠉⠘⡷⠱⣹⠖⣿⡤⡅⣿⢮⣮⢼ ⠈⡟⠐
                    ⠠ ⠄⠑⢽⡶⣷⢰⠒⢻⡿⠳⢹⣀⠐⠁  ⠐⠠
                    ⠠⠐⡀ ⣾⡸⣾⣾⡼⢸⣟⡟⢬⠡ ⢀ ⠁
                      ⠈⠄⣾⢸⣶⡾⢠⠸⡿⡮⢸  ⠠
                     ⠁  ⣾⢹⣶⣇⠇⣼⢿⣖⣹ ⠨
                    ⡀ ⢰⢀⣿⢽ ⡇⠐⠼⣼⡝⢸⠁ ⡀
                       ⠂⣿⡻⠻⠇⠘⠪⣽⡇⣸  ⠈
                       ⢠⢵⣯⣿  ⠐⣯⡯⡲ ⠐
                        ⠸⣇⠇ ⠂⠠⢣⣇⡇  ⢀
                      ⢈ ⡊⣷⠁ ⠄ ⠐⢧⡃
                       ⢀⣿⣿⡀  ⠨⢠⣿⡧
                       ⠈ ⠇  ⠈ ⠈⠋ ⠁
                        ⠁




   › what should I study next
```

**120x40 local calculation: `what is 17 * 23`**

```text
   M A Y A N K

                                                          › what is 17 * 23

                                                            none of your records is about this
                         kernel ⠈  ⠈  ⠠                     a calculation MAYANK's solvers recognise: computed here
                        ⡀   ⢸⠃           ⠈                  and checked a second way, no model
                     ⠠      ⢠                ⠁              answered by kernel, no model · in 0.0 s · 0 record(s)
                    ⠂   ⡀  ⠐⢠ ⢐    ⡀            ⠂           sent · verified
            ⡀  ⠐  ⠂⠈  ⠁⠁⠁   ⡠    ⠚⠃⠔ ⢀            ⠠         ✓ independent recomputation: recomputed with exact
         ⠐      ⠨⠂⠁⢀   ⠈   ⠈⢈  ⠊⠘      ⠈⠠ ⡀                   fractions, and every number given is used
       ⠐       ⡀   ⠐   ⡀   ⠂⢈⠐⠁ ⠃⠈ ⠠   ⠂ ⠁  ⠄        ⠂
      ⠂     ⠂⠅ ⠁        ⠁  ⠐⢉  ⠚         ⢀  ⠠⠐            391
     ⠁        ⢁⢀  ⠁    ⠄  ⠊ ⢊ ⠠⠃   ⢁ ⠐ ⠎  ⠂⠁ ⠃⠈⢀⠁⠃⡀    ⠈
    ⠈    ⠠ ⠐ ⠂     ⢀   ⢀⡘   ⢈ ⠘⢐ ⠐            ⠠    ⠔      C L A I M S
    ⠈⡀  ⠐   ⠠   ⡀   ⠁  ⠊⠋⠙⠒⠤⣈⠐⠁    ⠈ ⠄ ⠐   ⠈⠄   ⡀ ⠠  ⡀      1 computed and checked
      ⡀  ⠈  ⠐         ⠐⠃⠌⠒⢀ ⢈⠋⠒⠢⢄⡀⡀            ⡀ ⠁ ⠁        ✓ 391
        ⠄⠈  ⠁      ⠂  ⠘  ⠈⠢ ⢘    ⠈⠁⠶⠆⢀⠈    ⠁      ⠂   ⠈
       ⠉⠠   ⠂  ⠈ ⡀ ⠄⠈ ⠃⠠  ⠈⠂⢋  ⠂ ⠠⠂ ⡀ ⠁⠐⠄⡀⣁  ⠠ ⠈⠠⠄⠁    ⠁
        ⠈⢀⠄ ⡈    ⠐  ⠂⠸⠆    ⠘⠌   ⠔           ⠲⣤⠠        ⠄
        ⠂  ⠔  ⢀ ⠑     ⠆⠄⠠  ⠃⠘ ⠠⠂ ⠈    ⠠ ⠠⠄⠈⠡   ⠐ ⠤    ⠐
       ⠐    ⠈⠌ ⠠     ⠠⠰   ⠘  ⠜⠐    ⢀⢀⠤⠐⠁    ⠂⠁       ⠠
         ⠄ ⠁⠂⠂  ⠂⠈⠐⢀   ⠆ ⠐⠁⠢⠂⡀⠘ ⢀⠄⠐⠁    ⠠⠁   ⠂  ⢄ ⢀ ⠈
          ⢁⠁ ⢀ ⠐      ⠁⠰⠄⠊⢔ ⢀⡀⠐⠚⠁    ⢐    ⡀   ⠄⡀ ⠂
          ⡁ ⠁ ⠂     ⠠⡀  ⣲⡄⠐⠂⠈⠁ ⠄⠘⠠⡀ ⠄ ⠄ ⠠⠁⠐ ⠐⠂⡀        ⡀
         ⠐  ⡀⠄⠈   ⠄     ⠘⠋⠂⠤ ⡀⢀  ⠕    ⠐      ⠄
         ⠐⡀    ⠠ ⠢     ⠄  ⡀  ⠈⠈⠢ ⣀⠑⠄     ⠊ ⡀         ⠠
           ⠂⢀ ⠈ ⢀⠄ ⢀  ⠔   ⠁ ⠁     ⢀⠳⠆⠠   ⠠
              ⠈ ⠈ ⢈⠠   ⠁  ⡀    ⠈     ⡀⠂            ⠄
                    ⠠   ⠅    ⠅⡀  ⠁ ⠂
                      ⠠                         ⠈
                         ⠂  ⣤⡄             ⡀ ⠐
                           ⠈⠉⠁⠠  ⡀  ⡀  ⠐




   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)  ·  esc home
```

**120x40 `?` (help)**

```text
   M A Y A N K

                                                          K E Y S                                                     │

                                                          enter          ask (or run a /command)            tab
                         kernel ⠁  ⠁ ⠠                    ↑ ↓            history in the composer; selection in a list
                          ⠈ ⢸⠃          ⠈  ⢀              esc            back                                pgup pgd
                     ⠠  ⠁   ⢠                             ctrl-c         stop a running calculation; quit when idle (
                    ⡀     ⢀⠂⢠⠐⡀ ⢀⡀⡀           ⠈
              ⠄  ⠐⠠  ⠂⠁⠂  ⢀ ⠠  ⡂⡈⠁⠄⢂             ⠐
         ⡀ ⠁    ⠢ ⠂    ⠐   ⠈⢈ ⠐⢀⠉     ⠈⢀⡠           ⡀     C O M M A N D S
       ⠄        ⠈ ⠈⠠       ⠐⢈⠊ ⡈⠁  ⠐   ⠂   ⠐
     ⠠     ⠠⠠  ⠊      ⠐⠈   ⠐⢉ ⢀⠃   ⢀     ⢀ ⡈⠂⡀⢀⢀⡀     ⡀   /m TEXT        search your records (also: /memory)
     ⠂      ⠁ ⠐   ⠐    ⢀  ⠊ ⢪ ⡈     ⡀ ⠃⠊  ⠁ ⠁  ⠄ ⠁⠄       /check         put the claims to a second model (one model
     ⠂     ⠠  ⠌⠁       ⢀⡘   ⢈⢀⠁ ⠆ ⠂ ⡀       ⡀ ⠐   ⠒       /home          what needs you now                 /cockpit
     ⠂  ⢀⠈   ⢀    ⠐ ⠁  ⠊⠃⠑⠃⢤⣈⡈⠈    ⠄    ⠂  ⠂   ⠠ ⡀⠂ ⠠  ⠂  /why           the last answer's receipt: route and why, mo
      ⠂  ⠂   ⠄  ⠈     ⠐⠃⠈⡂⠐ ⢈⠉⠃⠰⡂⢀⣀            ⠄  ⠁   ⡀   /plan TEXT     make TEXT an objective (an ambition, said pl
      ⠈ ⡀ ⠂⠐ ⠂     ⠠  ⠊⠂ ⠈⠂⠄⢈    ⠈⠁⠨⠶ ⡀⠁   ⠈     ⢁     ⡀  /answer TEXT   answer the objective's questions, in your wo
       ⠐ ⢀   ⠄  ⡐   ⠄⠘  ⠄ ⠈⠂⢋   ⠂ ⠔  ⠄⠈ ⠪⢀⣀   ⠌⠂ ⠂        /approve       approve the objective; in a project folder i
        ⠂ ⢠  ⠁    ⠐  ⠷     ⠘⠈⠄ ⠂⠠⠂         ⡠⠲⠖         ⠂  still waits for you)
        ⠐ ⠠ ⠐⠁ ⢀ ⠑   ⢐⠄  ⠠ ⠃⠘  ⠔  ⠁    ⣂ ⠒  ⡂   ⠒⠠    ⠈   /allow [all]   let the action it waits on go ahead · /deny
        ⠂    ⠐⠌ ⠠     ⠰   ⠘  ⠸⠂⠂   ⡀⠤⠔   ⢀⠈         ⢀⠐    /done ID       you did your part (a step or outcome only yo
         ⠄  ⠁⠂⠄⠂  ⠐⠐⢀  ⠆  ⠃⢀⠖ ⠘ ⠠⠄⠈    ⠂     ⠈  ⠄  ⡀      /autonomy low  in this project, low-risk writes and test ru
          ⠐⡀⠂   ⠐      ⠱⠐⠜⠠⢂⢀⠄⠐⠙ ⠁  ⡀ ⠐   ⢀  ⠂ ⢀ ⠈        risk always asks · /autonomy off · /autonomy: what is grant
          ⢈ ⠁ ⠘     ⠄⠠  ⢄⡇⠐⠂ ⠈⠁ ⠵ ⠠⠄⠠  ⠄⠁⠄ ⠐ ⠈⢀       ⠠   /yes /no       did that answer work? (/fixed: it did, after
          ⠐ ⡀⠠ ⠈   ⠄    ⠘⠃⠐⠅⢀⡀ ⢀⠂⠑     ⠁  ⡀ ⠠             /discover      what MAYANK can do for you that you have not
          ⢂     ⠰ ⠄     ⠂⣀   ⠁⠐⠄⢀⡀⠑⠠    ⠂  ⠄         ⠂    the exact command · enter on one puts it in the composer ·
           ⠂⢀ ⡀⠁⠄ ⠤  ⠐⠠     ⠈   ⡀⢀⠐⠷  ⠄  ⠠                /plain         the classic session (goals in a project fold
                ⠁  ⢡  ⠈   ⠠ ⢀       ⠠ ⠐           ⠠       /halt /resume  the stop-all switch (the same one the page u
                     ⠠  ⠃    ⠄⠄  ⠈ ⠁                      /forget        delete this session's log          /lite
                       ⠐                        ⠁         /model NAME    answer with this model from now on (e.g. /mo
                          ⠂ ⣤⡄            ⢀  ⠁            /model auto    let routing choose again           /model
                            ⠉⠁ ⠄ ⢀  ⡀  ⠐                  /quit

                                                          W H A T   Y O U   S E E


   › ask anything  ·  /m searches your records  ·  ? keys
     esc back
```

**120x40 error as a toast: `/frobnicate x`**

```text
   M A Y A N K

                                                          › what is 17 * 23

                                                            none of your records is about this
                         kernel⠁ ⠈  ⠄  ⡀                    a calculation MAYANK's solvers recognise: computed here
                          ⠁ ⢸⠃            ⠄                 and checked a second way, no model
                     ⢀ ⠈    ⢠                ⠄              answered by kernel, no model · in 0.0 s · 0 record(s)
                          ⠄ ⢠⢀  ⣀⡀                          sent · verified
               ⠠   ⠠⠡⠐⠠ ⠁   ⠰ ⢀⢈⠙⡀⠐  ⢀         ⠈            ✓ independent recomputation: recomputed with exact
          ⡀ ⠈  ⢀  ⠌    ⠐ ⠁ ⠈⢈⡀⠁⡁⠈    ⢀⡀ ⠂         ⠐           fractions, and every number given is used
        ⠂      ⠈ ⠂  ⡀      ⢠⢈ ⢁⠁   ⠐  ⠈  ⡀⠈
      ⠐     ⢀  ⠠⠄    ⠄  ⠁ ⢀⠈⢈ ⡈⠐    ⡀   ⡀ ⢄⡠⠁⠤⠐⠠⢀   ⠠     391
     ⠈     ⠘   ⠠   ⠄    ⡀⡀⠡ ⢈⢂⠁     ⢁ ⠈⠈      ⠐  ⠁
     ⢈       ⠂ ⡐       ⢀⡈   ⢈⡈  ⠐⠄⠈ ⢀       ⠄ ⠈ ⢈⠁        C L A I M S
      ⠄   ⠂ ⠁    ⠄   ⠂ ⠘⢉⠐⠒⢁⣨⣁ ⠈ ⠄      ⠈⠈    ⠐ ⢠  ⠁ ⠈      1 computed and checked
      ⠠ ⢈     ⡈  ⠐    ⠐⠁⠄⢁⡀⠐⢈⠈⠊⠡⡐⠂⢀⡄   ⢀    ⡀  ⠂    ⠠       ✓ 391
       ⠠  ⠠⠄  ⠠     ⠠ ⠋ ⠠ ⠂ ⣍    ⠈⠁⠠⠜⢛       ⠠ ⠁ ⠄    ⠄⠁
       ⢀⠐⠄    ⢀  ⠠   ⡘⠐  ⠠⠘⢈⢈    ⠁ ⠊  ⠍⠐⠂ ⣠  ⠐⠐  ⠁
        ⠄ ⠈⢀  ⠃    ⠠⠸⠆⠄    ⡘⠈ ⠄  ⠘       ⣀ ⠊⠛         ⢈⠄
         ⠠⡀ ⠁ ⠌   ⠢⢀ ⠰     ⠅⠘   ⠃  ⠈   ⠔⠂ ⡀  ⠂  ⠉⠂    ⡀
        ⠠      ⢒⠈ ⡀   ⢄⠠  ⠘  ⠑⠊ ⠐ ⠐⡠ ⠪  ⠁ ⢀   ⡀      ⠄ ⡀
         ⠄   ⠁⠄⠠    ⠒ ⡀⡄ ⢀⠃ ⠠⠂⠑⢀ ⠔⡀  ⠁          ⠂ ⢀⠠
           ⠂ ⠂   ⠐     ⠠⡂⠘⠢⠔ ⡠ ⠑ ⠠    ⡀⠐   ⢀⠁   ⠠
           ⢊⠈  ⠐⠁ ⠠   ⠠ ⢠⢣⠂⠒  ⠠⠁⠃⠂ ⠐⠄ ⠂ ⠄ ⠐ ⠈ ⠩      ⠐
           ⠐⠠ ⠠  ⠁  ⠄    ⠛⠐⠄⢁⡀⠈ ⢀⠃      ⠁ ⢀ ⠂
           ⡂   ⠈  ⠂⠄   ⠠⡀⠂    ⠐⠂⢀⡀⠃ ⠠  ⠂   ⠄        ⠐
           ⠐⠠⢀ ⢁⠄⠠ ⠠⠈ ⡀⠠     ⠈  ⠠⡀⠐⠷  ⠐  ⠄
                   ⠘ ⠄     ⠄⡀     ⡀ ⠄ ⠐           ⠂
                      ⠠ ⠉    ⠐⠂    ⠁           ⢀
                        ⠐
                          ⠈ ⣤⡄            ⢀  ⠁
                            ⠉⠁ ⠐  ⠄ ⠠  ⠈




   › ask anything  ·  /m searches your records  ·  ? keys
     no command /frobnicate; ? lists them
```

**120x40 error as a state: no identity in PCIM_HOME (boot error)**

```text
   M A Y A N K

                                                          No CI identity in /private/tmp/claude-501/omega/a19/h_none.
                                                          Create one first: alter setup (or: pcim init --user <id>
                                                          --providers claude-cli)

                          ⠠⢀ ⡀
                         ⠊⢀⣦⢶⣶⣤⡀ ⠠
                      ⠈   ⣾⣿⣿⣿⣿⡗  ⠄
                      ⠁ ⢈ ⣹⣏⣻⣿⣲⠃⠥⢀⠠
                       ⠤⡀⠂⣀⡿⣹⢓⢿⠁⠔⠐
                      ⣌⠖⣓⣊⣀⡀⠸⣄⣔⣉⣶⠲⣄
                    ⡄ ⡛⣻⠣⣠⣻⡫⢻⣿⣇⡨⠈⢲⠈⡀
                  ⠂  ⣠⢳⠟⢡⠙⣦⣷⣟⢿⣿⣿ ⡘⡏⢆⠆
                  ⡀⡡⡄⡌⠜⣺⠒⣗⣽⢯⣿⡇⣽⣇⡯⣧⣻⣻
                   ⠬⠰⢚⢫⡣⠠⢯⡿⣹⣾⣻⠫⣿⢊⡓⣇⡏⡍  ⠐
                    ⢘⢸⣸⢈⢌⢽⣘⣕⣯⣽⢤⡿⠹⢤⢬⡕⢧⠠   ⠠
                   ⠈⢸⡺⠃⡀⠤⣸⠷⡪⢸⣇⠬⡛⣦⡒⢼⣼⡕
                ⠈ ⡀ ⢸⢷⡃⡁⡾⠫⣕⣿⣿⣟⣺⣜⡢⡇⢆⡽⡭⠐
                 ⠠ ⡀⠌⣿⡸⠆⣷⠿⣯⠋⣧⡌⢋⣯⢧⠇⠄⢸⡇⢀
                   ⠈⠉⢻⡄⢉⣛⠰⠏⢌⠌⢯⢈⣬⣝⠇ ⡿⠁⠂
                    ⠄⢀ ⠁⣮⠎⣇⢸⠳⢺⢚⠇⣺⢄⠠⠁  ⠐⠠
                    ⡀⠠  ⡿⡰⡇⣻⠱⢸⢰⣽⢨⠁⡀  ⠈
                      ⠑⠄⣕⠸⡀⡟⠁⢹⡢⡇⣹   ⡁
                    ⠐   ⡗⢺⠯⡇⢂⢰⢽⡕⢺ ⠂⡀
                      ⡠ ⡏⣞⢡⠇ ⡨⠈⡿⢻⠃
                   ⠈  ⠁⠍⡏⢾⢼ ⠰⠐⡓⣧⢸  ⠘
                        ⣇⡆⣞   ⡇⢭⢬ ⠂
                       ⠉⢆⣇⡃⢀  ⣫⣻⢿
                      ⠠ ⢴⢻  ⡀⠁⠸⠢⠇   ⠁
                      ⠁⢰⣥⣸   ⢠ ⣸⡇
                       ⠎⢹⠛  ⠠ ⠈⠻⠋⠂
                        ⠐⠁




   › ask anything  ·  /m searches your records  ·  ? keys
```

**120x40 a model-routed question (offline mock provider), answered**

```text
   M A Y A N K

                                                          › what should I study next?

                                                            for you: execute mode · balanced routing
                       mock-agent ⠄  ⠠                      3 of your records are about this
                         ⠄  ⢸⠃           ⠁  ⡀               answered by mock:mock-agent · in 0.0 s · 4 record(s) sent
                    ⡀ ⠂     ⢸                  ⢀            · a test double, not a model
                  ⡀ ⡀   ⢤   ⢸⠢   ⠄
             ⠄  ⠁ ⠠⡀⡀   ⡀ ⠈ ⡸  ⢁ ⠈  ⡈ ⡀           ⠁       [mock model] Request: what should I study next? I was given
          ⠂    ⠈       ⠄    ⢸    ⠁    ⠁  ⠄⠄         ⠠     4 note(s) about you: [1] I study linear algebra on Tuesday
       ⠐     ⡐⠂⠐   ⠁  ⠠   ⠐ ⢸      ⡀ ⠄ ⡀ ⠂ ⠠  ⠐           mornings [2] I switched from Vim to Helix in March [3] My
      ⠁     ⠠  ⠁ ⡀    ⣀     ⢸ ⠂              ⠂        ⠐   thesis advisor prefers short weekly updates [4] Eigenvalues
    ⠐      ⡄  ⠂    ⠂  ⡏ ⠤ ⠐ ⢸    ⣀⢂ ⠄ ⡀ ⠂⠠⠄⠂⠆⢀ ⢀ ⠁        of symmetric matrices are real
    ⠂    ⠨        ⠄   ⡄ ⢀ ⠈⠂⢸⡀⡂ ⡂⡍⢁           ⠈⠠ ⠂⠄⠈
    ⠈     ⠈⠠  ⠐       ⡄ ⠁ ⠄ ⢹ ⢐⠌⢀⠉ ⠁⢀ ⠄ ⢀ ⠠  ⠐     ⠐ ⠐    C L A I M S
     ⠁   ⠂⠄⠁   ⡀    ⠈ ⡄ ⠁  ⠈⢸⡀⠁⠠⡀⠇⠠⠄ ⠁⡀       ⠈ ⢀⠄ ⠈⡀ ⠄     4 near your records
     ⠐ ⠨ ⢀ ⠰⡆⠐⡄⠠⠄⠈⢴⢆⢬⢤⣠⠄⣐⡀⣀⡀⣸⡁   ⢠  ⠘⠂⢈⣀ ⠐   ⠈     ⢀   ⡀    ● I study linear algebra on Tuesday mornings
      ⠈  ⢀ ⠄ ⡐⠄ ⠐  ⡂⠁⢢    ⢀⠈⢹⠂⠉⠉⠉⠉⡒⠒⢒⠒⣒⠒⠵⣤   ⠄   ⢄ ⡀   ⡀    ● I switched from Vim to Helix in March
       ⢐⠈⡐   ⢑ ⠣  ⠁⢠ ⢠⠑⠄ ⡀⠃ ⠈  ⠴⠆⠸⠉ ⠑  ⠂   ⠈    ⠁           ● My thesis advisor prefers short weekly updates
         ⢀ ⠄⡄⠈⢪  ⠢  ⡄⢠⠠ ⡀⢅ ⣐ ⡪ ⠈ ⢠  ⠠    ⢀    ⡀  ⠁   ⢀⠈     ● Eigenvalues of symmetric matrices are real
       ⠈ ⢀ ⠂ ⠂ ⣀  ⠐⠔⢠⢠⢀⠈ ⠤⠁ ⠉    ⢈             ⠂ ⠉  ⡀
         ⣐⠁    ⠈⠢  ⠁⠐⣄⠁⠊⠐ ⠔⠁⠢⡀   ⡸    ⠐ ⠈  ⠄⡀  ⡀  ⠠         did it work?  /yes  ·  /no  ·  /fixed   (MAYANK learns fr
        ⠠  ⠄ ⢈  ⠠⡀ ⠁ ⠛ ⢀⡄     ⠁⡀ ⢠ ⠄     ⢀     ⡄⠂⠁
        ⠄⠈  ⠁    ⠁⠐    ⠈⠠ ⠁⠁⠐ ⠠⢈⠂⠌ ⠠ ⢀⠄ ⠅ ⠐⠡⠈
        ⠐  ⠈⡄   ⠠ ⠇ ⢀⠊ ⠈         ⠸⡢⡠⠠        ⡈         ⠈
         ⠁⡀  ⠂  ⠄  ⡆ ⠄      ⠈    ⣠   ⡀  ⠁ ⡄          ⢀
           ⠐ ⢀⠨ ⡀⠠⠊⠈⠠ ⡀  ⠠⠂  ⠉   ⠈  ⡠⠈⠂  ⠠
               ⢀⠴ ⠁⢁⠱   ⠈⡀    ⠁ ⢀ ⠇  ⠐⡀ ⠢⡀         ⠠
             ⢀    ⠠  ⢠ ⠁⠠   ⠠ ⡈   ⡔        ⢀    ⢀
            ⠿⠇      ⠠ ⠁           ⠁         ⠿⠇
                      ⢸⣶         ⢰⣷       ⢀  ⠈
                          ⠁  ⠐  ⡀  ⢀  ⠐




   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)  ·  esc home
```

**120x40 `/why` (receipt), clipped at the bottom**

```text
   M A Y A N K

                                                          R E C E I P T                                               │

                                                          what should I study next?
                       mock-agent⠐   ⠂  ⡀                     route: routed to mock:mock-agent
                        ⠠   ⢸⠃             ⠄                  answered by: mock:mock-agent
                      ⠂     ⢸                 ⠐               time: 0.01 s
                  ⡀ ⠁ ⠠⢀⡀⢀ ⠄⢸  ⣀⠂   ⡀            ⢀            cost: $0.0000
           ⢀  ⠐  ⠠⢁     ⡀   ⡸ ⡀     ⠄⡀                        records sent: 4
         ⠄      ⠂    ⠠      ⢸    ⠁      ⠐           ⠁         withheld by egress rules: 0
      ⠠     ⢀⠄⠄⠠   ⠈  ⢀   ⠐⡀⢸      ⠰   ⠠ ⠁⠐  ⠁        ⡀       id: int_3b61020c38d94c66b438
     ⠐       ⡀⠂             ⢸ ⠐             ⢀⠁  ⠄             records about it: 3
    ⠠      ⡀  ⠂  ⠨    ⢸⠃⠢  ⠂⢸   ⢀⣤⠈  ⠄⠠  ⠂⠕ ⠐ ⡂ ⠄⡀ ⠄
    ⠄    ⡐ ⠈      ⠠   ⢠⡀  ⠉ ⢼ ⢐⢠⠐⡆⢈            ⠐  ⠐  ⡀    C L A I M S
    ⠐     ⠠⠂   ⠄      ⡄ ⠈ ⠠ ⢸ ⢒ ⡀⡀⠈⠁⢀ ⠠⠠   ⠂  ⡁    ⢈        4 near your records
     ⠂   ⠄⠠⠈  ⡀      ⠈⡤ ⠈   ⢹⡠⠁ ⢈⠃⠢  ⠁⡀          ⠆  ⠄ ⠂
      ⠄⢐   ⢠⡄⠠⢄⠠⠄⢀⡁⣤⡀⢥⡄⢠⡄⢐⡀⢀⣸⢁⡀  ⠆  ⠉⠐⢌ ⡀ ⠂   ⠁    ⠠   ⠠  H O W   T H E   M O D E L   W A S   C H O S E N
       ⠂ ⡀⠈⡈ ⢠   ⠠ ⠠⡑ ⡆  ⠈⢁⠈⢹⠘⠁⠈⠁⠉⢃⠘⣂⠐⠦⠐⠳⠆  ⠂   ⢠ ⢄    ⠄  the request needed a standard model; each model was kept or
        ⠐⠂⠠ ⠈⠆⢀⢄⠁ ⠐ ⡄ ⡔⢄ ⢀⠈⠄⠈  ⠠⠶⠱⠉⠂    ⠁   ⠈   ⢀      ⡀  ruled out by your grants, its size and availability, then
       ⠈  ⢁ ⣐⡀⡄⠈ ⢄  ⢠ ⡄⠄⡀⢁⠄⢀⡀⢐⠅ ⠁⢠   ⠄    ⠠   ⠠  ⣀    ⠄   ranked by your routing preference
       ⠁  ⡀ ⠂ ⠃    ⢄⠂⣤ ⡀⠁⠠⠕  ⠃   ⠈⢀    ⢀      ⠊     ⢀       · claude-cli:opus not authorized: no grant from you for
         ⡂⠈⠂   ⠱⠁⠪   ⢤⡈⠊ ⠐⠔⠁⠐⢄ ⢀ ⠸     ⠈   ⡀⠄  ⢀   ⠂            anthropic (or this project does not allow it)
         ⡀⠁⢀  ⠐ ⢠   ⠁⠈⠣ ⣠     ⠈⢀ ⢠  ⠄   ⡀      ⠔⠈⠈          · claude-cli:sonnet not authorized: no grant from you for
        ⠠⠈  ⠐⠁   ⠁ ⠐   ⠌   ⠉ ⠠  ⢕⠈⠄ ⢠  ⠄ ⠅⠈⠐⠄⠈                  anthropic (or this project does not allow it)
         ⠂  ⡌    ⠌⠆  ⠜  ⠐       ⢀⠸⠰⢄ ⠂       ⡀⠁        ⠈    · claude-cli:haiku not authorized: no grant from you for
         ⢁    ⠄ ⠠ ⠂⡄  ⠄      ⠈   ⢠   ⢀  ⠈ ⢄           ⠄         anthropic (or this project does not allow it)
           ⠂ ⡀⠁⢠ ⡀⠊⠈ ⡄  ⠠ ⠐ ⠁    ⠈   ⠄⠑   ⠄                 · anthropic:claude-opus-5-5 unavailable:
               ⢀⠔⢀⠁⢀⠱   ⠁⢀    ⠈  ⠈⠆⠈ ⢀⠄ ⠐⢄         ⠠            ANTHROPIC_API_KEY is not set
             ⢀     ⠄ ⢠ ⠈⠠   ⠠ ⡁ ⠈ ⡔        ⢀                · anthropic:claude-sonnet-5-5 unavailable:
            ⠿⠇       ⠠⠁           ⠁         ⠿⠇   ⠁              ANTHROPIC_API_KEY is not set
                      ⢸⣶⠂        ⢰⣷       ⢀  ⠐              · anthropic:claude-haiku-5-5 unavailable:
                          ⠐   ⠄ ⢀  ⢀   ⠄                        ANTHROPIC_API_KEY is not set
                                                            · openai (no model set) unavailable: OPENAI_API_KEY is
                                                                not set
                                                            · google (no model set) unavailable: GEMINI_API_KEY is

   › ask anything  ·  /m searches your records  ·  ? keys
     esc back
```

### 80x24

**80x24 idle (home), 2 s after launch**

```text
   M A Y A N K

                                      ⢀⢰⣦⠄
                                      ⢠⣾⣿⡭
                                     ⢀⣿⣿⣿⣿⣆
                                     ⡀⣿⣿⣿⣿⣇
                                      ⠨⣿⢿⡏⡈
                                     ⠐⠐⣿⢿⡟
                                      ⠐⡿⢻⡅

   N E W   T H I S   W E E K                                                  │
     memory · Eigenvalues of symmetric matrices are real · 3m ago
     memory · I switched from Vim to Helix in March · 3m ago
     memory · My thesis advisor prefers short weekly updates · 3m ago
     memory · I study linear algebra on Tuesday mornings · 3m ago

   Y O U   C O U L D   A L S O
     Teach it what helps you: 6 of your answers carried records MAYANK could
     learn about, and none has a verdict.
     /discover shows how

   › ask anything  ·  /m searches your records  ·  ? keys
```

**80x24 a question typed, not sent**

```text
   M A Y A N K

                                      ⢀⢠⣄⡀
                                      ⢠⣼⣿⣇
                                     ⢀⣽⣿⣿⢿⡄
                                     ⢀⣿⣿⣿⣿⡇
                                      ⠨⣿⢿⡏⡈
                                      ⠒⣿⢿⡟
                                      ⠐⡿⢻⡆

   N E W   T H I S   W E E K                                                  │
     memory · Eigenvalues of symmetric matrices are real · 3m ago
     memory · I switched from Vim to Helix in March · 3m ago
     memory · My thesis advisor prefers short weekly updates · 3m ago
     memory · I study linear algebra on Tuesday mornings · 3m ago

   Y O U   C O U L D   A L S O
     Teach it what helps you: 6 of your answers carried records MAYANK could
     learn about, and none has a verdict.
     /discover shows how

   › what should I study next
```

**80x24 local calculation: `what is 17 * 23`**

```text
   M A Y A N K

                                      ⡀⠐⠶⢀⠁ ⠄
                                  ⡀ ⣂⠂⢈⠃⠖⠟⠰ ⡀ ⠄
                                  ⠄⡐⠄⠠⢠⡥⡟⠘⠈⠄⠁⡫
                                  ⠐⢥⡀⠌⣼⠸⠗⢙⠃⢪⣤⡂⢈⠐
                                   ⢒⣂⠂⠈⣼⠲⠔⠢⡅⡁⠤
                                   ⠂⡂⣄⢁⠛⠜⢴⣌⢀⠈ ⠈
                                     ⠈⠠⢡⣦    ⠂

   › what is 17 * 23                                                          │

     none of your records is about this
     a calculation MAYANK's solvers recognise: computed here and checked a
     second way, no model
     answered by kernel, no model · in 0.0 s · 0 record(s) sent · verified
     ✓ independent recomputation: recomputed with exact fractions, and every
       number given is used

   391

   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)  ·  esc home
```

**80x24 `?` (help)**

```text
   M A Y A N K

                                      ⡀⠐⠶⢈  ⠄
                                  ⡀⠐⢀⠂⢉⠂⠖⠟⠢ ⡀ ⠄
                                  ⠄⡠⡁ ⢤⡮⣟⠐⠁⠅⠉⠥
                                  ⠐⢌⡀⠠⣽⠱⠇⢛⠛⣢⣵⡀⢈⠁
                                   ⢄⢒⠐⠉⣜⠶⡔⠲⡀⢁⠂⠄
                                   ⠐⡂⢠⢁⠛⠆⢴⣌⢀⠈ ⠈
                                     ⠈⠠⢡⣦  ⡀ ⠂

   K E Y S                                                                    │

   enter          ask (or run a /command)            tab        move between
   ↑ ↓            history in the composer; selection in a list           ente
   esc            back                                pgup pgdn  scroll
   ctrl-c         stop a running calculation; quit when idle (twice while a q


   C O M M A N D S


   › ask anything  ·  /m searches your records  ·  ? keys
     esc back
```

**80x24 error as a toast: `/frobnicate x`**

```text
   M A Y A N K

                                       ⠐⠶⠈ ⠐
                                   ⠠⢠⡈⠁⡒⠶⠛⠠ ⣀⠐
                                  ⡁⠈⢄ ⠄⣮⣟⡐⠁⠅⠨⠅
                                   ⣓⢀⢀⣮⠱⠇⢚⠛⢢⣵⡀⢉
                                   ⠄⣒⡈⠂⣺⠺⡒⢒⡌⢀⠂⢄
                                   ⠐⡂⣨⢀⠛⠡⣴⡤⡁⠈
                                      ⠁⢣⣦  ⡀ ⠂

   › what is 17 * 23                                                          │

     none of your records is about this
     a calculation MAYANK's solvers recognise: computed here and checked a
     second way, no model
     answered by kernel, no model · in 0.0 s · 0 record(s) sent · verified
     ✓ independent recomputation: recomputed with exact fractions, and every
       number given is used

   391

   › ask anything  ·  /m searches your records  ·  ? keys
     no command /frobnicate; ? lists them
```

**80x24 error as a state: no identity in PCIM_HOME (boot error)**

```text
   M A Y A N K

                                      ⢀⢰⣦⠄
                                      ⢠⣾⣿⡭
                                     ⢀⣿⣿⣿⣿⣆
                                     ⡀⣿⣿⣿⣿⣇
                                      ⠨⣿⢿⡏⡈
                                     ⠐⠐⣿⢾⡟
                                      ⠐⡏⢫⠅

   No CI identity in /private/tmp/claude-501/omega/a19/h_none. Create one
   first: alter setup (or: pcim init --user <id> --providers claude-cli)









   › ask anything  ·  /m searches your records  ·  ? keys
```

**80x24 a model-routed question (offline mock provider): the answer is clipped to three lines, the claims are off screen**

```text
   M A Y A N K

                                      ⡀⡀⡶ ⠁  ⡀
                                  ⠠ ⢠⠁⠡⠂⣇ ⢕⠐  ⢀
                                  ⠂⡨⢀⡔ ⣩⡏⡚⢐ ⠁⡂⡂
                                  ⠁⡄⠨⠱⢱⢇⢏⠜⠃⠈⠄⠤ ⠒
                                   ⣊⡐⢸⠅⢠⡦⣻⠷⢀⠬⠅⠈
                                   ⠂⣂⣵⢀⣡⡅⠐⡁⣀⠈  ⠁
                                   ⠸⠿⠈⣬⡎⠓⣤⡄⠸⠿⠂

   › what should I study next?                                                │

     for you: execute mode · balanced routing
     3 of your records are about this
     answered by mock:mock-agent · in 0.0 s · 4 record(s) sent · a test
     double, not a model

   [mock model] Request: what should I study next? I was given 4 note(s)
   about you: [1] I study linear algebra on Tuesday mornings [2] I switched
   from Vim to Helix in March [3] My thesis advisor prefers short weekly

   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)  ·  esc home
```

### 60x20

**60x20 idle (home), 2 s after launch**

```text
   M A Y A N K

                            ⢀⢰⣦⠄
                            ⢠⣾⣿⡭
                            ⣿⣿⣿⣿⡄
                           ⡀⣿⣿⣿⣿⣇
                            ⠨⣿⢽⡇⡀
                           ⠐⠐⣿⢿⡟
                            ⠐⡷⢻⡄

   N E W   T H I S   W E E K                              │
     memory · Eigenvalues of symmetric matrices are real
     · 3m ago
     memory · I switched from Vim to Helix in March · 3m
     ago
     memory · My thesis advisor prefers short weekly

   › ask anything  ·  /m searches your records  ·  ? keys
```

**60x20 a question typed, not sent**

```text
   M A Y A N K

                            ⢀⢠⣄⡀
                            ⢠⣼⣿⡆
                            ⣽⣿⣿⢿⡄
                           ⢀⣿⣿⣿⣿⡇
                            ⠨⣿⢿⡇⡀
                            ⠒⣿⢿⡟
                            ⠐⡷⢻⡆

   N E W   T H I S   W E E K                              │
     memory · Eigenvalues of symmetric matrices are real
     · 3m ago
     memory · I switched from Vim to Helix in March · 3m
     ago
     memory · My thesis advisor prefers short weekly

   › what should I study next
```

**60x20 local calculation: `what is 17 * 23`**

```text
   M A Y A N K

                            ⡀⠐⠶⢀⠁ ⠄
                        ⡀ ⢂⠂⢈⠃⠖⠟⠰ ⡀ ⠄
                        ⠄⡐⠅⠠⢠⡥⡟⠘⠈⠄⠁⡫
                        ⠐⢥⡀⠌⣼⠸⠗⢙⠃⢪⣤⡂⢈⠐
                         ⢒⣂⠂⠈⣼⠲⠔⠢⡅⡁⠤
                         ⠂⡂⣄⢁⠛⠜⢴⣌⢀⠈ ⠈
                           ⠈⠠⢡⣦    ⠂

   › what is 17 * 23                                      │

     none of your records is about this
     a calculation MAYANK's solvers recognise: computed
     here and checked a second way, no model
     answered by kernel, no model · in 0.0 s · 0

   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)
```

**60x20 `?` (help)**

```text
   M A Y A N K

                            ⡀⠐⠶⢈  ⠄
                        ⡀⠐⢀⠂⢉⠂⠖⠟⠢ ⡀ ⠄
                        ⠄⡐⡁ ⢤⡮⣟⠐⠁⠅⠉⠥
                        ⠐⢌⡀⠨⣼⠱⠇⢛⠛⣢⣵⡂⢈⠁
                         ⢄⢒⠐⠈⣜⠶⡔⠲⡀⢁⠤
                         ⠐⡂⢠⢁⠛⠆⢴⣌⢀⠈ ⠈
                           ⠈⠠⢡⣦  ⡀ ⠂

   K E Y S                                                │

   enter          ask (or run a /command)            tab
   ↑ ↓            history in the composer; selection in a
   esc            back                                pgu
   ctrl-c         stop a running calculation; quit when i

   › ask anything  ·  /m searches your records  ·  ? keys
     esc back
```

**60x20 error as a toast: `/frobnicate x`**

```text
   M A Y A N K

                             ⠐⠶⠈ ⠐
                         ⠐⢠⡈⠁⡒⠶⠛⠠ ⣀⠐
                        ⡁⠈⢄ ⠄⣮⣟⡐⠁⠅⠨⠅
                         ⣓⢀⢀⣮⠱⠇⢚⠛⢢⣵⡀⢉
                         ⠄⣒⡀⠃⣺⠺⡒⢒⡌⢀⠂⢄
                         ⠐⡂⢨⢀⠛⠡⣴⡤⡁⠈
                            ⠁⢣⣦  ⡀ ⠂

   › what is 17 * 23                                      │

     none of your records is about this
     a calculation MAYANK's solvers recognise: computed
     here and checked a second way, no model
     answered by kernel, no model · in 0.0 s · 0

   › ask anything  ·  /m searches your records  ·  ? keys
     no command /frobnicate; ? lists them
```

**60x20 error as a state: no identity in PCIM_HOME (boot error)**

```text
   M A Y A N K

                            ⢀⢰⣦⠄
                            ⢠⣾⣻⡭
                            ⡿⣿⣿⣿⡄
                           ⡀⣿⣿⣿⣿⣇
                            ⠨⣿⢽⡇⡀
                           ⠐⠐⣿⢺⡟
                            ⠐⡇⠫⠄

   No CI identity in
   /private/tmp/claude-501/omega/a19/h_none. Create one
   first: alter setup (or: pcim init --user <id>
   --providers claude-cli)



   › ask anything  ·  /m searches your records  ·  ? keys
```

## 3. Measurements

### 3.1 Latency to first usable frame (pty, wall clock from fork, 3 runs per size)

| milestone | 120x40 | 80x24 | 60x20 |
|---|---|---|---|
| first byte written (alternate screen entered) | 65-67 ms | 66-72 ms | 63-72 ms |
| wordmark, nucleus and composer all on screen | 125-130 ms | 120-123 ms | 114-122 ms |
| home list ("new this week") on screen | 178-186 ms | 172-188 ms | 165-179 ms |
| `what is 17 * 23` -> `391` visible (Enter to glyph) | 58-66 ms | 52-61 ms | never visible (see D1) |
| a model-routed question -> mock answer text visible | 54-62 ms | 54-62 ms | never visible (see D1) |

The target in the doc (composer usable by about 0.2 s) holds. This is with the hashing embedder and the mock provider; the first question of a sitting still waits for the real embedder to load (`docs/MAYANK_TERMINAL.md`, "Measured"). Keystrokes sent before about 65 ms are lost (see D12).

`scripts/bench_horizon.py` (draw plus diff only): p50 0.3-5.3 ms, p95 0.5-6.7 ms from 80x24 to 320x90, 0.4-18 KB per frame. Drawing is not the bottleneck; bytes are (next table).

### 3.2 Bytes written while nothing is happening (120x40, 56 s idle, four sessions running at once)

| mode | KB/s in each 10 s window | total after 56 s |
|---|---|---|
| default | 57, 34, 58, 49, 26, 26 | 2.5 MB |
| `NO_COLOR=1` | 18, 11, 17, 15, 8, 7 | 0.77 MB |
| `MAYANK_REDUCED_MOTION=1` | 0, 0, 0, 0, 0, 0 | 18 KB (first paint only) |
| `MAYANK_LITE=1` | 0, 0, 0, 0, 0, 0 | 18 KB |

So a stationary screen in default mode streams roughly 25-60 KB/s, about 100-200 MB an hour, for as long as the window stays open (over ssh or tmux this is real traffic and real CPU). The reduced mode proves a still idle is already implemented and costs nothing. In default mode the screen keeps changing with no event: idle spin, sway, breathing and wobble (`nucleus.py:314-316`, `nucleus.py:505-514`) are only switched off by `reduced`. See D6.

### 3.3 Colour

`NO_COLOR=1`: 0 of 66,460 SGR sequences carry a colour (`color_depth`, `screen.py:17-27`), only bold, underline and reset. All claim states carry a glyph and words (`GLYPH`, `WORD`, `tui.py:57-60`), so the text channel survives. What does not survive is the nucleus: brightness is its only encoding of relevance and weight (`nucleus.py` header), and at depth 0 every lit point is one tone, so the picture reduces to density (not visually verified beyond the SGR count).

## 4. Scorecard against the criteria

| criterion | verdict | evidence |
|---|---|---|
| Every visible element is a real capability | Mostly. Text yes; nucleus partly decorative | The nucleus legend is honest (`nucleus.py` header, help "what you see"). But in the field form the violet shells are explicitly "structure only" and dominate the frame (calc frames at 120x40: a scatter of dim dots with no record in it). The label `E X E C U T I N G` appears for plain asks (D4). The placeholder invites a question when no store exists (D3). |
| Animation only on real state | Fails in default mode | D6: 25-60 KB/s when idle; reduced mode is silent. Real-state animation is good: nothing in the idle frame differs from an event except the ambient motion. |
| Keyboard-first | Good base, gaps in scroll and focus | No mouse needed anywhere. But pgup/pgdn are never hinted (`hint()`, `tui.py:567-584`), the scroll does not follow list selection (D7), evidence cannot be opened from the claim view (D8), `ctrl-z` is swallowed (raw mode, `_CTRL` has no entry), a typo'd command becomes a search (D5). |
| Interruption and recovery | Weak | D2 (no cancel for a model question, queue invisible), D9 (SIGTERM/SIGHUP leave the terminal raw), D3 (dead worker). Resize recovers well (60x20 -> 120x40 -> 40x12 -> 80x24 repainted correctly each time). Quit restores the screen (exit 0, alternate screen left). |
| Evidence inspection | Best part | `enter` on a claim shows state, method, evidence with similarity and shared words, history, receipt (`view_claim`, `tui.py:938-982`). Gaps: D7, D8, and the exchange record of the same turn is listed as evidence (see D11). |
| Model allocation visibility | Present but buried | Shown once as a text line in the answer (`routed to`, `answered by`), and in `/why` (route, every model considered and why ruled out, correct and informative). Not persistent: the pinned model shows in the top-right only when no state label is active (`tui.py:490-495`), the `/model` listing is a six-second toast cut to `W-8` characters (`tui.py:556-558`), and nothing on the home screen says which model is pinned or what routing would pick. |
| Memory controls | Read-only | Search (`/m`) and an entity view with relations. No add, forget, correct or supersede from the view, although `alter memory remember|forget` exist (`alter.py:885-897`). `/forget` deletes the session log, not memory, which a reader will not expect (D10). |
| Cost visibility | Per answer only | `$` on the answer line only when nonzero (`tui.py:700`), `cost: $0.0000` in `/why`. No session total, no budget, no warning before a paid call, and no cost for `/check` (the toast says "one model call" but not which model or how much). |
| Accessibility | Partial | `NO_COLOR`, `TERM=dumb`, `MAYANK_COLOR`, reduced motion (`MAYANK_REDUCED_MOTION`, `REDUCE_MOTION`, `MAYANK_LITE`, `/lite`) all work. Text is clipped, not reflowed, on narrow terminals (D1, D13). The cursor is hidden and simulated with an underlined cell (`tui.py:555`, `?25l` at `tui.py:1619`), so IMEs and screen magnifiers get no cursor position. `MAYANK_UI=plain` / `--plain` exists (`front.py:1009`) but nothing in the view tells a screen-reader user about it. |
| Latency | Excellent | 0.12 s to a usable composer, 0.18 s to the home list. |
| Clarity of execution states | Mixed | Good: `waiting for opus · 4 s`, `X is writing`, objective step states, the `/allow` hint. Bad: `E X E C U T I N G` for model calls, `H A L T E D` over an answered question, a state label that outlives its cause by seconds, and no distinction between "working" for a question and for a run (D4, D14). |

## 5. Defects (reproduce with the harness or by hand)

Severity: H = loses the user's answer or leaves the terminal broken; M = wrong or misleading; L = polish. "By code" means read, not observed, because it needs a slow model.

**D1 (H). At small sizes the result of a request is below the fold.**
Repro: resize to 60x20 (or 40x12), type `what is 17 * 23`, Enter. Frame shows the question, "a calculation MAYANK's solvers recognise…", "answered by kernel, no model · in 0.0 s · 0" and then the composer. `391` was never on screen in three runs (marks never fired). At 80x24 a routed answer is clipped to three lines and the claims list is entirely off screen. Cause: `view_answer` (`tui.py:666-775`) puts the process lines first and the answer after them; `layout` (`tui.py:472-481`) gives the nucleus 7 or more rows regardless of how few remain for the text; the only hint that more exists is a one-cell scrollbar thumb, and pgdn is not hinted. `tests/test_horizon.py:389` checks only that the grid is the right shape.

**D2 (H, by code). A running model question cannot be cancelled, and queued questions are invisible.**
`key()` (`tui.py:195-215`): `ctrl-c` sets `stop_event` only when one exists, and it exists only for kernel runs (`tui.py:1202`). For a model call the first `ctrl-c` shows a toast, the second within 2 s quits and abandons the call (the daemon worker is killed at exit, the provider may still bill). `esc` does nothing while busy. A second question typed while busy goes to `self.pending` (`tui.py:432-435`) with a 4 s toast; there is no queue indicator, no way to see it or drop it, and it is sent on its own the moment the first finishes (`tui.py:1678-1679`).

**D3 (H). With no identity (or a store that fails to open) the composer looks live and every job is silently dropped.**
Repro: `PCIM_HOME=<empty dir> mayank`, then `/m foo`, `/plan start a bakery`, `/halt`. Captured at 80x24: the toast says "searching your records for “foo”" and nothing ever follows; `/plan` sets `busy` and never clears it. Cause: on `boot_error` the worker thread returns (`tui.py:1144-1156`), so `app.jobs` is never read again, while `submit` still queues (`tui.py:386-417`). Only plain questions are guarded (`tui.py:429-431`). Also the placeholder still says "ask anything" and the 120-char error is clipped to `W-8` characters in the toast row (frames above), losing the instruction half of the message (`tui.py:556-558`).

**D4 (M). `E X E C U T I N G` is shown for things that are not execution.**
Repro: ask any question (or `/resume`, or `/forget`). The top-right label becomes `E X E C U T I N G` for about 2.5 s after the answer. Cause: `poller` (`tui.py:1475-1478`) turns every audit-chain entry (`route.plan`, `model.call`, `egress`, `mayank.session.forget`) into an `execute` event, and `Nucleus.apply` sets state `execute` for all of them (`nucleus.py:287-298`, label at `nucleus.py:46`). The doc says an "execute" is "an action ALTER took". A plain ask took none. The label then lingers (`nucleus.py:345`, 2.5 s) after `complete`.

**D5 (M). A mistyped command silently becomes a memory search.**
Repro: type `/hault` Enter (meant `/halt`). Frame: `R E T R I E V I N G`, "“hault” · 0 about it", six unrelated records, toast "searching your records for “hault”". Cause: `tui.py:388`, any unknown one-word slash command not in `COMMANDS` (`tui.py:1138`) is treated as a search. A typo of `/halt`, `/stop`, `/deny` or `/undo` therefore does the opposite of what was meant without saying so. (`/frobnicate x`, with an argument, correctly says "no command".)

**D6 (M). Idle animation is not tied to state.**
Measured in 3.2: 25-60 KB/s with nothing happening; two frames 3 s apart at idle differ (spin, sway, breathing, shell wobble). The doc promises "when no event arrives, nothing changes state"; true for state, not for pixels. The reduced path is already silent (0 bytes in 56 s). Cause: `reduced` is the only switch (`nucleus.py:314-316`, `505-514`), and the frame loop never sleeps longer than 0.25 s (`tui.py:1629-1633`, 4 fps floor).

**D7 (M). Selection can be off screen, and scroll does not follow it.**
Repro at 80x24: ask a question that yields claims, `tab`, `down down`. The composer line shows only "↑↓ select · enter open · esc back"; the highlighted claim is below the fold, so the user selects blind. Cause: `_select` (`tui.py:292-297`) sets `nucleus.selected_claim` but never touches `self.scroll`; the draw clamps scroll but never reveals the selection. Same in `view_memory` (`tui.py:1032-1050`) for search results.

**D8 (M). Evidence cannot be opened from the claim view.**
The claim view tells the user "Close is not the same as saying it: open a record to read what it says" (`verify.uncertainty`, `verify.py:159`), but in mode `claim` `enter` does `_go("claim")` again (`_open_selected`, `tui.py:298-317`). The only route to a record's text is a separate `/m` search. The evidence rows (`tui.py:960-969`) are not selectable.

**D9 (M). Fatal signals leave the terminal broken.**
Repro: start `mayank` in a pty, `kill -TERM` (or `-HUP`) it. Observed: exit 15 / 1, output contains neither `\x1b[?1049l` nor `\x1b[?25h`: the user is left in the alternate screen with raw mode and a hidden cursor. Cause: only SIGWINCH is handled (`tui.py:1616`); restoration is in a `finally` (`tui.py:1693-1704`) that signals do not run. Closing an ssh session or `tmux kill-pane` hits SIGHUP.

**D10 (M). `/forget` and help wording invite the wrong deletion.**
`/forget` deletes the shared session log (`tui.py:418`, `1318`) and nothing else, while the screen keeps showing the turn it just deleted (observed: after `/forget` the answer and claims stay on screen). The help line says "delete this session's log", but `forget` next to `/m` (memory) reads as "forget a memory", and no command in the view can do that.

**D11 (L, to verify). The exchange record of the same turn counts as evidence.**
In the claim view for "I study linear algebra on Tuesday mornings" the second evidence row is `request · what should I study next?` (similarity 0.48, shares five words). That record is the request that carried the notes to the model, so a claim echoing the notes is "near" the request that contained them. With the mock echoing its input this is unavoidable to observe; with a real model it would still be circular support. `verify.py:92-110` does not exclude the turn's own interaction. I did not trace the id filtering.

**D12 (L). Keys typed in the first ~65 ms are discarded.**
`tty.setraw(fd)` (`tui.py:1618`) uses the default `TCSAFLUSH`, which drops input queued in cooked mode. Repro: write `abc` to the pty immediately after the fork; the composer is empty at 1 s. Real typists are slower than that, but pasted input piped in at launch is not.

**D13 (L). Text is clipped, not reflowed, in help and lists.**
Help is the module docstring cut at the pane width (`tui.py:595-600`): at 120x40 the pane is 59 wide, so "tab", "pgup pgdn", "(twice while a question runs)" are cut mid-word; at 80x24 only the first four lines of keys are visible and the commands section is empty (frames above). Search rows are cut to `w - 20` with no ellipsis (`tui.py:1048`: "Eigenvalues of symmetric matrices are r").

**D14 (L). `H A L T E D` does not mean what it says.**
Repro: `/halt`, then ask a question. The label stays `H A L T E D` while the question is routed, sent to the provider and answered (home afterwards: `2 model.call, 2 egress` for two asks, one made while halted). Halt is the actions switch (`runtime.py:549-557`), not a stop for questions. The word "halted" together with the doc's "stop-all switch" implies otherwise. Either the label should say `actions halted` or asks should respect it; that is a product decision for the coordinator.

**D15 (L). Search results list records that are not memories without saying how near.**
`/m eigenvalues` lists a `request` and a `model` entity above two memories; the list shows no score (only the entity view does), and "2 about it" does not mark which two. Colour (ink vs ink3) is the only signal and it vanishes under `NO_COLOR`.

## 6. Design

Principle: the screen shows what is true and what the person can do about it, and is still when nothing is happening. Everything below keeps the website palette and the existing meanings (`design.py`).

### 6.1 Layout that protects the answer (fixes D1, D7, D13)

- `App.layout` (`tui.py:472`): choose the nucleus height from what the text needs. Rule: the nucleus gets rows only when `H >= 30` (stacked) or `W >= 104` (side by side); below that it collapses to a one-row strip in the title row (state label plus a 12-cell spark of the same events). The 60x20 and 80x24 text pane then has 15-19 rows instead of 4-8.
- `App.view_answer` (`tui.py:666`): answer first. Order: question (one line, ellipsised), answer or result, then a single status line (`routed to … · $0.0123 · 4 records sent`), then claims, with the process lines (for-you, records-about, check marks) moved behind `/why`. A calculation's value is also written into the question line at any height (`› what is 17 * 23  = 391`).
- `App.draw` (`tui.py:483-531`): a "more" marker at the bottom row of the pane (`▼ 14 more · pgdn`) and `▲` at the top, replacing the one-cell scrollbar. `App.hint` (`tui.py:567`) adds `pgdn more` whenever `len(lines) > content_h`.
- `App._select` (`tui.py:292`): after setting the selection, compute the selected line index and set `self.scroll` so it is in view. This needs the claim/row line offsets from the views: have `view_answer` and `view_memory` record `self._sel_line` while building.
- `App.view_help` (`tui.py:593`): wrap with `blocks.wrap` instead of `[: w]`; split into "keys", "commands you use daily" (the first ten) and "all commands", and make the first screen at 80x24 fit.

### 6.2 State labels that mean something (fixes D4, D14, clarity)

- `poller` (`tui.py:1475`): keep every audit entry in the activity ring but only emit a nucleus `execute` for tool and plan events (`task.*`, `plan.*`, `code.run`, `part.done`), and tag model and egress entries as `model` events. `App.on_event` (`tui.py:127`) routes `model` events to the activity list only.
- `nucleus.STATE_LABEL` (`nucleus.py:43`): the one title-row label becomes a compound `state · detail` built by a new pure function, for example `ANSWERING · haiku · 4 s`, `ACTIONS HALTED`, `WAITING FOR YOU · 2`. Time is from this window's own clock, as the doc already requires.
- A visible difference between "your question is running" and "a run of an objective is running" (`App.busy` is one flag for both today).

### 6.3 One persistent status strip (model allocation, cost, memory, motion; fixes the visibility criteria)

New file `horizon/status.py` (pure, no I/O): `status_spans(app) -> list[span]`, drawn by `App.draw` on row 2 (currently empty), width-aware, dropping right-most items first:

`model: auto (next: haiku)` or `model: haiku (pinned)` · `session $0.047` · `records 17` · `halted` only when true · `motion off` only when true.

- Pinned/auto comes from `app.pinned` (`tui.py:111`); "next" from the last `orchestrate` plan in the session (already in `session.turn["plan"]`).
- Session cost: `App.on_event` adds `ev["cost_usd"]` of each `answer` event to a new `App.spent` (the `answer` event already carries it, `runtime.py:165`). No change to `session.py`.
- Before a call that can cost money: the existing "waiting for opus" line gains the price tier that routing already computed (`plan.space.considered`), and `/check` says which second model it will use and why before sending (the toast at `tui.py:407-409` is the place).

### 6.4 Interruption and recovery (fixes D2, D3, D9, D12)

- `App.key` (`tui.py:195`): `esc` while busy cancels the queued questions first (`self.pending`), then offers "stop waiting" for the in-flight call. For provider calls that cannot be interrupted, say so honestly: `esc` marks the turn "abandoned" (the Turn is kept, the late answer is shown as late, never silently replaced), and the status strip shows the call still running. Show the queue: `1 more waiting · esc drops it` in the hint row.
- `worker` (`tui.py:1144-1156`): on boot failure do not return; loop on `app.jobs` and answer every job with a toast of the boot error plus `("idle", None)`. That removes D3 without touching `App.submit`.
- Boot-error screen: replace the composer placeholder by the first line of the error and the fix, wrapped in the content pane (not truncated to one toast row).
- `run` (`tui.py:1588`): install handlers for SIGTERM and SIGHUP (set a flag the loop honours, so the existing `finally` runs), `atexit` for the restore sequence, and `tty.setraw(fd, when=termios.TCSANOW)` so type-ahead is kept.
- `ctrl-z`: handle `\x1a` by restoring the terminal, sending SIGTSTP to self, and repainting on SIGCONT.

### 6.5 Stillness (fixes D6)

- `Nucleus.ambient` (new attribute, `nucleus.py`), default False. `step` and `draw` use it where they use `reduced` for sway, spin, breathing and wobble, except while `state != "idle"` or `arrive < 1`. At idle the loop then has nothing to draw.
- `tui.run` (`tui.py:1623-1636`): when idle, not arriving and no toast pending, block in `select` for up to 1 s (to age relative times and expire toasts) and skip `draw()` if `App.dirty` is false. The existing 45 s / 4 fps floor goes away; reduced mode already behaves this way.
- Opt in to the old ambient look with `MAYANK_AMBIENT=1`; keep `--lite` and the reduced variables as they are. Update `docs/MAYANK_TERMINAL.md` ("Frame rate").
- Target: 0 bytes per second at rest (measured today in reduced mode), unchanged 24 fps during a question.

### 6.6 Memory controls inside the view (fixes the criterion; touches D10)

Using what the CLI already uses (`ci.memory.delete`, `ci.remember`, `alter.py:885-897`), called from the worker through `rt.ci` and `rt.uid`, so `runtime.py` is untouched:

- `/remember TEXT` -> `ci.remember(uid, TEXT, "fact")`, toast `remembered mem_…`.
- In the entity view (`view_entity`, `tui.py:1052`), `d` then `y` deletes the record, using `ci.memory.delete`, which already deletes what was derived from it; the confirmation says how many records go with it, and that it cannot be undone.
- `/forget` is renamed `/forget session` (bare `/forget` explains both), and the screen clears the displayed turn when the log is deleted.
- Unknown one-word slash commands never search (D5): `/m` or a plain sentence searches; anything else says `no command /hault; did you mean /halt?` (nearest by edit distance among `COMMANDS`).

### 6.7 Evidence you can walk (fixes D8, D15, D11)

- `App._open_selected` (`tui.py:298`): in mode `claim`, `enter` on an evidence row opens the entity view for that record; `esc` returns to the claim. Evidence rows become a selectable list (`list_len`, `tui.py:186`).
- `view_memory`: show the score as a number and mark "about it" with a glyph (`●` about, `·` not), so it survives `NO_COLOR`.
- Exclude the current turn's own exchange record from evidence, or label it "this question's own request" (decision in `verify.py`, which is a coordinator question: it is outside `tui.py`).

### 6.8 Accessibility (fixes the gaps in section 4)

- Put the real terminal cursor at the composer position and show it (`?25h` plus CUP after each frame) instead of the drawn underline; keep the hidden-cursor path under `MAYANK_FAKE_CURSOR=1`.
- Under `NO_COLOR` (depth 0), hide the nucleus unless `MAYANK_NUCLEUS=1` (it carries no meaning without brightness), and use the rows for text.
- `?` view and start-up hint mention `mayank --plain` and `MAYANK_REDUCED_MOTION`.
- Honour the `TERM=linux` console (no braille): fall back to the text strip of 6.2.
- `prefers-reduced-motion` has no terminal equivalent; `REDUCE_MOTION` is already read, keep it.

## 7. File ownership

Constraint from the coordinator: `horizon/runtime.py` and `horizon/session.py` are theirs, plus possibly a small part of `App.submit`. Nothing below edits either file.

| file | owner (phase 2) | what changes |
|---|---|---|
| `src/pcim/horizon/tui.py` | Agent 19, **excluding `App.submit` (`tui.py:317-437`)** and `App._run_command` | `App.layout`, `App.draw`, `App.draw_composer`, `App.hint`, `App.key`, `App._select`, `App._open_selected`, `App.on_event` (cost total, event routing), `App.view_answer`, `view_claim`, `view_help`, `view_memory`, `view_entity`, `poller`, `worker` (boot-failure branch and two new job kinds `remember`, `forget_memory`), `run` (signals, setraw flag, idle loop), `parse_keys`/`_CTRL` (ctrl-z) |
| `src/pcim/horizon/nucleus.py` | Agent 19 | `ambient` attribute and its use in `step`/`draw`; `STATE_LABEL` and compound label helper |
| `src/pcim/horizon/status.py` | Agent 19 (new) | `status_spans(app)`, pure |
| `src/pcim/horizon/commands.py` | Agent 19 (new) | `handle(app, cmd, arg) -> bool` for `/remember`, `/forget session|ID`, `/hault` did-you-mean; replaces the fall-through at `tui.py:388` |
| `src/pcim/horizon/screen.py` | Agent 19 | real-cursor option in `Screen.frame`; `color_depth` unchanged |
| `docs/MAYANK_TERMINAL.md`, `tests/test_horizon.py` | Agent 19 | new frame-rate text; tests listed in 8 |
| `src/pcim/horizon/runtime.py`, `session.py` | coordinator | untouched by me |
| `src/pcim/horizon/verify.py` | coordinator decision | D11 (exclude own exchange from evidence) |

**What I need from `tui.py` in the submit path, named exactly so we can coordinate.** I would add two lines inside `App.submit` and nothing else:
1. at the top of the slash branch (after `cmd, arg = ...`, `tui.py:~322`): `if commands.handle(self, cmd, arg): return`;
2. replace the fall-through predicate at `tui.py:388` (`(cmd and not arg and cmd not in COMMANDS)`) by `False`, so unknown commands reach the existing "no command" toast.

The follow-up-memory work lives in `App.submit`'s tail (`tui.py:429-437`: the `runtime is None`, `busy`/`pending`, `jobs.put(("ask", text))` section) and in `worker`'s `ask` branch (`tui.py:1182-1215`). I will not edit those; if the coordinator needs `worker` changed there, please keep the boot-failure change at `tui.py:1144-1156` and the `ask` branch as separate hunks so the merges do not touch. If `submit` is restructured, `commands.handle` only needs `app.toast`, `app.jobs.put` and `app.session.turn`.

## 8. Tests to add (phase 2)

- Visible-result test at 60x20, 80x24, 40x12: after a kernel answer the rendered text contains the value; after a routed answer the first answer line is visible without scrolling.
- A selection test: after `tab` and N `down`, the selected line is within `[scroll, scroll + content_h)`.
- Idle test through a real pty (as in this audit): zero bytes in 5 s with defaults.
- State label test: an audit `model.call` does not set state `execute`.
- Boot-error test: a queued `/m` yields a toast and clears `busy`.
- Signal test: SIGTERM and SIGHUP restore `?1049l` and `?25h`.
- Typo test: `/hault` does not search and names `/halt`.
- Layout test update: `tests/test_horizon.py:389` asserts shape only; add the visibility assertions above.

## 9. Order of work (phase 2, my share)

1. D3, D9, D12, D5 (small, safe, high value). 2. Layout and answer-first (D1, D7, D13). 3. State labels (D4, D14). 4. Stillness (D6). 5. Status strip and cost (6.3). 6. Memory controls and evidence walking (6.6, 6.7). 7. Accessibility (6.8).

Every phase keeps `docs/MAYANK_TERMINAL.md` true: its claim that "nothing changes state" at rest becomes true for pixels as well, and its frame-rate list is rewritten.
