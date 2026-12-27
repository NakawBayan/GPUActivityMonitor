# GPU Activity Monitor — Version History

## 0.69 — Matching icons and release preparation

- Match the taskbar and system tray status colors.
- Avoid replacing identical Visual C++ runtime DLLs during an upgrade, so a running model using those files is not needlessly interrupted.
- Show per-process dedicated VRAM from Windows GPU memory counters for the selected NVIDIA adapter, including processes not listed by the NVIDIA compute query.
- Restore the author's installer introduction before the complete MITNC license.
- Use a folder-based executable to avoid per-launch `_MEI` extraction and its cleanup warning.
- Fix Ollama model discovery when `OLLAMA_HOST` is a wildcard listening address. The HUD maps it to loopback only for its own client request.
- Collect Ollama models independently of NVIDIA process and GPU statistics queries, and show separate source statuses in the expanded view.
- Add the MITNC 1.1 license, third-party notices, and release/build documentation.

## 0.68 — Reliable startup and GPU updates

- Show and position the HUD before starting hardware checks, keeping its window responsive during sign-in.
- Run GPU and optional Ollama/process checks on separate background workers so a stalled optional check cannot hold up GPU readings.
- Retry unavailable GPU readings and clear stale values; use the primary display's work area for initial placement.
- Clarify the installer's sign-in startup option and update the README with build, install, and verification instructions.

## 0.65 — Optional minimal mode and installer preparation

- Add `--no-tray` and `--no-taskbar` launch options.
- Build the standalone executable and Inno Setup installer with optional shortcuts and appearance settings.
- Add a per-user installation, license notice, and README.

## 0.6 — System tray, Alt+Tab support, and standalone executable

- Add a color-coded system tray icon and a menu for common actions.
- Add taskbar and Alt+Tab support for the frameless window.
- Bundle the app as a standalone executable with PyInstaller.

## 0.5 — Hover behavior, transparent header, and GPU naming

- Stabilize the hover header and make its reserved slot transparent.
- Detect the NVIDIA GPU name automatically and handle an inactive GPU.

## 0.4 — Default placement, mini mode, and pin

- Place the HUD near the lower-right corner by default.
- Add the mini bar, auto-hidden header, and always-on-top control.

## 0.3 — Compact layout

- Put status beside GPU utilization and make the model/process list collapsible.

## 0.2 — Frameless interface and scrollable list

- Add a frameless dark interface, custom window controls, resize grip, and scrollable process list.
- Add error logging for silent launches.

## 0.1 — Initial prototype

- Add GPU utilization, VRAM, temperature, power, and clock monitoring with warning indicators.
- Add Ollama model and NVIDIA compute-process listings.
