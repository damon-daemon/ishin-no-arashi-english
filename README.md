# Ishin no Arashi — English Translation

A fan translation of **Ishin no Arashi** (維新の嵐, Koei, 1995) for the PlayStation into English.
It is a strategy game set in the last years of the Tokugawa shogunate (1858-1868): you play one
of six historical figures (Sakamoto Ryōma, Saigō Takamori, Katsura Kogorō, Yoshida Shōin, Katsu
Kaishū or Shimazu Nariakira), travel across Japan, train in dōjō and schools, make comrades and
win people over to your ideology (Sonnō, Kōgi or Sabaku) in card-based debates. As a lord you also
govern your domain and command its troops. You win by uniting the great domains behind your ideology
or by overthrowing the shogunate by force. The game was only released in Japan.

> **This is a full machine translation.** All of the game's text was translated from
> Japanese by an AI model, not by a human translator, and it has not been
> proofread by a fluent Japanese speaker. Expect occasional mistranslations, awkward
> phrasing and inconsistent terms. Corrections are welcome.

> **This is a beta.** All of the game's text is in English, but only the first weeks of play
> (as Sakamoto Ryōma and as Shimazu Nariakira) have been seen on screen: the map, meetings and
> debates, the town facilities, kendō bouts, the information screens, domain government and
> troop battles. Later events and the endings have not been seen. Expect some text that is
> squeezed, cut short or wrapped oddly later on.

This repository contains the English text and the tools that build the patch.
It does **not** contain the game, any of its data, or the Japanese script — you need
your own copy of the game.

## Screenshots

| | | |
|:-:|:-:|:-:|
| ![Choosing a scenario](docs/screenshots/01_scenario.png) | ![Choosing an ideology](docs/screenshots/02_ideology.png) | ![Choosing a character](docs/screenshots/03_character.png) |
| Choosing a scenario | Choosing an ideology | Choosing a character |
| ![Opening dialogue](docs/screenshots/04_dialogue.png) | ![Map and commands](docs/screenshots/05_map.png) | ![Playing a lord](docs/screenshots/06_lord.png) |
| Opening dialogue | Map and commands | Playing a lord |
| ![Debate](docs/screenshots/07_debate.png) | ![Kendō bout](docs/screenshots/08_kendo.png) | ![Gambling den](docs/screenshots/09_gambling.png) |
| Debate | Kendō bout | Gambling den |
| ![The domains' stances](docs/screenshots/10_powers.png) | ![Domain government](docs/screenshots/11_government.png) | ![Troop battle](docs/screenshots/12_battle.png) |
| The domains' stances | Domain government | Troop battle |

## What's translated

- All program text: dialogue, the tutorial lectures, messages, menus, the historical chronicle,
  the debate tutorial, save and memory card messages
- The help (the Fūgetsu-an hermitage, 400 pages)
- All people's names, titles, domains and places, with macrons (Ryōma, Saigō, Chōshū, Kyōto)
- Graphics, drawn at build time with original English lettering: the command buttons and panel
  labels, the new-game screens, the debate cards, yes / no plates, eatery boards and dice, the
  training cards, the kendō controls, the stance plaques of the power map, the title plaques
- A proportional English font (original drawings) with word wrap

Long labels are shortened where the game's boxes are too small.

## Applying the patch (players)

You need:

- **Your own copy of the Japanese disc as a disc image** (serial `SLPS-01158`): one `.bin` file
  and a `.cue` file. The patch does not contain the game.
- **A patching program.** [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher) is
  free and needs no installation.
- **A PlayStation emulator.** The patch was tested in [DuckStation](https://www.duckstation.org/).

Steps:

1. **Download the patch.** Get `Ishin_no_Arashi_English_v<version>.zip` from the
   [Releases page](../../releases) and unzip it. Inside are the patch (`.xdelta`), a `.cue` file
   and a README.txt.
2. **Copy the disc image.** Make a copy of your `.bin` file and give the copy exactly this name,
   with the version number of the zip you downloaded (for example `v0.9.0`):

   `Ishin no Arashi (English v<version>).bin`

   Keep the original file as it is.
3. **Patch the copy.** Open Delta Patcher. Under **Original file** choose the copy you just
   made, under **XDelta patch** choose the `.xdelta` file from the zip, and click
   **Apply patch**.

   If it reports a checksum error, your disc image is not the one the patch was made for:
   compare it with the table below.
4. **Put two files in one folder:** the patched `.bin` and
   `Ishin no Arashi (English v<version>).cue` from the zip.
5. **Play.** Open that `.cue` file in your emulator.

If the emulator says it cannot find a file, the name in step 2 does not match exactly.

### Is my disc image the right one?

The patch fits an unmodified image of the Japanese disc (a single data track):

| Disc image | |
|---|---|
| Size  | 174,541,920 bytes |
| CRC32 | `0E807EE7` |
| MD5   | `d248818387afb4abf3fec39007c0d9c8` |
| SHA-1 | `531683472a825223a2159138f19d1b936803f858` |

### Command line

Instead of Delta Patcher (steps 2 and 3) you can use `xdelta3`:

```
xdelta3 -d -s "Ishin no Arashi (Japan).bin" ishin_en_v<version>.xdelta "Ishin no Arashi (English v<version>).bin"
```

## Building from source

Requirements: Python 3.10+ (standard library only), `xdelta3` (for the patch file).

```
ln -s "/path/to/Ishin no Arashi (Japan).bin" ishin.bin
ln -s "/path/to/Ishin no Arashi (Japan).cue" ishin.cue
python3 tools/setup.py      # checks the disc, extracts its files to extract/
python3 tools/build.py      # writes build/ishin_en.bin (+ .cue) and build/ishin_en.xdelta
```

`script/`, `extract/` and `build/` hold data from your disc and are never committed.
`python3 tools/package.py <version>` then writes the release zip to `release/`.
No disc data is ever packaged. `requirements.txt` lists the packages of the development
helpers in `tools/dev/` only.

## Repository layout

| Path | Contents |
|---|---|
| `tl/progstr/` | English for the strings in the game program, by address |
| `tl/records/` | People's names, titles, domains, places and other name tables |
| `tl/help/` | English for the help file `DAT2/HELPCOM.BIN` |
| `tl/gfx.txt` | Wording of the redrawn graphics |
| `tools/setup.py`, `tools/build.py` | Check the disc and extract; build the patched disc and the patch |
| `tools/progstr.py`, `tools/records.py`, `tools/help.py`, `tools/text.py` | Program strings (repointing), name tables, help file, text checks |
| `tools/font.py`, `tools/vwf.py`, `tools/pixfont.py` | The rebuilt font file, proportional font with word wrap |
| `tools/ui.py`, `tools/asm.py` | Layout patches (columns, name spacing, stacked names); small MIPS assembler |
| `tools/gfx.py`, `tools/latinfont.py`, `tools/tinyfont.py` | Redrawn graphics and their lettering |
| `tools/iso.py` | Disc image |
| `tools/package.py` | Makes the release zip |
| `tools/dev/`, `tools/emu/` | Development helpers (disassembly, DuckStation automation) |
| `docs/screenshots/` | README screenshots |

## Known issues

- The title logo, the movies and pictures with writing in the scenery are unchanged.
- The save title shown in the console's memory card manager stays in Japanese.
- Long names can push list columns to the right; where a name does not fit, a shorter form
  (the surname, or no title) is shown.
- Most of the game after the first weeks has not been seen in play. Its text may overflow in
  places.

Tested in DuckStation only. Bug reports with a screenshot and where it happened are welcome.

## Credits

- Translation and hacking: [damon-daemon](https://github.com/damon-daemon)
- Ishin no Arashi © Koei Tecmo. This is an unofficial fan project, not affiliated with or
  endorsed by Koei Tecmo. Please support the official releases.

## License

The tools, fonts, documentation and English translation text in this repository
are released under the [MIT License](LICENSE). This covers only original work in
this repository: the game itself and all of its content (code, Japanese text,
graphics, audio) are copyright Koei Tecmo and are not included or licensed here.
