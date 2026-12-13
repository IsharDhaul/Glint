# Lessons

Rules learned from mistakes in this repo. Protocol: "Lessons loop" in CLAUDE.md.
Format: `- YYYY-MM-DD · area · rule (why: what went wrong)`. Newest last. Promote lessons that hold into CLAUDE.md and delete them here.

- 2026-12-13 · web/motion · A Motion value animated to or from a percentage (`y: "100%"`) holds a string such as "0%" afterwards: convert it to px with the element's size before any arithmetic on `value.get()` (why: the sheet drag concatenated "0%" + 30 and the sheet never moved; a quick-flick test still passed because velocity alone closed it, so also test a slow drag that must settle back).
- 2026-12-13 · web/css · `scroll-padding` on `html` changes every `view()` timeline that keeps the default `auto` inset; give scroll-driven animations an explicit inset (`view(block 0px)`) and run sky.spec after touching scroll-padding (why: a `scroll-padding-bottom` for the phone tab bar ended every sky reveal 8 px early, the last card stopped at 0.97).
