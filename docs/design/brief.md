# Design brief: AskBaquiano landing page

Status: iterating (landing built: site/index.html from docs/design/src/)
Artifacts: options https://claude.ai/artifact/5PVi5qgkwjtKRejP6N9x7M · design __url__

## Product
- What it is: landing page for AskBaquiano, an open-source RAG that answers "why is the code like this?" about a
  codebase and cites the PR, issue or commit where each decision was made. Static page at
  askbaquiano.renatojobal.com (site/index.html, nginx). No live demo: visitors self-host.
- Users and context of use: recruiters and hiring managers skimming a portfolio link (first 10 seconds decide),
  and developers who read the architecture and may self-host.
- Platforms / viewports: desktop + phone, both designed (wide diagrams on desktop; stacked sections and swipeable
  diagrams on phone)
- Themes: dark only (Ren, 2026-12-30): every glow tuned once, still WCAG AA
- Accessibility target: WCAG 2.2 AA
- Implementation target: one hand-written static HTML file (no build step), inline SVG diagrams, Google Fonts allowed.

## Mood and brand
- Feels like: futuristic AI as **clean sci-fi minimal + data-viz / mission control**: precise thin lines, space,
  subtle holographic accents, and the system shown running (traces moving through the diagrams)
- Must not feel like: generic AI template (purple-blue blob, sparkles, "supercharge" copy), gamer RGB neon
- Fixed brand assets: none. Name "AskBaquiano" (baquiano = the guide who knows every trail).
- References: SpaceX / mission UI (telemetry readouts, thin rules, technical labels). Baseline being replaced: the
  current navy page with Red Hat type.
- Density: airy, editorial pace: one idea per screen, diagrams given room

## Content (fixed, from the current page)
- Language: English. Voice: plain, confident, technical, no hype.
- Real data: SQLDelight (last 100 human PRs), 98.3% Pass@1, 474/474 quotes verbatim, 6/6 traps honest, ~$0.06/answer,
  ingest $12, private app 92.1%. Real answer: "Why does the compiler still expand SELECT *…" citing PR #5813.

## Screen inventory (sections of one page)
| Section | Primary question it answers | Content |
|---|---|---|
| Hero | What is this and is it real? | **animated system map** first (live diagram), with headline, the cited example answer and key figures next to it; GitHub link |
| One question (2nd) | What happens when I ask? | the existing swim-lane sequence diagram + 11-step list with payloads, restyled |
| Ingest | How is knowledge built? | pipeline diagram: extract → chunk → enrich → index → Postgres → mirrors |
| Where data lives | Where is everything stored? | Postgres / Qdrant / Elasticsearch cards with sample records |
| Results | Does it work? | Pass@1 bars per stage + caveat |
| Design decisions | Why should I trust the answers? | six decision cards |
| Run it yourself | How do I try it? | commands + GitHub link |
| Footer | Who made it? | credit, stack |

## Key flows to make clickable
- section nav, GitHub link, citation chips in the example answer → PR links

## Motion
- Subtle and purposeful: slow ambient background, data pulses along the diagrams, the example answer types in
  once; everything off under prefers-reduced-motion.

## Decisions log
- 2026-12-30 · drop the "Two flows" section; "path of one question" goes second, right after the hero · Ren
- 2026-12-30 · deliverable = the real site/index.html built from tokens.json (no design viewer) · plan approved
- 2026-12-30 · direction A Telemetry chosen · Ren
- 2026-12-30 · brief approved · Ren
- 2026-12-30 · hero leads with an animated system map · Ren
- 2026-12-30 · redesign the landing with a futuristic AI look via /ren-design · Ren's request before publishing

## Options history
- Round 1: A Telemetry (cool graphite + cyan, Barlow Semi Condensed / JetBrains Mono, 2–4px), B Flight Deck (warm graphite + amber, IBM Plex Mono-led, square, grid), C Holo (deep space + ice mint, Geist, soft radii, holographic hairline) → **A Telemetry chosen** (Ren): the closest fit to the SpaceX / mission-UI reference
- Note for phase 3: the horizontal system map is unreadable at phone width; phones get a vertical map variant.

## Build
- Source: docs/design/src/gen_landing.py → landing.html (+ landing.css), built with the ren-design build into site/index.html.
- Verified: build (AA contrast, no hard-coded colors), desktop 1440 and a true 375px phone (iframe; headless Chrome cannot go below 500px).

## Open questions
