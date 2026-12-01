# Design: KnowFlow AI

The locked system. Every Hallmark run reads this first and pages share it. Change it on purpose; the file is the rule.

## System
- Genre: modern-minimal
- Shape of the first page: app screen (`--scope app`)
- Theme: Dose (`dose: white`, dealt 1/3) hybridized with dual-pane side-by-side reader
- Axes: light/grotesk-sans/chromatic-green · posture: committed
- Workspace Shell: outer `--color-paper` canvas with `12px` (`--shell-gap`) frame padding hosting a `16px`-rounded (`--radius-shell`) deep pine-ink inset floating 5-module sidebar (`--rail-w: 236px`, collapsed `--rail-collapsed-w: 68px`; snap via CSS Grid column tracks, never animate `width`) beside a `16px`-rounded `--color-sheet` workspace container.
- Reader Workbench: clean dual-pane split (`--reader-split: minmax(0, 1.2fr) minmax(0, 1fr)`, ~55% left **Document Reader（文档阅读器）** with page stepper, zoom and collapse controls unified in its top toolbar, no separate page-thumbnail rail; ~45% right **Conversation（对话）** / **Document Summary（文档总结）** panel). Floating dark selection toolbar (`--color-rail` + `--shadow-float`) anchors to `Range.getBoundingClientRect()`.

## Tokens
`tokens.css` is the source of truth. The roles:
```css
:root {
  --color-paper: oklch(97.6% 0.011 88);  --color-sheet: oklch(99.4% 0.006 88);
  --color-paper-2: oklch(95.4% 0.016 145);  --color-paper-3: oklch(92.2% 0.028 155);
  --color-ink: oklch(21% 0.025 170);  --color-ink-2: oklch(32% 0.02 170);  --color-muted: oklch(48% 0.022 165);
  --color-rule: oklch(86.5% 0.02 145);  --color-rule-strong: oklch(76% 0.025 150);
  --color-accent: oklch(48% 0.125 160);  --color-accent-deep: oklch(41% 0.11 162);
  --color-accent-soft: oklch(90% 0.06 160);  --color-accent-ink: oklch(99% 0.006 160);  --color-focus: oklch(45% 0.14 160);
  --color-rail: oklch(19% 0.024 168);  --color-rail-2: oklch(25% 0.028 166);
  --color-rail-ink: oklch(95% 0.01 155);  --color-rail-muted: oklch(72% 0.02 162);  --color-rail-active: oklch(31% 0.048 162);
  --font-display: "Schibsted Grotesk", "PingFang SC", "Microsoft YaHei", ui-sans-serif, system-ui, sans-serif;
  --font-body: "Instrument Sans", "PingFang SC", "Microsoft YaHei", ui-sans-serif, system-ui, sans-serif;
  --font-outlier: "DM Mono", "Cascadia Mono", "Consolas", ui-monospace, monospace;
  --radius-shell: 16px;  --radius-card: 14px;  --radius-input: 10px;  --radius-pill: 999px;
  --rule-hair: 1px;  --shadow-card: 0 1px 2px oklch(24% 0.02 165 / 0.06);
}
```
The spacing scale, the type scale, semantic status colours (`--color-ready`, `--color-processing`, `--color-failed`), easings and durations live in `tokens.css`. Never nest bordered/shadowed cards (Hallmark Gate 4): inside `--color-sheet`, group sections using `--color-paper` / `--color-paper-2` flat wells or `1px` `--color-rule` hairlines. Labels, tags, table heads and nav items use `--font-body` in normal/sentence case with zero tracking; `--font-outlier` (`tabular-nums`) is reserved for counts, page numbers, durations, scores and code.

## Controls
- Primary: `--color-accent` fill (`--color-accent-ink` text, hover `--color-accent-deep`) · `--radius-input` (`10px`) · `--control-h` (`38px`, compact toolbar controls `32px`), one filled primary per view.
- Secondary: `1px` `--color-rule-strong` outline on `--color-paper` / `--color-sheet` (hover `--color-paper-2`) or underlined text action · same radius and height; inputs share height and `1px` `--color-muted` border with instant `2px` `--color-focus` outline.

## Motion
- Character: calm; state feedback only (`--dur-micro` `120ms` press/colour, `--dur-short` `220ms` hover/popover) on `transform` and `opacity`; no load reveals on app screens; under `prefers-reduced-motion: reduce` all transitions collapse immediately.

## Exports
Root `tokens.css` in this repository. During CRA 5 (`react-scripts@5.0.1`) frontend implementation, mirror `tokens.css` to `frontend/src/tokens.css` to satisfy Webpack `ModuleScopePlugin` (`src/` import boundary), plus Linear SVG icons (`1.75px` stroke, `lucide-react` compatible) and custom SVG rings (`Knowledge Health` donut).
