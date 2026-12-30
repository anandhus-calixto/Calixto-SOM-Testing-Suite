# Installing on a Windows test PC

The app is **one file**, `Calixto-SOM-Testing-Suite-v<version>.exe`
(how to build it: `BUILD.md`). It needs no installer and no Python.
"Installing" means copying the exe to a fixed folder, adding a shortcut,
and installing the USB-serial drivers.

Works on Windows 10 and 11, 64-bit.

---

## 1. Install the USB-serial drivers (once per PC)

The PC talks to the board and the adapters through USB-serial chips. Each
needs a driver. Windows Update sometimes installs them by itself, but
install them manually to be sure.

| Device | Chip | Driver |
|---|---|---|
| Board debug console | CP2102 (Silicon Labs) | "CP210x Universal Windows Driver" from <https://www.silabs.com/developers/usb-to-uart-bridge-vcp-drivers> |
| RS485 adapter | FT230X (FTDI) | "VCP drivers", Windows x64 setup executable, from <https://ftdichip.com/drivers/vcp-drivers/> |
| USB-CAN adapter | CH340 (WCH) | "CH341SER.EXE" from <https://www.wch-ic.com/downloads/CH341SER_EXE.html> |

To install the CP210x driver from its zip: unzip it, right-click
`silabser.inf` > **Install**.

**Check the drivers:**
1. Plug in the board console, the RS485 adapter and the USB-CAN adapter.
2. Open **Device Manager** (right-click Start > Device Manager) >
   **Ports (COM & LPT)**. You should see one entry per device, for example:
   ```
   Silicon Labs CP210x USB to UART Bridge (COM5)   <- board console
   USB Serial Port (COM7)                          <- FTDI RS485 adapter
   USB-SERIAL CH340 (COM9)                         <- USB-CAN adapter
   ```
3. Note which COM number is which. A device keeps its COM number on that
   USB port, but may get a different number on another USB port.

A yellow "!" on a device, or a device listed under **Other devices**,
means its driver is missing.

## 2. Copy the exe to a fixed folder

1. Create the folder `C:\Calixto\SOM-Testing-Suite\`.
2. Copy `Calixto-SOM-Testing-Suite-v1.3.0.exe` into it.

Don't run it from the Downloads folder or a USB stick. Shortcuts break
when the file moves, and Windows warns more about files from there.

(`C:\Program Files\Calixto\` also works, but needs administrator rights
to copy files in.)

## 3. First start (SmartScreen)

1. Double-click the exe.
2. The exe isn't code-signed, so Windows may show **"Windows protected
   your PC"**. Click **More info** > **Run anyway**. Windows only asks once
   per exe file on this PC.
3. If the antivirus blocks or deletes it, that's a known false positive
   with PyInstaller one-file exes. In Windows Security: **Virus & threat
   protection** > **Protection history** > allow the item. Then add an
   exclusion for `C:\Calixto\SOM-Testing-Suite\` (**Virus & threat
   protection settings** > **Exclusions**).

The exe takes a few seconds to open each time. That's normal: it unpacks
itself to a temporary folder on every start.

## 4. Desktop and Start-menu shortcut

1. Right-click the exe > **Show more options** (Windows 11) > **Create
   shortcut**.
2. Rename the shortcut to `Calixto SOM Testing Suite`.
3. Move it to the desktop. For the Start menu, copy it to
   `%APPDATA%\Microsoft\Windows\Start Menu\Programs\`. Paste that path
   into the Explorer address bar to open the folder.
4. Optional: right-click the shortcut > **Pin to taskbar**.

The shortcut uses the Calixto icon.

## 5. Check the installation

1. Start the app from the shortcut. The window title shows the version,
   e.g. `Calixto Systems Embedded Testing Suite v1.3.0`.
2. Open the board, e.g. **AM64X-OPTIMA**, and click **OK** on the
   checklist.
3. In **Connections**, choose:
   - the console COM port (CP210x), at baud 115200 > **Connect**. The
     boot log or login prompt appears in the console.
   - the **RS485** port (FTDI) and the **CAN** port (CH340).
4. Click **Run All Tests**. All tests pass on a good board.
5. **Export Results** as `.xlsx`. The file opens in Excel, with PASS cells
   green and FAIL cells red.

---

## Updating to a new version

1. Close the app.
2. Copy the new exe, e.g. `Calixto-SOM-Testing-Suite-v1.3.0.exe`, into
   `C:\Calixto\SOM-Testing-Suite\`.
3. Update the shortcut: right-click > **Properties** > change
   **Target** to the new file name > **OK**. Or delete the shortcut and
   make a new one (step 4).
4. Start the app and check the version in the title bar.
5. Keep the previous exe for a while in case you need to go back. Delete
   older ones.

The app keeps no settings or data of its own on the PC. Reports are saved
wherever you choose, so updating loses nothing.

To skip step 3 on every update, copy the new exe over a fixed name,
`Calixto-SOM-Testing-Suite.exe` (without the version), and point the
shortcut at that file. The title bar still shows which version is
running.

## Uninstalling

Delete `C:\Calixto\SOM-Testing-Suite\` and the shortcuts. Nothing else is
installed. The drivers can stay, or be removed in **Settings** > **Apps**.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| No COM ports in the app | Check Device Manager (step 1). Re-plug the USB cable, try another USB port, reinstall the driver. |
| A COM port is listed but **Connect** fails ("Access is denied") | Another program has the port open (PuTTY, Tera Term, Arduino IDE, another copy of this app). Close it. |
| Console shows nothing after Connect | Wrong COM port (try the other CP210x/FTDI port) or wrong baud rate (115200). Press Enter in the console. Check that the board is powered. |
| CAN test: "Could not configure USB-CAN adapter" | Wrong port chosen as CAN, or the CH340 driver is missing. |
| RS485 test fails both ways | Wrong port chosen as RS485, or the A/B wires are swapped. |
| Excel export saves `.csv` instead of `.xlsx` | Shouldn't happen with the exe (openpyxl is built in). Rebuild with the current `requirements.txt`. |
| App doesn't open at all | Check Windows Security > Protection history (antivirus). For error details, build a test exe with `console=True` (see `BUILD.md` > Troubleshooting). |
| Windows asks "Run anyway" again after an update | Expected. Each new exe file is new to SmartScreen. |
