# WT-74 · phone-native

| Wave | Size | Needs merged | Worktree | Branch | Ports |
|---|---|---|---|---|---|
| 15 | M | WT-73 | main checkout | `wt74-phone-native` | e2e on web 3074 |

**Goal.** On a phone Glint feels like an app, not a web page: a tab bar within thumb reach, sheets you pull down to close, taps that answer at once, no zoom into fields, the status bar in the page's colour, and nothing hidden under the notch or the home indicator.

**Owns.** `web/src/components/layout/TabBar.tsx`, `web/src/components/ui/Sheet.tsx`, `web/src/lib/motion/fling.ts` (and its test), `web/e2e/phone-native.spec.ts`, `docs/decisions/WT-74.md`. Edits, for the phone only: the viewport in `app/layout.tsx`; the phone rules in `app/globals.css` and `app/tokens.css` (`--tabbar-h`, the as-of height); the `sheet` spring in `lib/motion/tokens.ts` and MOTION.md §2; the theme colour in `lib/prefs.ts`; the top bar's Settings and Menu below 48rem; `AsOfLine`; the Drawer, the filters sheet and Compare moved onto `Sheet`; sticky bars lifted above the tab bar; press feedback in `Button`; four icons; the shortcut hints; the composer's focus on touch; the resizable panel groups below 1100 px; the reveal's view-timeline inset in `components/sky/sky.css`; the toast offset; the phone tests that used the top bar's Menu.

**Steps**

1. **Platform.** `viewport-fit=cover` and `interactive-widget=resizes-content`, zoom never disabled. `theme-color` in each theme's ground. No tap flash, no font inflation in landscape, `touch-action: manipulation` on controls, a control's label not selectable. Fields at 16px or more on touch screens.
2. **Tab bar.** Below 48rem: Home, Screener, Nebula, Fund, More, translucent over the page, padded above the home indicator, the current one in the brand colour. More is a sheet with the other pages and Settings. The top bar keeps the wordmark and search. The bar steps aside while a field has focus, and sticky bars sit on it.
3. **Sheets.** One bottom sheet: it rises on a spring and leaves the way it came, tracks the finger from where it was grabbed, resists past its open edge, and on release closes or settles by where the fling would come to rest, at the finger's speed. Reduced motion fades it. The filters sheet, Compare and More use it; the company drawer is pushed off to the right by its header.
4. **Small things.** The as-of line is one line on a phone and opens to the build. Next-step bars are one row with short labels. Shortcut hints are hidden on touch screens. Buttons give a little on press.
5. **Real phone.** Try every one of the above on a phone; the decisions file says what could not be checked in emulation.

**Done when**

- [ ] Every page at 390 px: no sideways scroll, the tab bar shows the current page, axe has no serious or critical issue (a11y.spec).
- [ ] A short slow pull on a sheet settles back; a quick flick closes it; the drawer closes when pushed right (phone-native.spec).
- [ ] A focused field hides the tab bar; fields are 16px on touch (phone-native.spec).
- [ ] Desktop and tablet unchanged, apart from Compare's sheet animating in and out and buttons giving on press; the drawer keeps its timing (shell.spec, compare.spec).
- [ ] Ishar has tried it on a real phone.
