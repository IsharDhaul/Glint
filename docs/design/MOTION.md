# Motion spec (Dune)

Read with `docs/design/DUNE.md`. This is the single source for how Glint moves. Values live in code as tokens (`web/src/lib/motion/tokens.ts`), never inline.

## 1. What motion is for

Every moving thing does one of four jobs. If it does none, cut it.

| Job | In Glint |
|---|---|
| **Orientation**: where am I | The sky is one continuous space. Depth layers move at different rates, so scroll reads as travel. A column of stars at the right edge marks which exhibit you are on. |
| **Feedback**: my action landed | The sky leans toward the cursor. An exhibit grows under it. A pressed button dips. |
| **Transition**: what changed | Cards rise as they enter and reverse if you scroll back. A route change keeps the sky and swaps the page. |
| **Narrative**: what to read next | Dust drifts to the exhibit you are reading and a constellation draws round it. While Nebula works, dust tightens round the prompt bar; when the answer lands, it releases to the result. |

Rules:

1. **Calm amplitude, rich structure.** Many layers, each moving a little. Nothing moves more than 64 px or faster than 400 ms unless the user is driving it. The arrival at Nebula (§9a) is the one scripted move that does: the person is typing, so they are driving it.
2. **Scrubbed, not triggered.** Scroll effects follow scroll position, so scrolling back reverses them. Nothing plays once and stays.
3. **Springs for anything a hand drives** (cursor, scroll, hover). **Curves for anything the app drives** (enter, exit, route change).
4. **Content never waits for motion.** Text is readable on first paint. The sky fades in behind it.
5. **Motion never carries meaning by itself.** Every state it shows also shows in text or a static mark.
6. **Reduced motion is a first-class design**, not an off switch: a still, settled sky; final states; opacity-only hover.

## 2. Tokens

Durations

| Token | ms | Use |
|---|---|---|
| `instant` | 80 | press, toggle |
| `fast` | 160 | hover colour, focus ring |
| `base` | 240 | enter, exit, route crossfade |
| `slow` | 400 | panel, sheet, plan step tick |
| `scene` | 700 | first-load reveal of the hero, per word 160 apart |
| `ambient` | 2400+ | sky fade-in, twinkle period 6 to 18 s, constellation draw 3.2 s |

Curves

| Token | cubic-bezier | Use |
|---|---|---|
| `standard` | 0.2, 0, 0, 1 | moves within the screen |
| `enter` | 0.05, 0.7, 0.1, 1 | arriving (decelerate) |
| `exit` | 0.3, 0, 0.8, 0.15 | leaving (accelerate) |
| `linear` | — | anything scrubbed by scroll |

Springs (Motion's `stiffness / damping / mass`)

| Token | Values | Feel | Use |
|---|---|---|---|
| `follow` | 60 / 20 / 1 | slow, no overshoot | sky leaning to the cursor |
| `scroll` | 120 / 30 / 1 | tight, critically damped | smoothing scroll progress |
| `lift` | 260 / 24 / 1 | quick, about 3% overshoot | exhibit growth, button hover |
| `tilt` | 180 / 22 / 1 | soft | exhibit tilt and spotlight |
| `settle` | 140 / 18 / 1 | visible settle | release on pointer leave |
| `sheet` | 440 / 42 / 1 | quick, critically damped (response 0.3 s), takes a fling's speed | a phone sheet and the drawer: open, close, and the release of a drag (WT-74) |

## 3. Three inputs, one loop

The sky reads three signals. Each is a motion value; nothing sets React state per frame.

| Signal | Raw | Smoothed by | Drives |
|---|---|---|---|
| Scroll | `scrollY` and each act's progress, 0 to 1 | `scroll` spring | depth layers, photo layers, reveals, the rail |
| Scroll velocity | px per second | low-pass, clamp ±1200 | dust stretch (max 14 px), nothing else |
| Pointer | x, y in -0.5 to 0.5 of the window | `follow` spring | sky lean, dust drift, spotlight on the hovered exhibit |
| Time | seconds | — | twinkle, photo breathing, constellation draw, one shooting star every 15 to 25 s |

One `requestAnimationFrame` loop owns the canvas. DOM layers are driven by motion values (transform and opacity only), so React does not re-render during scroll or pointer movement.

## 4. The sky: layers

Back to front. "Scroll" is the fraction of page scroll the layer moves by; "lean" is the most it shifts toward the cursor.

| Layer | What | Scroll | Lean | Other |
|---|---|---|---|---|
| Photos | Cliffs across the top; Orion, Lagoon, cluster further down | 0.55 to 0.66 | 40 px | strength 0.16 (data pages 0.14); scale 1 to 1.08 across its act; rotate ±1.5°; breath ±1.2% over 25 s; `mix-blend-mode: screen` |
| Far stars | 50% of stars, 1 device px | 0.72 | 70 px | twinkle ±18% |
| Mid stars | 35%, 1 to 2 device px | 0.86 | 40 px | |
| Near stars | 15%, with four-point spikes on the brightest 2% | 0.98 | 14 px | |
| Dust | up to 1,100 points | free | drifts after the cursor, lagging | a third gathers on the active exhibit's edge |
| Constellation | 8 points round the active exhibit, lines drawn in order | with content | — | never crosses the exhibit; 30% opacity |
| Rail | one star per exhibit at the right edge | fixed | — | current one lit |
| Content | the page | 1.0 | — | |

- Stars are snapped to device pixels. No blur, no glow halos beyond the spikes.
- Star density is a little higher inside each photo, so the photos feel part of the field.
- The sky is mounted once in the root layout and survives route changes.

## 5. Scroll choreography (home)

Scroll is one timeline cut into acts. Each act has a range of scroll progress and its own keyframes. Everything is linear in scroll and smoothed by the `scroll` spring.

| Act | Section | What moves |
|---|---|---|
| 0 | Hero | Cliffs at full strength, drifting up at 0.55. Dust frames the prompt bar. Leaving: cliffs fade to 0 by the end of the act; the headline holds, then goes with the page. |
| 1 | Screen the market | Orion fades in behind the exhibit (0 to 0.16 over the first 40% of the act), scales 1 to 1.08, rotates +1.5°. The exhibit rises 22 px and fades in over the last 30% of the window height. The title lights word by word, 12% of progress apart. Dust crosses from the prompt bar to this exhibit. |
| 2 | Read with sources | Orion fades out as the Lagoon fades in on the other side. Same entry for exhibit and title, mirrored. |
| 3 | Build the pitch | Cluster fades in. The slide inside the exhibit is the brightest thing on screen; photos drop to 0.12 here. |
| 4 | Argue the trade | Orion returns, mirrored. |
| 5 | Proof (three figures) | Photos out. Stars only. Figures count up once, tied to progress, and hold. |
| 6 | Close (prompt bar again) | Cliffs return from below at 0.1. Dust frames the prompt bar. |

Across the whole page the star field scales 1 to 1.06 (a slow dolly), so the end of the page feels nearer than the start.

Other pages use acts 0 and a generic "body" act: photos confined to the header, stars and dust below, cards rising as they enter.

## 6. Cursor: the sky follows

- The whole field shifts **toward** the cursor: near stars least, far stars most (table in §4). It should feel like turning your head, not dragging a picture.
- The shift runs through the `follow` spring, so it lags by about a third of a second and never snaps.
- Dust within 320 px drifts after the cursor at up to 6 px a frame. No swirl, no repulsion.
- With no pointer (touch, keyboard), the lean is 0 and the device tilt is not used.

## 7. Home exhibits: growing under the cursor

The four exhibits and the proof row. One exhibit is active at a time.

**On pointer enter** (after 60 ms of hover intent):

1. **Lift.** Scale 1 to 1.035 on the `lift` spring; shadow deepens; z-order above its neighbours.
2. **Tilt.** Up to 4° on each axis toward the cursor, on the `tilt` spring, with `perspective: 1200px`. The inner panel sits 12 px nearer than the frame (`translateZ`), so content parallaxes against its border.
3. **Spotlight.** A 280 px soft light follows the cursor across the surface, and a 1 px edge light tracks the nearest border.
4. **Play.** The sample inside runs once: funnel bars fill left to right 60 ms apart, figures count with `@number-flow/react`, the cited figure in the report underlines, the slide's bars rise, the debate's three turns appear in order.
5. **Context recedes.** Other exhibits drop to 0.7 opacity and 0.985 scale. The scene's text column stays at full strength.
6. **Sky answers.** Dust gathers on this exhibit's edge and its constellation draws.

**On pointer leave:** everything returns on the `settle` spring. The sample holds its end state.

**Press:** scale 0.99 for `instant`, then the route change.

**Keyboard focus:** lift, spotlight centred, play, context recedes. No tilt.

**Touch:** no hover states. The sample plays when the exhibit is 60% in view.

**Reduced motion:** opacity and border change only; the sample shows its end state.

Guard rails: the tilt never moves text more than 3 px; scale never causes layout shift (transform only, with room reserved); hover never hides or reveals information that is not also reachable by keyboard.

## 8. Route changes

- The sky stays mounted. The page content crossfades over `base` with React's `<ViewTransition>`.
- An exhibit that opens its page morphs into that page's header (shared element), `slow`, `standard`.
- During the change the star field eases 24 px in the direction of travel and settles: forward goes right, back goes left.
- Without browser support the route changes instantly.
- Inside one shell the shell stays: between `/nebula` and a chat, or one chat and another, only the thread crossfades, over `fast` (switching chats happens tens of times a day). The chat list does not fade.

## 9. Nebula at work

| State | Sky | Text (always present) |
|---|---|---|
| Idle | dust drifts | placeholder cycles example prompts |
| Sent | dust tightens to the prompt bar's edge over `slow`; orbit speed doubles | "Nebula is reading the 10-K…" |
| Streaming | one bright point travels the border, 12 s a lap | the step that is running |
| Done | dust releases toward the result over `scene` | the result |
| Failed | dust returns to drift; no red flash | what failed and what to do |

No motion plays on page load that calls a model (principle: no model call on load).

On `/nebula` the states are the same, with the composer as the prompt bar and the answer as the result. The text while streaming is the step Nebula is on ("Reading ADBE's metrics"). The answer arrives whole, after its figures are checked: it fades in and rises 8 px over `base`. Words never stream (docs/nebula/CHAT.md C1). A step row ticks in over `slow`. On the first send of a new chat the composer moves from the middle of the pane to the foot of the thread over `slow`, `standard`.

## 9a. Arriving at Nebula

Agreed 11 Dec 2026 (docs/nebula/CHAT.md §6; built by WT-73). Typing in Home's bar takes you to `/nebula`. This is the one scripted move over 64 px (§1 rule 1): the person is typing.

**Trigger.** The first printable character in either Home bar. A paste counts. Not during IME composition, and not with ⌘ or Ctrl held. Travelling sends nothing.

**What must hold.** Typing is never blocked, and no keystroke is lost. Home's input takes keys until the route changes. The composer takes the words, the focus and the caret as soon as its box is in the document, not only when it lands: React can put the new page in the document and then wait, up to 500 ms, for a font the page starts to load, before the composer's own effects run. Keys, a paste and an input method's text in that wait go to the composer and reach the draft; Enter does nothing until it has landed. Should no text box have focus during a trip all the same, a key pressed then is caught on the page and goes into the draft the composer lands with.

**Timeline** (the first arrival in a session, sky moving). The bar on Home and the composer on `/nebula` are one component at one size, so the bar only translates and its text stays live.

| Element | Role | Starts | Duration | Motion |
|---|---|---|---|---|
| Prompt bar | lead | 0 ms | `slow`, `standard` | glides from its place on Home to the composer's place |
| Home's content | leaves | 0 ms | `base`, `exit` | fades (the route crossfade of §8) |
| Dust | the signature | 0 ms | `scene` | two spiral arms, at most three quarters of a turn, closing to a ring on the bar's edge; then released to its idle orbit |
| Star field | with the dust | 0 ms | `scene` | turns at most 3° about the bar's centre and dollies 1 to 1.03; back on the `settle` spring |
| Greeting | support | 120 ms | `base`, `enter` | fades in, rises 8 px |
| Chat list | support | 160 ms | `base`, `enter` | fades in, 16 px from the left, as one move |

The support lands by 400 ms, with the bar: nothing is still moving after the lead has settled. The ring closes as the bar settles. The turn is about the bar's centre, which on `/nebula` sits right of the window's centre, so the farthest corner moves furthest: on a 1440 × 900 window about 51 px with the turn and about 60 px with the dolly (WT-73 measured; about the window's centre it would be 44 px).

**What does not move.** The chat list's rows (one entrance per container: the list carries them). The top bar and the footer. The chips and pickers inside the bar, which ride with it. Nothing changes brightness.

**Other cases**

| Case | What happens |
|---|---|
| A second arrival in the same session | the glide and the crossfade only, on `base`. No galaxy |
| Back to Home | the route changes at once: no glide. A browser Back starts no view transition in this stack (Next restores the route inside the popstate event, and React starts none for it), so §8's crossfade doesn't play on Back either. No galaxy. The draft stays in the bar |
| Reduced motion, or a still sky | the route changes at once; focus and the draft move the same way |
| No view-transition support | the route changes at once; the dust still turns if the sky is moving |
| A second trigger while travelling | ignored |

**Feel check.** Step through a recording between 300 and 500 ms: the ring should close on the bar as it lands, not after. The spiral should read as one turn of a galaxy, not as a drain.

## 9b. Nebula's mark

Agreed 13 Dec 2026 (WT-75, DUNE.md D13). The graded Southern Ring beside "Let's invest", 48 px.

| What | Motion | Why |
|---|---|---|
| The photo | one turn every 120 s, linear, forever | ambient: slower than anything else on the page |
| The glow behind it | scale 1 → 1.06 and opacity 0.5 → 0.9, 6 s each way, `standard`, alternating | within the twinkle period (6 to 18 s) |
| While a message is on its way | the glow's period drops to `ambient` (2.4 s) | the page also says it in words (§1 rule 5) |

Transform and opacity only; paused off screen. Reduced motion: still, at the first frame. On a light theme the photo isn't screened (it would wash out) and sits on its own dark disc.

## 10. How to build it

| Option | For | Against | Verdict |
|---|---|---|---|
| **A. Motion (already installed) + one 2D canvas** | No new dependency. Motion values keep React out of the frame loop. `useScroll`, `useSpring`, `useTransform` cover scroll, cursor and hover. Canvas 2D handles 6,000 points comfortably. | We own the sky loop. | **Chosen.** |
| B. GSAP ScrollTrigger + `quickTo` | The standard for scrubbed scroll timelines and pinned scenes. | A second animation library next to Motion; two sources of truth for timing. | Not now. Revisit only if we add pinned scenes. |
| C. CSS scroll-driven animations only | Runs off the main thread; no JavaScript. | Firefox still ships it behind a flag; it maps scroll to progress and nothing more (no cursor, no velocity, no canvas). | Use for simple reveals, inside `@supports`, with the end state as the default. |
| D. WebGL (three.js, OGL) | Tens of thousands of stars, shader nebulae. | A large dependency and a second renderer for a calm sky that does not need it. | Deferred. The canvas sits behind an interface (`SkyRenderer`) so it can be swapped. |

Structure

```
web/src/lib/motion/tokens.ts        durations, curves, springs (this file's §2)
web/src/lib/motion/signals.ts       useSkySignals(): scroll, velocity, pointer as motion values
web/src/components/sky/SkyProvider.tsx   mounted in the root layout; owns the loop and the focus registry
web/src/components/sky/SkyCanvas.tsx     stars, dust, constellation, rail (pure draw functions in sky/draw/*.ts)
web/src/components/sky/SkyPhotos.tsx     the four photo layers as DOM, driven by motion values
web/src/components/sky/useSkyFocus.ts    an exhibit registers its box; the provider picks the active one
web/src/components/ui/Exhibit.tsx        lift, tilt, spotlight, play (§7)
web/src/components/ui/Reveal.tsx         rise-on-enter, scrubbed (§5)
```

- Pure functions (spring step, depth mapping, focus choice, constellation points) are unit-tested. I/O (canvas, events) stays at the edge.
- Boxes come from `ResizeObserver` and `IntersectionObserver`, cached. The loop never reads layout.
- `docs/design/dune/sky-reference.js` is the loop from the mocks. It is a reference for behaviour, not code to paste: it reads layout every frame, which the app must not.

## 11. Budgets

| Budget | Limit |
|---|---|
| Frame rate | 60 on a 2020 laptop at 1440×900, device pixel ratio 2, home page, while scrolling |
| Sky work per frame | 4 ms average, 8 ms worst |
| Canvas | 4.6 M pixels at most; lower the ratio before the count |
| Points | 5,200 stars, 1,100 dust |
| DOM animation | transform and opacity only; no layout or paint properties |
| Layout shift | 0 from motion |
| First paint | hero text does not wait for the sky; `cliffs.jpg` preloaded, the rest lazy |
| Idle | loop pauses when the tab is hidden or the sky is off screen |
| Slow device | 20 frames in a row over 24 ms: halve the dust; again: stop pointer follow; again: still sky |
| Bundle | no new dependency in WT-58 |

## 12. Accessibility

- `prefers-reduced-motion: reduce`: one settled frame, final states, no parallax, no tilt, no typing placeholder, no shooting stars.
- A "Reduce motion" toggle in Settings does the same for people who have not set it in the system.
- The canvas and photos are `aria-hidden`. Nothing in the sky is focusable.
- No flashing. Nothing changes brightness faster than three times a second.
- Text keeps 4.5:1 against the brightest pixel that can sit behind it; photos never sit behind body text on the home page.
- Every hover effect has a keyboard-focus equivalent.

## 13. Tests

| Kind | What |
|---|---|
| Unit (Vitest) | spring step converges; depth mapping; focus choice (hover beats centre; none when nothing is near); constellation points never fall inside the box; reduced motion returns final values; the arrival's spiral starts where the dust is, ends on the ring, and never grows its radius |
| e2e (Playwright) | home at reduced motion matches a stored screenshot; hovering an exhibit gives a scale above 1 and neighbours an opacity below 1; keyboard focus does the same; the last card on every page reaches full opacity at the bottom of the page; no console errors |
| Perf (`perf` marker) | scripted scroll of the home page: average sky frame under 4 ms, no long task over 50 ms |
| axe | clean at 1440 and 390 with the sky on |

## 14. Sources

- Figma, motion design fundamentals (the four jobs): https://help.figma.com/hc/en-us/articles/41237382040983-Motion-design-fundamentals
- Material Design, motion (informative, focused; easing and duration): https://material.io/design/motion and https://m3.material.io/styles/motion/overview
- Apple Human Interface Guidelines, motion (brief, precise feedback): https://developer.apple.com/design/human-interface-guidelines/motion
- Chrome, scroll-driven animations (off the main thread; browser support; transform and opacity; feature detection): https://developer.chrome.com/docs/css-ui/scroll-driven-animations and https://developer.chrome.com/docs/modern-web-guidance/guides/ui-behaviors/scrollytelling
- WebKit, scroll-driven animations with CSS: https://webkit.org/blog/17101/a-guide-to-scroll-driven-animations-with-just-css/
- Motion, scroll animations (`useScroll`, smoothing with `useSpring`) and the tilt card: https://motion.dev/docs/react-scroll-animations and https://motion.dev/examples/react-tilt-card
- GSAP, `quickTo` for pointer followers and ScrollTrigger scrub: https://www.gsap.com/blog/3-10/ and https://www.gsap.com/resources/st-mistakes/
- Next.js, view transitions: https://nextjs.org/docs/app/guides/view-transitions
- SaaSFrame, prompt input design (full-request examples, cost before sending): https://www.saasframe.io/blog/prompt-input-design-ai-ux
