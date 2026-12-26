# Studio UI rules

Sources: Apple HIG (sidebars, toolbars, split views, settings), openai/plugins `build-macos-apps` skills
(liquid-glass, swiftui-patterns), rshankras/claude-code-apple-skills `liquid-glass`, and the local
`ui-ux-pro-max` and `frontend-design` skills. Read as reference only; nothing was installed.

- **Native first.** System sidebar, toolbar, grouped forms, sheets. No custom backgrounds behind them.
  The user's accent colour is the app's accent. Must work in light and dark.
- **One signature element: the pipeline strip** (`PipelineStrip`). One segment per step, like clips on an editing
  timeline. Use it wherever a run appears, never a plain percentage bar for a whole run.
- **Colour means state only**: green done, accent running, orange needs the user or waits, red failed.
  Colour sits on the icon; the words stay in the primary text colour. Never colour alone.
- **What needs the user comes first**: Dashboard, the run list and `StepFocus` all use the same order.
- **Actions**: page actions in the toolbar with a tooltip, one prominent button per area, confirm before stopping work.
  Shortcuts: ⌘1–9 pages, ⌘N new run, ⌘T terminal, ⌘S save, ⌘↩ approve, ⌘R reload, ⌘, settings.
- **Settings save when changed.** Editing in a narrower scope creates the override; the arrow removes it.
  Every config key needs a title and help text in `ConfigCatalog` (a test fails otherwise); its order is the display order.
- **Words**: sentence case, plain verbs, step ids through `Naming.humanize`. Errors say what to fix, next to the field.
- **Empty states** say what the page is for and offer the next action.
- **Motion** only for live work, and off with Reduce Motion.

Testing without touching real data: see `LiveEngineTests.swift` for the throwaway engine, and launch with
`open -n --env SMA_ENGINE_URL=http://127.0.0.1:8799 --env SMA_TOKEN=t build/Studio.app`.
