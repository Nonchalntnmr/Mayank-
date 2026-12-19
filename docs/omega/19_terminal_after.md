# 19. Terminal: frames after the fixes (phase 2)

Captured with the same pty harness as `19_terminal.md`, from branch `omega/terminal` (the fixes on top of the follow-up memory commit), with the offline mock provider and a temp store. Compare each frame with the one of the same name in `19_terminal.md`.

What to look for: at 60x20 and 80x24 the result `391` and its verdict line are on screen (D1); the nucleus is drawn only where the words keep at least 14 rows; `/hault` says `no command /hault; did you mean /halt?` (D5); halted says `ACTIONS HALTED` and, where it fits, `questions still answered` (D14); with no identity the composer says so (D3); a line under the wordmark names the model; and `times 3` after `what is 17 * 23` is read as `391 times 3` and answered `1173` with the same verdict lines (the follow-up example).

Idle bytes at 120x40, one window, nothing happening (KB/s in three 15 s windows after a 3 s settle): before 40.5, 53.7, 35.9; after 0.0, 0.0, 0.0 (157 KB in total, all of it the first paint).

## 120x40

**120x40 idle (home)**

```text
   M A Y A N K
   model: routing chooses
                                                          N E W   T H I S   W E E K
                                                            memory · Eigenvalues of symmetric matrices are real · 20m
                                                            ago
                                                            memory · I switched from Vim to Helix in March · 20m ago
                           ⣀                                memory · My thesis advisor prefers short weekly updates ·
                         ⠄⠂⡤⣤⣧⣄  ⡀                          20m ago
                      ⠈   ⣼⣿⣿⡿⣿⡧  ⠄                         memory · I study linear algebra on Tuesday mornings · 20m
                      ⠁ ⢈ ⣱⣿⣿⣿⣫⠇⢂⢀⣀                         ago
                       ⠄⡄⠄⡀⣿⣿⠧⣿⢂⠐⠐
                      ⣈⡖⡷⠚⠈⣷⣿⣮⡜⠓⢤⢤⡀                       Y O U   C O U L D   A L S O
                    ⠄ ⣽⣲⠫⣩⣽⣿⣿⣿⣏⢙⠉⢦⢉                         Teach it what helps you: 22 of your answers carried
                  ⠐ ⠁⣠⢧⡗⢢⡙⣿⣿⣿⢿⣿⣯ ⡸⡔⡄⡂                       records MAYANK could learn about, and none has a verdict.
                  ⢀⢡⡄⣌⠸⣿⡲⣷⣿⣿⣽⣿⣿⣷⣷⣣⢻⢻                        Answers from your own notes: 12 of your recent questions
                   ⠤⠱⣗⢫⣿⣽⣾⣿⣿⣺⣿⣿⣻⢃⡛⣖⡟⡆  ⠂                    found nothing of yours to draw on.
                    ⢸⢻⢸⣿⣿⣽⣿⣿⣿⣿⢴⣿⢩⢠⣍⡗⣇⠠   ⡀                  /discover shows how
                   ⠈⢸⢰⠋⣞⠾⣾⣿⣿⢹⣷⣾⣿⣤⠆⢽⣿⡇
                ⠈ ⡀ ⢸⢽⡇⣽⣾⢯⣿⣿⣿⣿⣮⣾⡦⡗⢄⣽⡥⠂                    27 records · 110 relations · placed by hashing-512 · 1 mark
                 ⠠ ⡀⠌⣿⡸⢺⢳⢿⣷⡏⣷⣽⣯⣿⣷⠃⠄⣾⠇⢀
                   ⠈⠈⠹⡆⢩⣛⣾⣿⣹⡌⢷⣿⣮⣿ ⠨⡟⠁⠂
                    ⠄⢀ ⢡⣯⢾⣷⢹⠲⢺⣿⠇⢿⡄⠠⠁  ⠂⠠
                    ⡀ ⡂⢠⣿⣾⣷⣿⡧⢾⣿⣟⢸⠁⠄ ⡀⠈
                      ⠐⢤⣝⣿⣶⡷⢨⣸⣾⡇⣹  ⠠
                    ⠐   ⣿⣿⣾⡗⢆⢽⣾⣶⢺ ⢂
                      ⡠⣀⣿⣿⢱⠃⠰⡨⣴⣿⣽⠁ ⢀
                   ⠈  ⠁⠄⣿⣟⢺ ⠐⠏⣽⡇⢼  ⠐
                       ⡀⣧⡇⡖  ⠐⣏⣿⠼ ⠂
                       ⠈⣷⣧⠇⠄ ⡀⣳⡿⣏
                       ⠂⢼⣟  ⢀ ⠘⣟⡅   ⠁
                      ⠁⢰⣿⣽   ⢐⢀⣾⡆
                       ⠊⠹⡉  ⠂ ⠈⠛⠁⠁
                        ⠐




   › ask anything  ·  /m searches your records  ·  ? keys
```

**120x40 a question typed**

```text
   M A Y A N K
   model: routing chooses
                                                          N E W   T H I S   W E E K
                                                            memory · Eigenvalues of symmetric matrices are real · 20m
                                                            ago
                                                            memory · I switched from Vim to Helix in March · 20m ago
                           ⣀                                memory · My thesis advisor prefers short weekly updates ·
                         ⠄⠂⡤⣤⣧⣄  ⡀                          20m ago
                      ⠈   ⣼⣿⣿⡿⣿⡧  ⠄                         memory · I study linear algebra on Tuesday mornings · 20m
                      ⠁ ⢈ ⣱⣿⣿⣿⣫⠇⢂⢀⣀                         ago
                       ⠄⡄⠄⡀⣿⣿⠧⣿⢂⠐⠐
                      ⣈⡖⡷⠚⠈⣷⣿⣮⡜⠓⢤⢤⡀                       Y O U   C O U L D   A L S O
                    ⠄ ⣽⣲⠫⣩⣽⣿⣿⣿⣏⢙⠉⢦⢉                         Teach it what helps you: 22 of your answers carried
                  ⠐ ⠁⣠⢧⡗⢢⡙⣿⣿⣿⢿⣿⣯ ⡸⡔⡄⡂                       records MAYANK could learn about, and none has a verdict.
                  ⢀⢡⡄⣌⠸⣿⡲⣷⣿⣿⣽⣿⣿⣷⣷⣣⢻⢻                        Answers from your own notes: 12 of your recent questions
                   ⠤⠱⣗⢫⣿⣽⣾⣿⣿⣺⣿⣿⣻⢃⡛⣖⡟⡆  ⠂                    found nothing of yours to draw on.
                    ⢸⢻⢸⣿⣿⣽⣿⣿⣿⣿⢴⣿⢩⢠⣍⡗⣇⠠   ⡀                  /discover shows how
                   ⠈⢸⢰⠋⣞⠾⣾⣿⣿⢹⣷⣾⣿⣤⠆⢽⣿⡇
                ⠈ ⡀ ⢸⢽⡇⣽⣾⢯⣿⣿⣿⣿⣮⣾⡦⡗⢄⣽⡥⠂                    27 records · 110 relations · placed by hashing-512 · 1 mark
                 ⠠ ⡀⠌⣿⡸⢺⢳⢿⣷⡏⣷⣽⣯⣿⣷⠃⠄⣾⠇⢀
                   ⠈⠈⠹⡆⢩⣛⣾⣿⣹⡌⢷⣿⣮⣿ ⠨⡟⠁⠂
                    ⠄⢀ ⢡⣯⢾⣷⢹⠲⢺⣿⠇⢿⡄⠠⠁  ⠂⠠
                    ⡀ ⡂⢠⣿⣾⣷⣿⡧⢾⣿⣟⢸⠁⠄ ⡀⠈
                      ⠐⢤⣝⣿⣶⡷⢨⣸⣾⡇⣹  ⠠
                    ⠐   ⣿⣿⣾⡗⢆⢽⣾⣶⢺ ⢂
                      ⡠⣀⣿⣿⢱⠃⠰⡨⣴⣿⣽⠁ ⢀
                   ⠈  ⠁⠄⣿⣟⢺ ⠐⠏⣽⡇⢼  ⠐
                       ⡀⣧⡇⡖  ⠐⣏⣿⠼ ⠂
                       ⠈⣷⣧⠇⠄ ⡀⣳⡿⣏
                       ⠂⢼⣟  ⢀ ⠘⣟⡅   ⠁
                      ⠁⢰⣿⣽   ⢐⢀⣾⡆
                       ⠊⠹⡉  ⠂ ⠈⠛⠁⠁
                        ⠐




   › what should I study next
```

**120x40 `what is 17 * 23`**

```text
   M A Y A N K
   model: routing chooses · last kernel
                                                          › what is 17 * 23

                                                          391
                         kernel⢀
                     ⠂  ⠈   ⢸⠃     ⠁  ⠂                     answered by kernel, no model · in 0.0 s · 0 record(s)
               ⡀ ⠈       ⡀  ⢠ ⡀          ⠈  ⢀               sent · verified
            ⡀   ⠠   ⠈  ⠄⠄  ⠐⢠ ⠈  ⠠ ⠁   ⠠       ⢀            ✓ independent recomputation: recomputed with exact
            ⠄    ⠠ ⢀     ⠂  ⠡⠠   ⠐ ⠈   ⠄   ⠂                  fractions, and every number given is used
         ⠄⠁         ⠂⡀   ⣠⡄ ⢈   ⠠ ⠠  ⢀ ⠈ ⠄    ⠠   ⠁         none of your records is about this
      ⢀⠠    ⠄⢄⡀ ⠐      ⢠⢰  ⣄⣈⣄              ⡂     ⠄ ⠠       a calculation MAYANK's solvers recognise: computed here
    ⢀       ⠐⢈⠑⠂⣀  ⠂  ⡀⢀⠄  ⣾⣿⣿⡇⠠  ⠁   ⠄ ⠂⠠    ⡀     ⡀       and checked a second way, no model
     ⠈     ⠠ ⠐⠈⠂ ⠁⠐⠄⢀⠈ ⡄   ⣹⢿⢼⡧                ⠂      ⠁
   ⠁⠂   ⠐⠈    ⠃ ⠑ ⢀ ⢉⠁⢠⡀⢠⣳⢭⡬⢼⢨⢾⢯⡲ ⠘ ⠐⢀ ⠄ ⠄ ⠄ ⢀⠁      ⠁    C L A I M S
  ⠈      ⠈  ⠠ ⠃⢈⣀⠘⢾⡀ ⢀⢁ ⣾⢃⣸⣾⣸⣾⣿⣄⣿⡆         ⠁⠠   ⠈⡀     ⠉    1 computed and checked
  ⠂⠁   ⢀ ⠐ ⢠⡦⢐⡙   ⠠⠨⣀⡈ ⡰⣼⠁⣿⣿⢿⡞⣿⠏⡾⣿⡀   ⠄   ⠠   ⠘ ⠠      ⠄    ✓ 391
  ⢀⠂  ⢀  ⡀⠐ ⢄ ⠘⠌⠁⡈⠂⢐⡋⠩⠕⣟⣿⢀⢼⡁⣹ ⣹⡅⢸⣟⡎⢀      ⠠     ⠂⠈⠠⢀  ⠠
   ⠠   ⢠    ⠂⡄ ⠃   ⢂⠁  ⣿⡅⢤⠟⠉⣹⡘⡋⢻⠞⣻⡶⢂⡁⡀   ⠂   ⠐   ⠁  ⠄ ⢀
  ⠠ ⠐ ⠠⡀ ⠁   ⢀ ⠃⢀ ⢘⠈   ⢻⡇⢸ ⣎⡼⡤⠇⢸⠂⢺⠃⠈⠁⠘⠃          ⢀⢀ ⠠⠄
     ⠐⠂⡀  ⠈  ⠄⢁⠘  ⡋    ⢙⠋⢼⢀⠋⡇⡧⡏⢹ ⠫    ⢈    ⠈  ⠈⠈    ⡐
  ⠐  ⠂ ⠈⡀ ⠠   ⠈⡘ ⡘⠁  ⣁⠠⠊⢄⢸⢴⣼⠧⣷⣵⣼⠂⠠ ⠂    ⢀    ⢀    ⠐ ⠠
   ⢀⠈   ⠠⠈ ⠄   ⠁⣓⠉⠠⠂    ⠈⣰⣸⣼⡀⢻⣿⣽⢄⠈             ⣀⠘⠈ ⠐
     ⠁  ⢀  ⡀⢀⠐ ⠡⠿⠁     ⠉ ⢺⢜⠼⢈⢸⢸⢹⠁⠁   ⠐   ⠠⢂ ⠠     ⠠
    ⠠ ⠁           ⠁ ⠙ ⠠  ⣿⡍⣋ ⢸⣸⢸ ⡀⠆⠠  ⠂ ⠂     ⠁ ⠆      ⠂
       ⠈ ⠠⠐ ⠁   ⠄⠐       ⢸⣷⠃ ⠘⣶⡟       ⠁  ⠠  ⢀⠁       ⡀
      ⠈     ⢄ ⢀ ⠐     ⠈  ⢴⣿⠁  ⢛⠃   ⠐      ⠄⠁⠐
       ⠐       ⠂⢀ ⠠  ⠄⡄  ⣿⣟⠈  ⢿⡷⡄  ⡀⠈ ⠈⠐⡀  ⠈       ⠠
          ⡀     ⠐    ⠠   ⠐⠈  ⠠ ⠁  ⠐   ⢀ ⠈        ⠄
                     ⠃    ⢀⢀ ⠁   ⠠⠐           ⢀
            ⠈                  ⠁
               ⠈  ⢀         ⣤⡄         ⢀   ⠈
                      ⠐  ⠠  ⠉⢁   ⡀  ⠠




   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)  ·  esc home
```

**120x40 follow-up: `times 3`**

```text
   M A Y A N K
   model: routing chooses · last kernel
                                                          › 391 times 3

                                                          1173
                         kernel
                        ⠄  ⠈⢸⠃⠁  ⠈   ⠄                      answered by kernel, no model · in 0.0 s · 0 record(s)
                 ⢀   ⠁      ⢠           ⠈   ⠄               sent · verified
               ⠠ ⠠   ⠐⢀   ⠨ ⢠⠂ ⠂⢀  ⠠           ⠄            ✓ independent recomputation: recomputed with exact
             ⡀⠂       ⠁ ⠠ ⠂ ⠠⡀   ⠌   ⠠ ⠈         ⠠            fractions, and every number given is used
          ⠐     ⠐⠁⡀⠐    ⢀⡀  ⢈  ⠄ ⠄   ⡀⠘    ⠂                none of your records is about this
       ⠐  ⠈     ⢀    ⠐⠄⢀⡉⠁⡁ ⢈             ⠈⠠   ⠁    ⠁       a calculation MAYANK's solvers recognise: computed here
     ⠠  ⠐  ⢀⠂⠈⣤     ⡀ ⡀⠉  ⠈ ⣈⠂    ⠐  ⠈⠠  ⠐ ⠐     ⠐    ⠄     and checked a second way, no model
    ⠄  ⡀      ⠚⠐⠕ ⢄  ⡀⠁⠊ ⠁  ⢋  ⢀             ⢀⠁    ⠐        read as 391 times 3: it continues the last calculation
   ⠠      ⡀ ⠈ ⠘  ⠢⠐ ⡂⠇⢘⡀⡀ ⠠ ⢘⠈⠂⠂ ⠂⢀⠐ ⠂ ⠠⠄⠠⠠⠐   ⠠     ⠠ ⠠
   ⠠  ⠁ ⠈⠄    ⠈⠂ ⠄⢐⣬⠄ ⠃ ⠐⠄⢀ ⢈ ⠄⠑           ⠈ ⠂ ⡀⠐         C L A I M S
   ⢀ ⠄    ⢠ ⢀ ⠥⠃⠌⠁⠁⡁⢑⠊ ⠈⠁  ⢁⢘⠄  ⠈⠂⠈    ⠂   ⠂  ⢈ ⠐ ⠄   ⠁     1 computed and checked
    ⢀   ⠐   ⡛ ⠉⠑⠒⡀⠢⠚⠿⠐⣓⠠⣄⠠⡀⢀⣈ ⠈⠁⠠⡀⠑    ⠈         ⡐ ⠐  ⠈     ✓ 1173
    ⠈  ⠁  ⠐  ⠣⠈⠘   ⠃⠃   ⠈ ⡉ ⢙⠈⠛⠐⠦⠠⠬⠢⣣⣈    ⠁   ⠁     ⠂ ⠐
    ⢀⠁⢀⠁⡀⠁⠐  ⠘ ⠈⠂ ⠘⠘⡀⠈     ⠁⠨⣈ ⠤ ⠒ ⠍ ⠉ ⢀    ⢀   ⡐ ⠄ ⠈⠈
       ⠤⠈⠐    ⢘ ⠃ ⠓⠁      ⠡⠄⠈⠉ ⢀    ⠄               ⠘
    ⠠ ⠐⠈ ⠐  ⡀⢀ ⠃⠃⠘⠃   ⢀⠅⠈⠁  ⡀       ⠐    ⠠    ⠄ ⢀⡀ ⠘
     ⢀⠁ ⠁ ⡀⠐ ⠠  ⠛⠛⡀⡈⠐⠂    ⠁      ⠠            ⠄ ⠄⠈⠈
      ⠂  ⢀⢀   ⢀⠐⠸⢇⢀      ⠁    ⡀       ⠈⠈   ⠐⠄ ⢂  ⠂     ⡀
      ⠨             ⠁⠈⠐  ⠄ ⡀ ⢀  ⡂ ⢀⠐ ⠄ ⠐⡀⠈   ⠠⠈⠈
       ⠈ ⠠ ⠂ ⠈ ⠄   ⠁       ⠁    ⠄        ⡀ ⠐          ⠄
        ⠁  ⠠ ⠠⠠  ⠐      ⠁⠁   ⡀    ⢀ ⠐  ⢀⠁  ⡀⠈
         ⠐    ⠁  ⠰  ⠠⠂⠂ ⢀   ⢀   ⠠⠄   ⠁ ⢀⠠          ⠈
            ⠄    ⠁  ⢀ ⠠   ⠈ ⠐ ⡀    ⠂  ⠠          ⠐
              ⡀      ⠈    ⠠⠄  ⢀  ⠘             ⠄
                 ⡀                          ⡀
                    ⠄       ⣤⡄          ⠠
                       ⠈  ⠐ ⠉⠁⠄   ⠄  ⠂




   › ask anything  ·  /m searches your records  ·  ? keys
     read as: 391 times 3  (it continues the last calculation)
```

**120x40 `?`**

```text
   M A Y A N K
   model: routing chooses · last kernel
                                                          K E Y S                                                     │

                                                          enter          ask (or run a /command)            tab
                         kernel                           ↑ ↓            history in the composer; selection in a list
                       ⢀   ⠂⢸⠃⠁  ⠈  ⠐   ⡀                 esc            back                                pgup pgd
                    ⠈       ⢠              ⠐              ctrl-c         stop a running calculation; quit when idle (
               ⢀⢀⠈  ⠐    ⠁⠠ ⢰⠐  ⡀ ⠄           ⠠
             ⡀       ⠐⠁ ⠠⠂  ⠠⡀  ⠨   ⠐ ⢈          ⠠
         ⠠   ⠁  ⠂⡂ ⠐        ⢈ ⠄  ⠄   ⠄⠂   ⡁         ⡀     C O M M A N D S
       ⡀   ⠂         ⠔  ⠛ ⠂ ⢈              ⠄  ⠁
     ⢀   ⠄ ⢠ ⠐⢠⡄⠈   ⡀  ⠛  ⠑⡀⢈⠂    ⠐ ⠁ ⠐  ⠐ ⠂ ⢀  ⠈     ⠂   /m TEXT        search your records (also: /memory)
    ⢀        ⠐⠈⠠⡐⠂⢀⡀  ⠃⠃ ⠁ ⠈⢊  ⢀             ⢀     ⠁      /check         put the claims to a second model (one model
   ⢀   ⠈     ⠂⠘  ⢰  ⠐⠇⢘    ⡄⢈⠓ ⠐ ⡂ ⠐⠂⠐  ⠂⠠⠂⠐⡀  ⠄     ⠄ ⠂  /home          what needs you now                 /cockpit
    ⡀ ⠐  ⡁⠁    ⠃ ⠠ ⣄⣃⠐⠑⠁⠘⠄⢀ ⢈ ⠠⠃             ⠈⢀⠄⠐    ⢀    /why           the last answer's receipt: route and why, mo
     ⢀    ⡀⢀  ⡐⠇⠰⠂⠘⡈⠁⠣ ⠂⠁  ⠁⣨⠄  ⠈⠂ ⠁   ⠐   ⠐ ⢀  ⠈ ⠠   ⡀   /plan TEXT     make TEXT an objective (an ambition, said pl
    ⠁    ⠄  ⠛⡀⠚⠘⠒ ⠠⠟⠸⡓⢀⡶⢀⣀ ⣀⢈ ⠈⠁⠠⠄⠑   ⡈       ⡀  ⠌ ⠐      /answer TEXT   answer the objective's questions, in your wo
     ⠑ ⠂   ⠐ ⠃⡁⠘ ⠈⠘ ⠃    ⠑⠈⡁⢘⠋⠑⠒⠢⠔⠬⠮⣦⣀    ⠈         ⢁ ⠁   /approve       approve the objective; in a project folder i
     ⠈ ⡁  ⠁⠄ ⠈⠂ ⠃ ⠘⡘  ⠁    ⠈⠈⢄⡁⠠⠄⠐⠂⠨ ⠉  ⡀  ⢀ ⠄  ⡂ ⠄ ⡀ ⠁   still waits for you)
     ⠁ ⠠⢈⠂    ⠘⢀⠃ ⠛⠁       ⠥ ⠉⠁ ⢀ ⠐                ⢀⠈     /allow [all]   let the action it waits on go ahead · /deny
     ⠠ ⠄⠂ ⠐ ⢀  ⠑⠘⠘⠊   ⢀⠌⠐⡈   ⡀       ⠈    ⠄   ⠠ ⢀⡀⣀⠁      /done ID       you did your part (a step or outcome only yo
      ⠐ ⠈ ⢀ ⠐ ⠠ ⠛⠘ ⡀⠑⠂            ⠄          ⠐  ⠠         /autonomy low  in this project, low-risk writes and test ru
      ⠘   ⡀     ⠘⠷⣈      ⠈     ⡀      ⠈⠁    ⠑ ⠨ ⠐      ⠠  risk always asks · /autonomy off · /autonomy: what is grant
       ⠢       ⠁     ⠁⠈⠐ ⠠ ⢀⡀ ⢀⠂ ⠄ ⡀⠁ ⠄ ⢂ ⠁  ⠄⠁⠈          /yes /no       did that answer work? (/fixed: it did, after
       ⠈ ⠠ ⠂  ⠡    ⠈            ⠠       ⢀ ⠐⠐ ⡀        ⠠   /discover      what MAYANK can do for you that you have not
         ⠁ ⠄  ⠤   ⠂     ⠉    ⢀    ⡀ ⡀⠂ ⠁⡀  ⠄              the exact command · enter on one puts it in the composer ·
          ⠐  ⠈   ⡂⠄ ⠔ ⠐ ⠄  ⢀   ⠠ ⠐     ⡀⠠           ⠁     /plain         the classic session (goals in a project fold
            ⠠       ⢀  ⠄   ⠉  ⡀    ⠈  ⠠           ⠂       /halt /resume  the stop-all switch (the same one the page u
              ⢀       ⠁   ⠠⠂  ⢀  ⠑             ⠄          /new           a new conversation: what you ask next is not
                 ⢀                          ⡀             /forget        delete this session's log          /lite
                    ⠠   ⡀   ⣤⡄          ⠠                 /model NAME    answer with this model from now on (e.g. /mo
                           ⠂⠉⠁⠠   ⠄  ⠂                    /model auto    let routing choose again           /model
                                                          /quit

                                                          W H A T   Y O U   S E E

   › ask anything  ·  /m searches your records  ·  ? keys
     read as: 391 times 3  (it continues the last calculation)
```

**120x40 a mistyped command: `/hault`**

```text
   M A Y A N K
   model: routing chooses · last kernel
                                                          › 391 times 3

                                                          1173
                         kernel
                       ⢀   ⠂⢸⠓   ⠁  ⠂  ⢀                    answered by kernel, no model · in 0.0 s · 0 record(s)
                    ⠐       ⢠              ⠂                sent · verified
                 ⠈ ⠠    ⠂ ⡀ ⢢  ⢀ ⠄            ⠂             ✓ independent recomputation: recomputed with exact
            ⢀  ⠈⠁    ⠊  ⢠   ⠠⡀  ⠡   ⠐⠈⡀          ⠂            fractions, and every number given is used
         ⠠   ⠁ ⠠ ⠄ ⠠        ⢈⠄   ⠄   ⠆   ⢁         ⢀        none of your records is about this
           ⠄    ⠈   ⠄⠐  ⠛ ⠂ ⢈              ⠄ ⠁              a calculation MAYANK's solvers recognise: computed here
       ⠁ ⢀ ⠠ ⠐⢀⡀⠐      ⠛ ⠈⠂ ⢈⠂    ⠐⠈  ⠐  ⠐⠂  ⠠  ⠁    ⠐      and checked a second way, no model
    ⢀⠈     ⠁ ⠄⠘⠁⢖ ⣀ ⠈ ⠓⠁ ⠁⠁⠈⢊   ⡀            ⠠    ⠈         read as 391 times 3: it continues the last calculation
        ⠁    ⠄ ⠃ ⠤⡀ ⠒⢃⡊    ⢄⢈⠑ ⠐⡀⠈  ⠂ ⠁ ⠢ ⠐⠐⡀ ⠐     ⠐  ⠁
    ⠁  ⠄⢀⠂⠈    ⠃  ⠄⣄⡊⡘⠈⠂⠢⠁⢀ ⢈  ⠕             ⠈⢀⠠⠁    ⠠    C L A I M S
    ⠁     ⡀   ⢀⡚⠐⠆⠈⡊⠁⠣⠂ ⠈  ⠁⢘⠄  ⠈⠂ ⠈  ⡀⠐   ⠐ ⠄   ⠁⠐   ⠄     1 computed and checked
    ⠂ ⠁  ⠠ ⠈⠰⢇⠐⠛⠠⠄⠠⠶⢘⡚⢀⡶ ⣀ ⣀⢈ ⠈⠁⠠⠤⠈⠂  ⡀   ⢀   ⢀  ⠅ ⠈⡀       ✓ 1173
     ⠐⠄⠐    ⠄⠪⢀ ⠃ ⠱ ⠃   ⠈⠑⠈⢁⢘⠋⠐⠒⠠⠖⠨⠥⣢⣀              ⡀ ⡁
      ⠂⢂  ⠈⠠  ⠆ ⠃ ⢆⠘  ⠈     ⠉⠠⣈ ⠤ ⠊⠠ ⠉  ⢀ ⠠  ⠄  ⠅ ⠂ ⠄
      ⠁ ⠄⡓    ⠐⠄⡘ ⠆⠃       ⠨⠄⠈⠉  ⡀⠂                 ⡀⠁
      ⠄⠠⠂  ⠄⢀  ⠰⠘⠰⠊    ⡠⢁⠁⠁  ⢀        ⠁   ⠐    ⠂⠠⠄⡌
       ⠂⠈  ⡀ ⠃ ⡀⠰⠳⠁⣀⠈⠊            ⠠   ⡀      ⠂   ⠂
      ⠐⠁  ⡀      ⣾ ⡀      ⠁    ⡀       ⠈  ⢀ ⠁⢂⠨⢀⠁      ⠠
       ⠂⡀      ⠈     ⠈ ⠁⠂ ⠄ ⡠ ⠂⠄ ⠠ ⢀⠈ ⠠ ⢈    ⠂
       ⠈ ⠠ ⠂  ⠆     ⠁  ⢀         ⠄    ⢀ ⠄ ⠁ ⠂⡀        ⠐
         ⠈ ⠄  ⠤   ⠐      ⠁    ⡀  ⢀ ⡀ ⠁  ⠄ ⠠
           ⠂ ⠈  ⠐⢀⠄⠠⠂  ⠢   ⡀   ⠂  ⠂   ⢀ ⠐           ⠁
             ⠂      ⡀  ⠄   ⠈  ⢀     ⠁ ⠠           ⠂
               ⠄      ⠁   ⠄⠂  ⢀ ⠈⠐             ⠠
                  ⠄                         ⢀
                    ⠐   ⡀   ⣤⡄          ⠐
                           ⠈⠉⠁⠠   ⠄  ⠐




   › ask anything  ·  /m searches your records  ·  ? keys
     no command /hault; did you mean /halt?
```

**120x40 after `/halt`**

```text
   M A Y A N K                                               A C T I O N S   H A L T E D  ·  questions still answered
   model: routing chooses · last kernel
                                                          › 391 times 3

                                                          1173
                         kernel
                       ⢀   ⠂⢸⠓   ⠁  ⠂  ⢀                    answered by kernel, no model · in 0.0 s · 0 record(s)
                    ⠐       ⢠              ⠂                sent · verified
                 ⠈ ⠠    ⠂ ⡀ ⢢  ⢀ ⠄            ⠂             ✓ independent recomputation: recomputed with exact
            ⢀  ⠈⠁    ⠊  ⢠   ⠠⡀  ⠡   ⠐⠈⡀          ⠂            fractions, and every number given is used
         ⠠   ⠁ ⠠ ⠄ ⠠        ⢈⠄   ⠄   ⠆   ⢁         ⢀        none of your records is about this
           ⠄    ⠈   ⠄⠐  ⠛ ⠂ ⢈              ⠄ ⠁              a calculation MAYANK's solvers recognise: computed here
       ⠁ ⢀ ⠠ ⠐⢀⡀⠐      ⠛ ⠈⠂ ⢈⠂    ⠐⠈  ⠐  ⠐⠂  ⠠  ⠁    ⠐      and checked a second way, no model
    ⢀⠈     ⠁ ⠄⠘⠁⢖ ⣀ ⠈ ⠓⠁ ⠁⠁⠈⢊   ⡀            ⠠    ⠈         read as 391 times 3: it continues the last calculation
        ⠁    ⠄ ⠃ ⠤⡀ ⠒⢃⡊    ⢄⢈⠑ ⠐⡀⠈  ⠂ ⠁ ⠢ ⠐⠐⡀ ⠐     ⠐  ⠁
    ⠁  ⠄⢀⠂⠈    ⠃  ⠄⣄⡊⡘⠈⠂⠢⠁⢀ ⢈  ⠕             ⠈⢀⠠⠁    ⠠    C L A I M S
    ⠁     ⡀   ⢀⡚⠐⠆⠈⡊⠁⠣⠂ ⠈  ⠁⢘⠄  ⠈⠂ ⠈  ⡀⠐   ⠐ ⠄   ⠁⠐   ⠄     1 computed and checked
    ⠂ ⠁  ⠠ ⠈⠰⢇⠐⠛⠠⠄⠠⠶⢘⡚⢀⡶ ⣀ ⣀⢈ ⠈⠁⠠⠤⠈⠂  ⡀   ⢀   ⢀  ⠅ ⠈⡀       ✓ 1173
     ⠐⠄⠐    ⠄⠪⢀ ⠃ ⠱ ⠃   ⠈⠑⠈⢁⢘⠋⠐⠒⠠⠖⠨⠥⣢⣀              ⡀ ⡁
      ⠂⢂  ⠈⠠  ⠆ ⠃ ⢆⠘  ⠈     ⠉⠠⣈ ⠤ ⠊⠠ ⠉  ⢀ ⠠  ⠄  ⠅ ⠂ ⠄
      ⠁ ⠄⡓    ⠐⠄⡘ ⠆⠃       ⠨⠄⠈⠉  ⡀⠂                 ⡀⠁
      ⠄⠠⠂  ⠄⢀  ⠰⠘⠰⠊    ⡠⢁⠁⠁  ⢀        ⠁   ⠐    ⠂⠠⠄⡌
       ⠂⠈  ⡀ ⠃ ⡀⠰⠳⠁⣀⠈⠊            ⠠   ⡀      ⠂   ⠂
      ⠐⠁  ⡀      ⣾ ⡀      ⠁    ⡀       ⠈  ⢀ ⠁⢂⠨⢀⠁      ⠠
       ⠂⡀      ⠈     ⠈ ⠁⠂ ⠄ ⡠ ⠂⠄ ⠠ ⢀⠈ ⠠ ⢈    ⠂
       ⠈ ⠠ ⠂  ⠆     ⠁  ⢀         ⠄    ⢀ ⠄ ⠁ ⠂⡀        ⠐
         ⠈ ⠄  ⠤   ⠐      ⠁    ⡀  ⢀ ⡀ ⠁  ⠄ ⠠
           ⠂ ⠈  ⠐⢀⠄⠠⠂  ⠢   ⡀   ⠂  ⠂   ⢀ ⠐           ⠁
             ⠂      ⡀  ⠄   ⠈  ⢀     ⠁ ⠠           ⠂
               ⠄      ⠁   ⠄⠂  ⢀ ⠈⠐             ⠠
                  ⠄                         ⢀
                    ⠐   ⡀   ⣤⡄          ⠐
                           ⠈⠉⠁⠠   ⠄  ⠐




   › ask anything  ·  /m searches your records  ·  ? keys
     execution halted (from the terminal)
```

**120x40 no identity (boot error), after typing a question**

```text
   M A Y A N K

                                                          No CI identity in /private/tmp/claude-501/omega/a19/h_none.
                                                          Create one first: alter setup (or: pcim init --user <id>
                                                          --providers claude-cli)

                           ⣀
                         ⠄⠂⣄⣤⣧⣄  ⡀
                      ⠈   ⣼⣿⣿⡿⣿⡧  ⠄
                      ⠁ ⢈ ⣹⣟⣿⣿⣫⠇⢂⢀⣀
                       ⠄⡄⠄⡀⣿⢺⠏⣿⢂⠠⠐
                      ⣈⡴⡷⠚⠈⡀⠩⣈⡜⠓⢤⢤⡀
                    ⡀ ⣽⢲⠫⣩⣝⣟⢚⢯⣏⢙⠉⢦⢉
                  ⠐ ⠁⣠⢧⡗⢢⡙⣷⣿⣻⢯⣿⣯ ⡸⡔⡄⡂
                  ⢀⢡⡄⣌⠸⣱⠲⣷⣿⣿⣽⡯⣟⣷⣷⣣⢻⢻
                   ⠤⠱⣗⢫⣃⠠⢾⣿⣹⣺⢫⠿⣻⢃⡛⣖⡟⡆  ⠂
                    ⢸⢻⢸⢀⢕⢽⣘⣞⣯⣿⢤⣿⢩⢀⣍⡗⣇⠠   ⡀
                   ⠈⢸⢰⠋⡀⠠⣸⡷⢪⢸⣇⣼⡙⣤⠆⢽⣿⡇
                ⠈ ⡀ ⢸⢽⡇⡁⣾⠫⣵⣿⣿⣟⣪⣴⠢⡗⢄⣽⡥⠂
                 ⠠ ⡀⠌⣿⡨⠢⢣⠽⣧⠋⣷⡌⢫⣏⢧⠃⠄⣾⠇⢀
                   ⠈⠈⠹⡆⢉⣛⡐⡇⢩⡌⢧⢨⣮⣽ ⠨⡟⠁⠂
                    ⠄⢀ ⠁⣪⠎⣧⢸⠲⢺⢚⠅⢿⡄⠠⠁  ⠂⠠
                    ⡀ ⡂ ⣾⡠⡇⣻⡣⢸⢛⣝⢸⠁⠄ ⡀⠈
                      ⠈⠄⣕⠸⡄⡗⠈⢸⠖⡇⣹  ⠠
                    ⠐   ⡗⢺⠚⡗⢀⢸⣮⣖⢺ ⢂
                      ⡠⣀⡟⢮⢱⠃ ⠬⡀⡿⢹⠁ ⢀
                   ⠈  ⠁⠄⡟⢝⢺ ⠐⠉⡍⡇⢼  ⠐
                       ⡀⣇⡇⡶   ⣇⠪⠼ ⠂
                       ⠈⠣⣧⠇⠄ ⡀⣳⠭⣏   ⡀
                       ⠂⢾⢛  ⢀ ⠘⢛⡅
                      ⠁⢰⣷⣼   ⢐⢀⣼⡆
                       ⠊⠙⡍  ⠂ ⠈⠛⠁⠁
                        ⠐




   › no identity here: run `alter setup`, then `mayank` again
     No CI identity in /private/tmp/claude-501/omega/a19/h_none. Create one first: alter setup (or: pcim init --user
```

## 80x24

**80x24 idle (home)**

```text
   M A Y A N K
   model: routing chooses
  N E W   T H I S   W E E K
    memory · Eigenvalues of symmetric matrices are real · 20m ago
    memory · I switched from Vim to Helix in March · 21m ago
    memory · My thesis advisor prefers short weekly updates · 21m ago
    memory · I study linear algebra on Tuesday mornings · 21m ago

  Y O U   C O U L D   A L S O
    Answers from your own notes: 14 of your recent questions found nothing of
    yours to draw on.
    Teach it what helps you: 23 of your answers carried records MAYANK could
    learn about, and none has a verdict.
    /discover shows how

  28 records · 115 relations · placed by hashing-512 · 1 marked demo





   › ask anything  ·  /m searches your records  ·  ? keys
```

**80x24 a question typed**

```text
   M A Y A N K
   model: routing chooses
  N E W   T H I S   W E E K
    memory · Eigenvalues of symmetric matrices are real · 20m ago
    memory · I switched from Vim to Helix in March · 21m ago
    memory · My thesis advisor prefers short weekly updates · 21m ago
    memory · I study linear algebra on Tuesday mornings · 21m ago

  Y O U   C O U L D   A L S O
    Answers from your own notes: 14 of your recent questions found nothing of
    yours to draw on.
    Teach it what helps you: 23 of your answers carried records MAYANK could
    learn about, and none has a verdict.
    /discover shows how

  28 records · 115 relations · placed by hashing-512 · 1 marked demo





   › what should I study next
```

**80x24 `what is 17 * 23`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  › what is 17 * 23

  391

    answered by kernel, no model · in 0.0 s · 0 record(s) sent · verified
    ✓ independent recomputation: recomputed with exact fractions, and every
      number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed here and checked a
    second way, no model

  C L A I M S
    1 computed and checked
    ✓ 391





   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)  ·  esc home
```

**80x24 follow-up: `times 3`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  › 391 times 3

  1173

    answered by kernel, no model · in 0.0 s · 0 record(s) sent · verified
    ✓ independent recomputation: recomputed with exact fractions, and every
      number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed here and checked a
    second way, no model
    read as 391 times 3: it continues the last calculation

  C L A I M S
    1 computed and checked
    ✓ 1173




   › ask anything  ·  /m searches your records  ·  ? keys
     read as: 391 times 3  (it continues the last calculation)
```

**80x24 `?`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  K E Y S                                                                      │

  enter          ask (or run a /command)            tab        move between th
  ↑ ↓            history in the composer; selection in a list           enter
  esc            back                                pgup pgdn  scroll
  ctrl-c         stop a running calculation; quit when idle (twice while a que


  C O M M A N D S

  /m TEXT        search your records (also: /memory)          /claims    the c
  /check         put the claims to a second model (one model call)
  /home          what needs you now                 /cockpit   open the spatia
  /why           the last answer's receipt: route and why, model, cost, record
  /plan TEXT     make TEXT an objective (an ambition, said plainly, becomes on
  /answer TEXT   answer the objective's questions, in your words
  /approve       approve the objective; in a project folder it starts working
  still waits for you)

   › ask anything  ·  /m searches your records  ·  ? keys
     read as: 391 times 3  (it continues the last calculation)
```

**80x24 a mistyped command: `/hault`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  › 391 times 3

  1173

    answered by kernel, no model · in 0.0 s · 0 record(s) sent · verified
    ✓ independent recomputation: recomputed with exact fractions, and every
      number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed here and checked a
    second way, no model
    read as 391 times 3: it continues the last calculation

  C L A I M S
    1 computed and checked
    ✓ 1173




   › ask anything  ·  /m searches your records  ·  ? keys
     no command /hault; did you mean /halt?
```

**80x24 after `/halt`**

```text
   M A Y A N K       A C T I O N S   H A L T E D  ·  questions still answered
   model: routing chooses · last kernel
  › 391 times 3

  1173

    answered by kernel, no model · in 0.0 s · 0 record(s) sent · verified
    ✓ independent recomputation: recomputed with exact fractions, and every
      number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed here and checked a
    second way, no model
    read as 391 times 3: it continues the last calculation

  C L A I M S
    1 computed and checked
    ✓ 1173




   › ask anything  ·  /m searches your records  ·  ? keys
     execution halted (from the terminal)
```

**80x24 no identity (boot error), after typing a question**

```text
   M A Y A N K

  No CI identity in /private/tmp/claude-501/omega/a19/h_none. Create one
  first: alter setup (or: pcim init --user <id> --providers claude-cli)

















   › no identity here: run `alter setup`, then `mayank` again
     No CI identity in /private/tmp/claude-501/omega/a19/h_none. Create one f
```

## 60x20

**60x20 idle (home)**

```text
   M A Y A N K
   model: routing chooses
  N E W   T H I S   W E E K                                │
    memory · Eigenvalues of symmetric matrices are real ·
    21m ago
    memory · I switched from Vim to Helix in March · 21m
    ago
    memory · My thesis advisor prefers short weekly
    updates · 21m ago
    memory · I study linear algebra on Tuesday mornings ·
    21m ago

  Y O U   C O U L D   A L S O
    Answers from your own notes: 16 of your recent
    questions found nothing of yours to draw on.
    Teach it what helps you: 24 of your answers carried

   › ask anything  ·  /m searches your records  ·  ? keys
     pgdn: 5 more lines
```

**60x20 a question typed**

```text
   M A Y A N K
   model: routing chooses
  N E W   T H I S   W E E K                                │
    memory · Eigenvalues of symmetric matrices are real ·
    21m ago
    memory · I switched from Vim to Helix in March · 21m
    ago
    memory · My thesis advisor prefers short weekly
    updates · 21m ago
    memory · I study linear algebra on Tuesday mornings ·
    21m ago

  Y O U   C O U L D   A L S O
    Answers from your own notes: 16 of your recent
    questions found nothing of yours to draw on.
    Teach it what helps you: 24 of your answers carried

   › what should I study next
     pgdn: 5 more lines
```

**60x20 `what is 17 * 23`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  › what is 17 * 23                                        │

  391

    answered by kernel, no model · in 0.0 s · 0 record(s)
    sent · verified
    ✓ independent recomputation: recomputed with exact
      fractions, and every number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed
    here and checked a second way, no model

  C L A I M S
    1 computed and checked

   › ask anything  ·  /m searches your records  ·  ? keys
     tab claims  ·  /check asks a second model (one call)
```

**60x20 follow-up: `times 3`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  › 391 times 3                                            │

  1173

    answered by kernel, no model · in 0.0 s · 0 record(s)
    sent · verified
    ✓ independent recomputation: recomputed with exact
      fractions, and every number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed
    here and checked a second way, no model
    read as 391 times 3: it continues the last calculation

  C L A I M S

   › ask anything  ·  /m searches your records  ·  ? keys
     read as: 391 times 3  (it continues the last calcula
```

**60x20 `?`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  K E Y S                                                  │

  enter          ask (or run a /command)            tab
  ↑ ↓            history in the composer; selection in a l
  esc            back                                pgup
  ctrl-c         stop a running calculation; quit when idl


  C O M M A N D S

  /m TEXT        search your records (also: /memory)
  /check         put the claims to a second model (one mod
  /home          what needs you now                 /cockp
  /why           the last answer's receipt: route and why,

   › ask anything  ·  /m searches your records  ·  ? keys
     read as: 391 times 3  (it continues the last calcula
```

**60x20 a mistyped command: `/hault`**

```text
   M A Y A N K
   model: routing chooses · last kernel
  › 391 times 3                                            │

  1173

    answered by kernel, no model · in 0.0 s · 0 record(s)
    sent · verified
    ✓ independent recomputation: recomputed with exact
      fractions, and every number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed
    here and checked a second way, no model
    read as 391 times 3: it continues the last calculation

  C L A I M S

   › ask anything  ·  /m searches your records  ·  ? keys
     no command /hault; did you mean /halt?
```

**60x20 after `/halt`**

```text
   M A Y A N K                A C T I O N S   H A L T E D
   model: routing chooses · last kernel
  › 391 times 3                                            │

  1173

    answered by kernel, no model · in 0.0 s · 0 record(s)
    sent · verified
    ✓ independent recomputation: recomputed with exact
      fractions, and every number given is used
    none of your records is about this
    a calculation MAYANK's solvers recognise: computed
    here and checked a second way, no model
    read as 391 times 3: it continues the last calculation

  C L A I M S

   › ask anything  ·  /m searches your records  ·  ? keys
     execution halted (from the terminal)
```

**60x20 no identity (boot error), after typing a question**

```text
   M A Y A N K

  No CI identity in
  /private/tmp/claude-501/omega/a19/h_none. Create one
  first: alter setup (or: pcim init --user <id>
  --providers claude-cli)











   › no identity here: run `alter setup`, then `mayank` a
     No CI identity in /private/tmp/claude-501/omega/a19/
```
