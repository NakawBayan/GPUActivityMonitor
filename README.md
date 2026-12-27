# GPU Activity Monitor

A Windows desktop overlay for NVIDIA GPU activity and optional Ollama model information.

> **Beta release:** This is my first project shared on GitHub. It works on my
> laptop, but your setup may be different. If you find a problem or have a
> suggestion, please open an issue. Thanks for your patience and for trying it!

## Features

- GPU utilization, VRAM, temperature, power and clock readings from `nvidia-smi`.
- Optional Ollama model and GPU process lists, with per-process dedicated VRAM where Windows provides it, plus warning indicators.
- Frameless, always-on-top HUD with mini mode, resize controls and optional system tray and taskbar entries.
- The taskbar and system tray icons share the same status colors: green for lower usage, yellow for elevated usage or an unavailable GPU, and red for high usage or a warning.
- Starts near the bottom-right of the primary display's available work area.
- Hardware and Ollama queries run in the background. GPU readings update independently of optional Ollama and process checks. The HUD opens with a waiting status and remains usable while the services start. If GPU data is unavailable, the HUD clears its readings and retries automatically.
- The expanded view reports loaded Ollama models and GPU processes separately. On Windows, process memory comes from the operating system's GPU Process Memory counters for the selected NVIDIA adapter. If Windows counters are unavailable, the HUD falls back to NVIDIA's compute-process information and labels missing values as unavailable.
- Per-process dedicated VRAM values can include allocations shared between processes, so adding the rows can exceed the total VRAM in use. Windows may withhold process names or counter data, and the HUD does not guess when it cannot identify the selected adapter.

## Screenshots

### Mini mode

![GPU Activity Monitor in compact mini mode](Mini%20mode%20-%20compact.png)

### Mini mode on hover

![GPU Activity Monitor mini mode with window controls visible](Mini%20mode%20-%20hover%20state.png)

### Expanded mode - Toggle to mini mode with the minimize button.

![GPU Activity Monitor showing GPU usage, VRAM, and active processes](Expanded%20mode.png)

## Requirements

- Windows, an NVIDIA GPU and a working NVIDIA driver providing `nvidia-smi` on `PATH`.
- Ollama is optional; its `ollama` command must be on `PATH` to show model information. An unavailable Ollama server does not prevent the HUD from opening. The HUD honors `OLLAMA_HOST`; if it is the wildcard listening address `0.0.0.0` or `[::]`, only the HUD's client connection is redirected to the matching loopback address, keeping the configured port. Remote hosts are left unchanged. Restart the HUD after changing its environment.
- Python, Pillow and pystray are required only to run from source or build the EXE.

## Install and automatic startup

Run the installer and optionally select **Launch automatically when I sign in to Windows**. This creates a shortcut in the current user's Startup folder: the HUD appears after that user signs in, not at power-on before sign-in. No administrator access or fixed startup delay is required. The installer also offers optional Start Menu, desktop, tray and taskbar settings.

During an update, the installer keeps the existing bundled Visual C++ runtime DLLs if their contents already match the new build. If a runtime really has changed and another program is using it, Windows may still ask for that program to be closed before the update can finish. Save work before closing any application. For unattended installs, use `/NOCLOSEAPPLICATIONS` if you do not want Setup to close applications automatically.

To inspect or remove the startup shortcut later, press Win+R, enter `shell:startup`, and find **GPU Activity Monitor**. If you rerun the installer with startup unchecked, check this folder for an existing shortcut from an earlier installation and remove it if needed. The uninstaller removes shortcuts it installed.

### Launch options

| Option | Effect |
| --- | --- |
| `--no-tray` | Hide the system tray icon. |
| `--no-taskbar` | Hide the taskbar and Alt+Tab entry. |

The installer saves the selected options in its shortcuts. To change one later, open the shortcut's Properties and add or remove the option from the Target field, after the quoted EXE path.

## Run from source

In PowerShell, from this project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gpu_hud.py
```

## Build the executable and installer

Install 64-bit Python 3.14 and [Inno Setup 6](https://jrsoftware.org/isinfo.php), then run these commands from the project directory. The reference build uses Python 3.14.4 and Inno Setup 6.7.3. Install the pinned build dependencies into the virtual environment created above:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm "GPU Activity Monitor.spec"
.\prepare_setup.ps1
```

Confirm `dist\GPU Activity Monitor\GPU Activity Monitor.exe` and its `_internal` folder were rebuilt, then open `installer.iss` in Inno Setup and choose **Build > Compile**. Keep the executable and `_internal` folder together. The resulting installer is `installer_out\GPUActivityMonitor_Setup.exe`. The installer packages the existing folder in `dist` and does not compile the Python source itself. Run `prepare_setup.ps1` again whenever `LICENSE` or `EULA.txt` changes; it assembles the installer license page with the complete project license.

The installed app uses a folder-based PyInstaller build. It does not unpack the app into a new `_MEI` temporary folder on each launch, avoiding the associated cleanup warning on exit.

## Startup verification

Install the newly built installer with the startup option selected. Restart Windows and sign in: the HUD should appear promptly and remain responsive while readings load. Also test a manual launch, an unavailable Ollama server, and an inactive or unavailable NVIDIA GPU. GPU readings should return when the GPU becomes available. Check different display scaling and taskbar positions if your audience uses them.

## License

The project's own code and documentation are licensed under [MITNC 1.1](LICENSE), a source-available license with exclusions; it is not the standard MIT license or an OSI-approved open-source license. `EULA.txt` is a short introduction, not a replacement for the complete license. Third-party components retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and `third_party_licenses/`.
