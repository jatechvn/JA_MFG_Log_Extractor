# Web UI Components (`web/src/ui/`)

[Project map](../../../docs/AI_CONTEXT.md) · [Feature map](../../../docs/FEATURE_MAP.md)

| Component | Responsibility |
| --- | --- |
| `HeaderBar.tsx` | Sticky header with sliding pill tabs, `Ctrl+K` button, Lite/Smooth perf toggle, VI/EN/ZH switch, Light/Dark theme, Settings trigger |
| `StationMapGrid.tsx` | Clickable 3-Line CTP station map grid |
| `RemoteTab.tsx` | Station IP/SN search, smart filter toggles, SSE download/extract progress, result links |
| `FleetTab.tsx` | Multi-station fleet scan (`all`, `line1..3`, range), KPI summary, hit selection, extract/download |
| `LocalBatchTab.tsx` | Single unit, batch folder & CSV extraction with preview, SSE progress, inline golden diff |
| `ReportsTab.tsx` | Split-pane `reports/` browser, monospace viewer with filter/copy/Explorer/SHA-256, integrated Golden Sample Diff |
| `CycleTimeTab.tsx` | Cycle-Time runner, KPI cards (`Total`/`PASS`/`FAIL`/`Max`/`Avg`), sortable results table, CSV path |
| `SettingsModal.tsx` | Masked `config.json` editor (blank password preserves saved value), recent history quick-fill, searchable PN catalog |
| `CommandPaletteModal.tsx` | `Ctrl+K` quick actions overlay |
| `Icons.tsx` | Inline SVG icon primitives (zero icon-library dependency) |
