# Building the Windows exe

The result is **one file**, `Calixto-SOM-Testing-Suite-v<version>.exe`.
Python, Qt, pyserial, openpyxl, every board package and all images are
built into it. The test PC doesn't need Python.

The exe and the Linux app (`run.sh`) are built from the same code and
share the same version number (`app/version.py`). A v1.3.0 exe and the
v1.3.0 Linux app are the same release.

Boards are built into the exe. Adding or changing a board (in
`Boards/models/`) means building a new exe.

---

## One-time setup on the Windows PC

1. **Install Python 3.12 (64-bit)** from <https://www.python.org/downloads/windows/>.
   - On the first installer screen, tick **"Add python.exe to PATH"**.
   - Python 3.10 – 3.13 also work. Don't use 32-bit Python.
2. **Install Git** from <https://git-scm.com/download/win> (default options),
   or download the repo as a ZIP from GitHub instead.
3. **Get the code** (Command Prompt):
   ```bat
   cd %USERPROFILE%\Documents
   git clone https://github.com/anandhus-calixto/Calixto-SOM-Testing-Suite.git
   cd Calixto-SOM-Testing-Suite
   ```

## Build (every release)

1. Get the latest code and switch to the branch or tag you want to build:
   ```bat
   cd %USERPROFILE%\Documents\Calixto-SOM-Testing-Suite
   git pull
   git checkout <branch-or-tag>
   ```
2. **Double-click `build_windows.bat`**, or run it from the Command Prompt:
   ```bat
   build_windows.bat
   ```
   It will:
   - create a separate Python environment in `.venv-build\` (first time
     only; it doesn't affect other Python projects)
   - install the packages from `requirements.txt` and
     `requirements-build.txt`
   - run PyInstaller with `Calixto-SOM-Testing-Suite.spec`
   - copy the result to a file name with the version in it

   The first build takes about 5–10 minutes (downloads); later builds take
   about 2–3 minutes.
3. When you see **BUILD OK**, the exe is in `dist\`:
   ```
   dist\Calixto-SOM-Testing-Suite-v1.3.0.exe   <- give this one out
   dist\Calixto-SOM-Testing-Suite.exe          <- same file, without version
   ```
   `build\`, `dist\` and `.venv-build\` are in `.gitignore`. They are
   never committed.

## Check the exe before giving it out

1. Right-click the exe > **Properties** > **Details**: *File version* and
   *Product version* must match `app/version.py`.
2. Run it:
   - The window title shows `... v1.3.0`.
   - All boards are listed, with their photos.
3. Open a board and connect to its console:
   - The COM port list shows the board's console (e.g. `COM5`) and the
     CAN / RS485 adapters.
   - On a board, **Run All Tests** passes.
4. **Export Results** as `.xlsx`: the file opens in Excel, with PASS cells
   green and FAIL cells red.

## Release checklist

1. Change `APP_VERSION` in `app/version.py`. See *How the version number
   works* in `CHANGELOG.md`.
2. Add the entry at the top of `CHANGELOG.md`.
3. Commit and push. Optionally tag it: `git tag v1.3.0 && git push --tags`.
4. Build on Windows (above), check the exe, give out
   `Calixto-SOM-Testing-Suite-v<version>.exe`.
5. Install or update it on the test PCs: see `INSTALL_WINDOWS.md`.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Python not found` | Install Python (setup step 1) with "Add python.exe to PATH" ticked, then open a **new** Command Prompt. |
| Windows SmartScreen: "Windows protected your PC" | The exe isn't code-signed. Click **More info** > **Run anyway**. It only asks the first time on each PC. |
| Antivirus deletes or blocks the exe | A known false positive with PyInstaller one-file exes. Add an exception for the exe or the `dist\` folder. Code-signing the exe stops it for good. |
| The exe takes a few seconds to open | Normal for a one-file exe: it unpacks itself to a temporary folder on every start. |
| No COM ports listed | Install the USB-serial drivers on Windows: CP210x (Silicon Labs) for the console, FTDI for the RS485 adapter, CH340 for the USB-CAN adapter. Check them in Device Manager > Ports (COM & LPT). |
| Build fails on `pip install` | Check the internet connection / proxy, then delete `.venv-build\` and run `build_windows.bat` again. |
| Strange errors after updating Python | Delete `.venv-build\`, `build\` and `dist\`, then build again. |
| Need to see a crash message | Build once with `console=True` in `Calixto-SOM-Testing-Suite.spec`. The exe then opens a console window that shows any Python errors. Set it back to `False` for releases. |

## Files involved

| File | Purpose |
|---|---|
| `build_windows.bat` | One-click Windows build |
| `Calixto-SOM-Testing-Suite.spec` | PyInstaller settings: one file, no console, icon, Windows version info, bundled boards and images (`*_original.*` photos are skipped) |
| `requirements.txt` | Packages the app needs (PySide6, pyserial, openpyxl) |
| `requirements-build.txt` | Packages only the build needs (PyInstaller) |
| `app/assets/calixto.ico` | Exe and window icon |
| `.gitattributes` | Keeps Windows line endings in `.bat` files, which `cmd` needs |
