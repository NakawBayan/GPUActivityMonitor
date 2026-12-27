# Third-party notices

GPU Activity Monitor's own source is licensed under MITNC 1.1. The licenses below apply independently to the respective third-party components; the project's license does not replace or restrict their own terms.

The reference Windows build uses Python 3.14.4 (64-bit), Pillow 12.2.0, pystray 0.19.5, six 1.17.0, PyInstaller 6.22.3, and Inno Setup 6.7.3. See `requirements.txt` and `requirements-build.txt` for the pinned Python dependencies and build tools.

- **pystray** — Copyright © Moses Palmér and contributors. LGPL-3.0-or-later; its accompanying LGPL and GPL texts are in `third_party_licenses/pystray-LGPL-3.txt` and `third_party_licenses/pystray-GPL-3.txt`. Source: https://github.com/moses-palmer/pystray and https://pypi.org/project/pystray/0.19.5/. The app's source and build instructions allow a recipient to rebuild against a modified pystray.
- **Pillow** — PIL/Pillow contributors, MIT-CMU/HPND. `third_party_licenses/Pillow-and-bundled-libraries.txt` contains the Pillow wheel's license and bundled-library notices, including FreeType, libjpeg-turbo, libpng, libwebp, OpenJPEG, libtiff, libavif, LittleCMS, and zlib-ng. Source: https://github.com/python-pillow/Pillow.
- Portions of this software are copyright © 2026 The FreeType Project (https://freetype.org). All rights reserved.
- **six** — Copyright © Benjamin Peterson. MIT. See `third_party_licenses/six-MIT.txt`. Source: https://github.com/benjaminp/six.
- **Python and Tcl/Tk** — Python Software Foundation and other contributors. See `third_party_licenses/Python.txt`, `Python-third-party-licenses.html`, and `Tcl-Tk.txt` for Python, Tcl/Tk, and Python's included third-party notices, including OpenSSL, expat, libffi and zlib. Source: https://www.python.org/ and https://www.tcl-lang.org/.
- **PyInstaller** — GPL-2.0-or-later with a special exception for distributed applications; some files are Apache-2.0. See `third_party_licenses/PyInstaller.txt`. Source: https://pyinstaller.org/.
- **Inno Setup** — Copyright © Jordan Russell and Martijn Laan. See `third_party_licenses/Inno-Setup.txt`. Source: https://jrsoftware.org/isinfo.php.

The installer and executable were built from public upstream packages in a clean virtual environment. Recheck all included components and their licenses when changing dependencies, Python, the packager, or the installer compiler. The notices and rebuild path are a starting point for the LGPL and other distribution obligations, not a legal opinion about compliance of a particular binary distribution.
