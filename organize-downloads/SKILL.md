---
name: organize-downloads
description: Tidies a messy folder (the user's Downloads by default) into clear subfolders like Images, Videos, Documents, Archives, Installers, Code and Other. Shows a dry-run plan first, moves files only after the user says yes, never overwrites or deletes, and can undo. Use when the user asks to organize, clean up, sort or tidy Downloads or any messy folder, or says "undo" after a previous run. Also matches Arabic requests like "رتب الداونلودز" or "نظم الفولدر ده".
---

# organize-downloads

Safely sorts the files of one folder into type subfolders. All file work is done by
the bundled script `scripts/organize.py` (Python 3, standard library only).

## Hard rules

1. **Never move, rename or delete files yourself.** Only run the script. No `mv`, `rm`, `del`.
2. **Always show the plan and get a clear "yes" before running `apply`.** A request like "organize my downloads" is NOT a yes, it is a request for the plan.
3. The script never overwrites (a name clash becomes `name (2).ext`) and never deletes.
4. Only work on the folder the user named. If they did not name one, use their Downloads folder (`~/Downloads`). Never run on a drive root or the home folder (the script refuses).
5. Reply in the language the user writes in (including Egyptian Arabic). Keep file names exactly as they are.

## How to run the script

The script sits next to this file: `scripts/organize.py`. Find this skill's folder
(usually `~/.claude/skills/organize-downloads/`) and call it with whichever Python 3
works on the machine: `python3`, then `python`, then `py -3` (Windows).

```
python3 <skill-folder>/scripts/organize.py plan  <folder> [--by-month] [--only TYPE ...]
python3 <skill-folder>/scripts/organize.py apply <folder> [--by-month] [--only TYPE ...]
python3 <skill-folder>/scripts/organize.py undo  <folder>
```

Types: Images, Videos, Audio, Documents, Archives, Installers, Code, Other.
Quote paths that contain spaces. Output is JSON.

## Steps

1. **Pick the folder** (named by the user, else `~/Downloads`; expand `~` to the real home path).
2. **Map the user's words to options**
   - "also sort by month", "by date", "حسب الشهر" -> `--by-month` (each type folder gets `YYYY-MM` subfolders)
   - "only images", "بس الصور" -> `--only Images` (several allowed: `--only Images Videos`)
3. **Run `plan`** with those options. Nothing changes on disk.
4. **Show the plan simply**: how many files go to each folder with 2-3 example names, the total, how many will be renamed because of a name clash, and what is skipped (hidden files, unfinished downloads, files changed in the last 2 minutes, existing folders left alone). Then ask: "Go ahead?" in the user's language.
5. **If total is 0**, say there is nothing to organize and stop.
6. **Only after a clear yes** run `apply` with exactly the same options as the plan. Report how many files moved, and tell the user they can say "undo" to put everything back.
7. **Undo**: if the user says undo / رجّع / الغي, run `undo <folder>` and report how many files were restored. Undo restores every file to its original place; if the original name is taken again it restores as `name (2).ext` and says so. It only removes folders it created, and only when empty.
8. If the script prints an error or `errors`, show it plainly. Do not try to fix it by moving files by hand.

## What the script skips (by design)

- Hidden files (names starting with `.`, or hidden on Windows)
- Unfinished downloads: `.crdownload`, `.part`, `.tmp`, `.partial`, `.download`, `.opdownload`
- Files modified in the last 2 minutes (probably still being written)
- Existing folders (left exactly as they are) and symlinks
- Only the top level of the folder is scanned, nothing inside subfolders

## Notes

- Undo info lives in `.organize-downloads-undo.json` inside the organized folder. Keep it until the user is happy. Several runs can be undone together.
- Running `apply` twice is harmless: the second run finds nothing to do.
