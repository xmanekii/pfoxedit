# Installation and usage (Arch Linux, Debian, Windows)

pfoxedit v1.0.0 runs directly from source. Setup uses a Python **virtual environment** in the extracted project directory, with dependencies installed from the existing `requirements.txt`.

You need **Python 3.11 or newer** and your own **headerless 256 KiB Psycho Fox ROM** (`.sms` or `.bin`). The ROM is not included.

Keep the extracted `pfoxedit` directory after setup: it contains both the application and its virtual environment.

## Arch Linux

Install system prerequisites:

```sh
sudo pacman -Syu python python-pip
```

Extract the release archive and open a terminal inside the resulting `pfoxedit` directory (containing `pfoxedit.py` and `requirements.txt`). Then:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python pfoxedit.py
```

## Debian

Install the prerequisites:

```sh
sudo apt update
sudo apt install python3 python3-venv python3-pip libxcb-cursor0
```

The Qt/XCB platform plugin required `libxcb-cursor0` during testing on Debian with XFCE. Make sure `python3 --version` reports **3.11 or newer**; older Debian releases may require a newer supported Python installation.

Extract the release archive, open a terminal inside `pfoxedit`, then run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python pfoxedit.py
```

### Launch without keeping a terminal open (Arch or Debian)

After confirming that pfoxedit works normally, run from the project directory:

```sh
nohup .venv/bin/python pfoxedit.py > pfoxedit.log 2>&1 < /dev/null &
```

## Windows

Install **Python 3.11 or newer** from [python.org](https://www.python.org/downloads/windows/) if necessary. Open **Command Prompt** (`cmd.exe`) and check:

```cmd
py --version
```

Extract the release archive into a folder you intend to keep. Open Command Prompt **inside the `pfoxedit` folder**, then create its virtual environment and install dependencies:

```cmd
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Launch the application:

```cmd
.venv\Scripts\python.exe pfoxedit.py
```

If `py` is not available but `python` is, use `python -m venv .venv` for the first command.

### Launch without a console window (Windows)

Once the application launches successfully, use Windows' windowed Python executable:

```cmd
start "" ".venv\Scripts\pythonw.exe" "pfoxedit.py"
```

Alternatively, create a normal desktop shortcut whose **Target** contains the absolute paths to `.venv\Scripts\pythonw.exe` and `pfoxedit.py`, and whose **Start in** directory is the `pfoxedit` folder. You can select `assets\pfoxedit.ico` as its icon.

`pythonw.exe` hides console output. If the program fails to start, use `python.exe` in Command Prompt so you can read the error messages.

## Troubleshooting

- **Python not found or too old:** install Python 3.11 or newer and verify the version before creating `.venv`.
- **`venv`/`ensurepip` unavailable on Debian:** install `python3-venv`, remove any incomplete `.venv` directory, and try again.
- **Qt cannot load `libxcb-cursor.so.0` on Debian:** install `libxcb-cursor0` and retry.
- **Qt display or XCB plugin error:** check that you are in a working graphical desktop session and that required system graphics libraries are installed.
- **Windows window does not appear with `pythonw.exe`:** launch with `.venv\Scripts\python.exe pfoxedit.py` to see the error in Command Prompt.

The application does **not** download or provide the game ROM.

## Open a ROM directly

To skip the initial file picker, pass the ROM filename as the first positional
argument after `pfoxedit.py` (there is no `--rom` option):

```sh
.venv/bin/python pfoxedit.py "/path/to/Psycho Fox.sms"
```

On Windows, the equivalent is:

```cmd
.venv\Scripts\python.exe pfoxedit.py "C:\Games\Psycho Fox.sms"
```
