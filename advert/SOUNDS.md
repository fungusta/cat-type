# Sounds

The seven key clicks in `sfx/` are single keystrokes from **Keyboard Soundpack #1 (Typing and Single Keystrokes)** by unicaegames, released under **CC0** (public domain): <https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes> (the page lists the archive as `unicae_games_keyboard_soundpack_1.zip`; the download is named `unicae_games_keyboard_soundpack_1_0.zip`; folder `Single Keys/`; recorded on a Cherry KC 1000).

| File | Source URL | Original file | Licence |
| --- | --- | --- | --- |
| `sfx/key-1.wav` | https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes | `Single Keys/keypress-004.wav` | CC0 |
| `sfx/key-2.wav` | https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes | `Single Keys/keypress-001.wav` | CC0 |
| `sfx/key-3.wav` | https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes | `Single Keys/keypress-013.wav` | CC0 |
| `sfx/key-4.wav` | https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes | `Single Keys/keypress-022.wav` | CC0 |
| `sfx/key-5.wav` | https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes | `Single Keys/keypress-021.wav` | CC0 |
| `sfx/key-6.wav` | https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes | `Single Keys/keypress-016.wav` | CC0 |
| `sfx/space.wav` | https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes | `Single Keys/keypress-010.wav` | CC0 |

Each was converted to 48000 Hz mono 16-bit PCM, trimmed so it starts on its click, given a gain that brings its peak to about 0.8, and cut to at most 0.25 s (the files are 0.18–0.24 s long). Where a file runs past 0.2 s it fades out from 0.2 s to its end; the shorter ones (`key-6`, `space`) are not faded.

When the advert is built, `scripts/build.mjs` also softens these seven clicks before mixing (`soften` in `src/mix.mjs`: a low-pass at 1600 Hz and a 6 ms fade-in, set by `KEY_SOFTENING`), then brings each back to the same peak (`KEY_PEAK`, 0.8) so the clicks stay even, and puts them through the same small room as the other effects. The files in `sfx/` themselves are unchanged.

The other five sounds (`pop`, `whoosh`, `swap`, `chime`, `tick`) are made in code by `src/effects.mjs`, and the background music by `src/music.mjs`. Both are original and use no recordings.
