# Frontend assets

| File | Used for | Status |
|---|---|---|
| `logo_wordmark.svg` | Navigation bar logo (icon + name) | Included |
| `logo.svg` | Logo icon | Included |
| `favicon.png` | Browser tab icon | Included |
| `logo.png` | Optional custom logo. If present, it replaces the wordmark in the navigation bar | Optional |
| `hero.svg` | Home page hero illustration | Included |
| `icons/*.svg` | Section, workflow, report and contact icons | Included |
| `demo.mp4` | Demo page video | **Add this file.** A placeholder is shown until it exists |

The demo video path can also be changed with the environment variable
`HEALTHASSIST_DEMO_VIDEO`.

Icons expected in `icons/`: `patient`, `laboratory`, `evidence`, `safety`,
`integration`, `report`, `recommendation`, `agents`, `email`, `video`,
`local`, `alert`, `info`, `check`. A missing icon is rendered as a neutral
gray placeholder (no emoji or text glyphs are used as substitutes).
