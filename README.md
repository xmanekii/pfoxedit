# pfoxedit

**pfoxedit** is a graphical level editor for **Psycho Fox** on the Sega Master System, using Python and PyQt6.

It lets you edit stages and the game's shared terrain structures, place objects, adjust void destination rules, and export an edited ROM or a full-resolution level image.

**Tutorial:** [manekii.net/psychofox](https://manekii.net/psychofox)

**Installation:** [INSTALL.md](INSTALL.md)

<img src="assets/pfoxedit1.png" alt="Level editor" width="600">
<img src="assets/pfoxedit2.png" alt="Structure editor" width="600">

## Getting started

You will need:

- **Python 3.11 or newer**, with a working graphical desktop.
- **PyQt6 and Pillow**, installed from `requirements.txt` into a Python virtual environment.
- Your own **headerless 256 KiB Psycho Fox ROM** (`.sms` or `.bin`).

**See [INSTALL.md](INSTALL.md) for manual setup instructions for Arch Linux, Debian, and Windows**.

Once the dependencies are installed, launch `pfoxedit.py` from the extracted source directory. A file picker opens if you do not specify a ROM. Alternatively, provide the ROM path as the first argument:

```sh
python pfoxedit.py "/path/to/Psycho Fox.sms"
```

Use the virtual environment's Python executable instead of `python` if you haven't activated the environment (as shown in `INSTALL.md`).

## Features

- **Level editing:** paint screens into stage layouts, place supported enemies and event objects, change egg contents, edit Fox's starting Y band, and edit existing warp exits.
- **Structure editing:** browse and paint the shared Screens, Halfscreens, Quarterscreens, Strips, Metatiles and 8×8 tiles belonging to the game's three terrain banks. Editing a shared definition changes every occurrence of it in that bank.
- **Navigation and previews:** structure history with Back/Forward, selectable tilesheets and ROM-derived pixel-art previews.
- **Levels screen palette:** resize the Screens section by dragging its divider, zoom its thumbnails independently, or double-click a screen thumbnail to edit its definition in Structures. Screen palette size and zoom are remembered across launches. The starting thumbnail zoom is 160%; Structures definition thumbnails start at 140% (100% for Metatiles/VDP tiles), while the child palette defaults to 100% when displaying Metatiles or VDP tiles.
- **Preferences → Appearance:** show/hide screen boundaries, event artwork and trigger lines, or display egg-content guide lines only for aligned eggs. These display options are saved and do not affect screenshot exports.
- **Void destination rules:** edit the global thresholds and destination offset.
- **Export:** save edited ROMs or generate pixel-accurate PNG images of entire levels. The optional `void` sprite recipe draws open voids only for exactly two adjacent `$19` metatiles, with a single purple outline around each valid pair; until populated, PNGs retain the terrain. Event piston pairs are rendered in both Levels and PNG exports at their known offsets.

### Main controls

| Action | Control |
| --- | --- |
| Switch to Levels | **Alt+A** |
| Switch to Structures | **Alt+S** |
| Paint a selected screen in Levels | **Ctrl+click** a level position |
| Paint a selected child in Structures | **Ctrl+click** a subdivision |
| Open a definition from a canvas | **Double-click** without Ctrl |
| Move an existing enemy or event | **Drag** the object in Levels |
| Change Fox spawn Y band | **Drag** Fox between the three bands, or edit **Spawn Y band** ($01–$03) in the record inspector |
| Select or inspect | **Single-click** |
| Navigate structure history | **Alt+Left** / **Alt+Right** |
| Undo / redo | **Ctrl+Z** / **Ctrl+Y** |
| Clear selected drawing brush | **Escape** (Levels) |
| Apply selected placement fields | **Enter** in a record field |
| Open About and tutorial link | **F1** |
| Pan the level view | **Right- or middle-button drag** |
| Zoom the level view | **Ctrl+mouse wheel** |

## Editing notes and limitations

**Screens and structures.** Screen and substructure IDs are the game's original bank-local, 8-bit references. Structure changes are shared, not independent copies. The bank selector maps Bank 5 to worlds 1–2, Bank 6 to worlds 3, 4 and 6, and Bank 7 to worlds 5, 7 and warp layouts.

**Egg content and voids.** Egg editing changes the contents assigned to an egg column. A void entrance is created from **two horizontally adjacent special metatiles `$19`** in Structures.

**Fox spawn.** The initial horizontal position and within-band Y offset remain fixed by the original engine. Only the existing per-level Y-band selector ($01, $02 or $03) is edited; warp layouts retain their distinct near-top offset. No engine routines are modified.

**Events and bosses.** Certain enemy/event placements have game-engine restrictions. **Boss placement is currently experimental**; bosses placed arbitrarily (i.e. not in their original location) generally break the game.

**ROM data.** ROM edits operate within the game's existing data structures. Some object-list edits may relocate or repack records within known available ROM space, with confirmation. See **Data allocation** in the editor for the technical details.

**Graphics.** Game graphics are read-only. Sprite previews come from the user-provided ROM and the included `object_sprites.json` recipes; some objects have no identified sprite artwork. This is not a sprite or tileset graphics editor.

### Level screenshot export

**File → Export level screenshot…** writes a native-resolution PNG of the selected level.

## Development and testing

The project uses PyQt6 for the interface, Pillow for image handling, and Python modules for the ROM editor and terrain decoder. The main entry point is `pfoxedit.py`; regression tests are in `tests/`.

To run the tests after setting up the virtual environment, install `pytest` into that environment and run:

```sh
python -m pip install pytest
python -m pytest -q
```
Use your environment's Python path in place of `python` if necessary. Some integration tests need a ROM supplied through the `PSYCHO_FOX_ROM` environment variable. 

