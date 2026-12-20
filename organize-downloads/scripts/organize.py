#!/usr/bin/env python3
"""organize-downloads: tidy a messy folder into type subfolders, safely.

Standard library only. Works on Windows, macOS and Linux.

Subcommands:
  plan  <folder> [--by-month] [--only TYPE ...]   print a JSON plan, change nothing
  apply <folder> [--by-month] [--only TYPE ...]   move the files, write undo log
  undo  <folder>                                  move everything back

Safety rules:
  * never deletes a file, never overwrites (name clash -> "name (2).ext")
  * skips hidden files, partial downloads, files changed in the last 2 minutes,
    symlinks, and existing folders
  * every move is written to .organize-downloads-undo.json
"""
import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime

LOG_NAME = ".organize-downloads-undo.json"
RECENT_SECONDS = 120
PARTIAL_EXTS = {".crdownload", ".part", ".tmp", ".partial", ".download", ".opdownload"}
EXAMPLES_PER_FOLDER = 3

CATEGORIES = {
    "Images": "jpg jpeg png gif bmp webp svg heic heif tif tiff ico raw cr2 nef avif psd",
    "Videos": "mp4 mkv avi mov wmv flv webm m4v mpg mpeg 3gp",
    "Audio": "mp3 wav flac aac ogg m4a wma opus aiff mid midi",
    "Documents": "pdf doc docx txt rtf odt xls xlsx ods csv ppt pptx odp md epub mobi pages numbers key",
    "Archives": "zip rar 7z tar gz tgz bz2 xz iso cab",
    "Installers": "exe msi dmg pkg deb rpm appimage apk msix",
    "Code": "py js ts jsx tsx html htm css json xml yaml yml sh bat ps1 java c cpp h cs go rs php rb sql ipynb",
}
EXT_TO_CATEGORY = {}
for _cat, _exts in CATEGORIES.items():
    for _e in _exts.split():
        EXT_TO_CATEGORY["." + _e] = _cat
ALL_TYPES = list(CATEGORIES) + ["Other"]


def category_of(name):
    ext = os.path.splitext(name)[1].lower()
    return EXT_TO_CATEGORY.get(ext, "Other")


def is_hidden(path, name):
    if name.startswith("."):
        return True
    if os.name == "nt":
        try:
            import stat
            return bool(os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)
        except (AttributeError, OSError):
            return False
    return False


def check_folder(folder):
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        fail("Folder not found: %s" % folder)
    home = os.path.abspath(os.path.expanduser("~"))
    if os.path.dirname(folder) == folder or os.path.normcase(folder) == os.path.normcase(home):
        fail("Refusing to organize a drive root or the home folder itself: %s" % folder)
    return folder


def fail(msg):
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(2)


def normalize_only(only):
    if not only:
        return None
    wanted = set()
    lookup = {t.lower(): t for t in ALL_TYPES}
    for item in only:
        for part in item.replace(",", " ").split():
            key = part.lower()
            if key not in lookup:
                fail("Unknown type '%s'. Valid types: %s" % (part, ", ".join(ALL_TYPES)))
            wanted.add(lookup[key])
    return wanted


def unique_path(dest_dir, name, reserved):
    """Return a path in dest_dir that does not exist and is not reserved."""
    stem, ext = os.path.splitext(name)
    candidate = name
    n = 1
    while True:
        full = os.path.join(dest_dir, candidate)
        if not os.path.lexists(full) and os.path.normcase(full) not in reserved:
            return full
        n += 1
        candidate = "%s (%d)%s" % (stem, n, ext)


def build_plan(folder, by_month=False, only=None):
    now = time.time()
    moves = []
    skipped = {"hidden": 0, "partial_download": 0, "recently_changed": 0,
               "symlink": 0, "folders_left_alone": 0, "filtered_out_by_type": 0,
               "blocked_name_is_a_file": 0}
    existing_folders = []
    reserved = set()
    clashes = 0
    blocked_cats = set()
    for cat in ALL_TYPES:
        p = os.path.join(folder, cat)
        if os.path.lexists(p) and not os.path.isdir(p):
            blocked_cats.add(cat)
    for name in sorted(os.listdir(folder), key=lambda s: s.lower()):
        path = os.path.join(folder, name)
        if name == LOG_NAME:
            continue
        if os.path.islink(path):
            skipped["symlink"] += 1
            continue
        if os.path.isdir(path):
            skipped["folders_left_alone"] += 1
            existing_folders.append(name)
            continue
        if not os.path.isfile(path):
            continue
        if is_hidden(path, name):
            skipped["hidden"] += 1
            continue
        if os.path.splitext(name)[1].lower() in PARTIAL_EXTS:
            skipped["partial_download"] += 1
            continue
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if now - mtime < RECENT_SECONDS:
            skipped["recently_changed"] += 1
            continue
        cat = category_of(name)
        if only is not None and cat not in only:
            skipped["filtered_out_by_type"] += 1
            continue
        if cat in blocked_cats:
            skipped["blocked_name_is_a_file"] += 1
            continue
        dest_dir = os.path.join(folder, cat)
        if by_month:
            dest_dir = os.path.join(dest_dir, datetime.fromtimestamp(mtime).strftime("%Y-%m"))
        dest = unique_path(dest_dir, name, reserved)
        reserved.add(os.path.normcase(dest))
        renamed = os.path.basename(dest) != name
        if renamed:
            clashes += 1
        moves.append({"category": cat, "src": path, "dest": dest, "renamed": renamed})
    return moves, skipped, existing_folders, clashes


def summarize(folder, moves, skipped, existing_folders, clashes, by_month, only):
    groups = {}
    for m in moves:
        g = groups.setdefault(m["category"], {"count": 0, "examples": []})
        g["count"] += 1
        if len(g["examples"]) < EXAMPLES_PER_FOLDER:
            g["examples"].append(os.path.basename(m["src"]))
    ordered = {c: groups[c] for c in ALL_TYPES if c in groups}
    return {
        "ok": True,
        "folder": folder,
        "by_month": by_month,
        "only": sorted(only) if only else None,
        "total_files_to_move": len(moves),
        "name_clashes_to_rename": clashes,
        "folders": ordered,
        "skipped": {k: v for k, v in skipped.items() if v},
        "existing_folders_left_alone": existing_folders,
    }


def read_log(folder):
    path = os.path.join(folder, LOG_NAME)
    if not os.path.isfile(path):
        return {"version": 1, "runs": []}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
            raise ValueError("bad shape")
        return data
    except (OSError, ValueError) as e:
        fail("Undo log is unreadable (%s). Not touching anything." % e)


def write_log(folder, data):
    path = os.path.join(folder, LOG_NAME)
    tmp = path + ".tmp-write"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def rel(folder, p):
    return os.path.relpath(p, folder).replace(os.sep, "/")


def cmd_plan(args):
    folder = check_folder(args.folder)
    only = normalize_only(args.only)
    moves, skipped, existing, clashes = build_plan(folder, args.by_month, only)
    print(json.dumps(summarize(folder, moves, skipped, existing, clashes, args.by_month, only),
                     ensure_ascii=False, indent=2))


def cmd_apply(args):
    folder = check_folder(args.folder)
    only = normalize_only(args.only)
    moves, skipped, existing, clashes = build_plan(folder, args.by_month, only)
    log = read_log(folder)
    run = {"time": datetime.now().isoformat(timespec="seconds"), "moves": [], "created_dirs": []}
    # Persist the run before moving so a crash never loses undo information.
    log["runs"].append(run)
    done, errors = 0, []
    for m in moves:
        dest_dir = os.path.dirname(m["dest"])
        try:
            # Create missing dirs one level at a time so we know which we made.
            missing = []
            d = dest_dir
            while not os.path.isdir(d):
                missing.append(d)
                d = os.path.dirname(d)
            for d in reversed(missing):
                os.mkdir(d)
                run["created_dirs"].append(rel(folder, d))
            if os.path.lexists(m["dest"]):  # last-moment race guard
                m["dest"] = unique_path(dest_dir, os.path.basename(m["dest"]), set())
            shutil.move(m["src"], m["dest"])
            run["moves"].append({"from": rel(folder, m["src"]), "to": rel(folder, m["dest"])})
            done += 1
        except OSError as e:
            errors.append({"file": os.path.basename(m["src"]), "error": str(e)})
        if done and done % 25 == 0:
            write_log(folder, log)
    if run["moves"] or run["created_dirs"]:
        write_log(folder, log)
    else:
        log["runs"].pop()  # nothing happened: leave any existing log untouched
    summary = summarize(folder, moves, skipped, existing, clashes, args.by_month, only)
    summary["moved"] = done
    summary["errors"] = errors
    summary["undo_log"] = os.path.join(folder, LOG_NAME) if done else None
    if done == 0 and not errors:
        summary["message"] = "Nothing to do."
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if errors:
        sys.exit(1)


def cmd_undo(args):
    folder = check_folder(args.folder)
    log_path = os.path.join(folder, LOG_NAME)
    if not os.path.isfile(log_path):
        print(json.dumps({"ok": True, "restored": 0, "message": "Nothing to undo (no undo log)."},
                         ensure_ascii=False, indent=2))
        return
    log = read_log(folder)
    restored, missing, renamed, errors = 0, [], [], []
    for run in reversed(log["runs"]):
        remaining = []
        for mv in reversed(run.get("moves", [])):
            src = os.path.join(folder, *mv["to"].split("/"))
            orig = os.path.join(folder, *mv["from"].split("/"))
            if not os.path.lexists(src):
                missing.append(mv["to"])
                continue
            try:
                target = orig
                if os.path.lexists(target):
                    target = unique_path(os.path.dirname(orig), os.path.basename(orig), set())
                    renamed.append({"wanted": mv["from"], "restored_as": rel(folder, target)})
                shutil.move(src, target)
                restored += 1
            except OSError as e:
                errors.append({"file": mv["to"], "error": str(e)})
                remaining.append(mv)
        run["moves"] = list(reversed(remaining))
        # Remove only folders we created, and only if now empty (never a file).
        for d in sorted(run.get("created_dirs", []), key=lambda s: s.count("/"), reverse=True):
            p = os.path.join(folder, *d.split("/"))
            try:
                if os.path.isdir(p) and not os.listdir(p):
                    os.rmdir(p)
            except OSError:
                pass
    log["runs"] = [r for r in log["runs"] if r.get("moves")]
    if log["runs"]:
        write_log(folder, log)
    else:
        os.remove(log_path)  # our own bookkeeping file, nothing left to undo
    out = {"ok": not errors, "restored": restored, "not_found_skipped": missing,
           "restored_under_new_name": renamed, "errors": errors}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if errors:
        sys.exit(1)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="organize.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("plan", cmd_plan), ("apply", cmd_apply)):
        sp = sub.add_parser(name)
        sp.add_argument("folder")
        sp.add_argument("--by-month", action="store_true",
                        help="put each type folder's files into YYYY-MM subfolders")
        sp.add_argument("--only", nargs="+", metavar="TYPE",
                        help="only these types: " + ", ".join(ALL_TYPES))
        sp.set_defaults(fn=fn)
    sp = sub.add_parser("undo")
    sp.add_argument("folder")
    sp.set_defaults(fn=cmd_undo)
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
