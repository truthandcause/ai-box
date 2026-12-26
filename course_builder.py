#!/usr/bin/env python3
"""Builds the course folder for the AI Box. Runs on any computer with Python 3.9 or newer.

  python course_builder.py --subject Physics --chapter "Fluid Dynamics" --from SOURCE

SOURCE can be
  a folder with subtitle files (.srt or .vtt) or plain transcripts (.txt)
  a YouTube playlist or video link (only the captions are saved, never the video)

Result:
  Course 2026/Physics/Fluid Dynamics/Lecture 1 - What is a Fluid.md

Run it once for every chapter. Lectures that are already there are kept.
When all chapters are ready, write the list of everything (outline.md and README.md):

  python course_builder.py --outline

Use only lectures you are allowed to copy.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STAMP = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})\s*-->")
SUBS = {".srt", ".vtt", ".txt"}


def safe(name):
    """A name that works on Windows, Mac and the Raspberry Pi."""
    return re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*｜？：＂\x00-\x1f]', " ", name)).strip(" .")[:110].strip() or "Lecture"


def captions(path):
    """Subtitle file -> [(second, text)]. Automatic captions repeat every line, the copies are removed."""
    rows, start, last = [], 0, []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        m = STAMP.match(line)
        if m:
            h, mi, s, _ = (int(x or 0) for x in m.groups())
            start = h * 3600 + mi * 60 + s
            continue
        text = re.sub(r"<[^>]+>|\[[^\]]*\]|&nbsp;", " ", line)
        text = re.sub(r"\s+", " ", text).strip()
        if not text or text.isdigit() or text == "WEBVTT" or re.match(r"(Kind|Language|NOTE|STYLE)\b", text) or text in last:
            continue
        last = (last + [text])[-3:]
        rows.append((start, text))
    return rows


def clock(s):
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def markdown(title, subject, chapter, path):
    head = f"---\ntitle: {title}\nsubject: {subject}\nchapter: {chapter}\n---\n\n"
    if path.suffix == ".txt":
        body = path.read_text(encoding="utf-8-sig", errors="replace").strip()
        return head + body + "\n" if body else ""
    out, block, t0 = [], [], None
    for t, text in captions(path) + [(None, None)]:
        if block and (t is None or t - t0 >= 60):
            out.append(f"{clock(t0)}\n{' '.join(block)}\n")
            block, t0 = [], None
        if t is not None:
            t0 = t if t0 is None else t0
            block.append(text)
    return head + "\n".join(out) if out else ""


def topic(name):
    """'07 - Lecture 7 | What is lift | Class 11' -> 'What is lift Class 11'"""
    name = re.sub(r"^\s*\d+\s*[-_.)]+\s*", "", name)
    name = re.sub(r"^\W*(?:lecture|lec|part|class)\W*\d+\W*", "", name, flags=re.I)
    return safe(name)


def order(path):
    m = re.match(r"\s*(\d+)", path.name) or re.search(r"(?:lecture|lec|part)\W*(\d+)", path.name, re.I)
    return (int(m[1]) if m else 10 ** 6, path.name.lower())


def from_youtube(url, folder, langs, wait):
    exe = shutil.which("yt-dlp")
    cmd = [exe] if exe else [sys.executable, "-m", "yt_dlp"]
    cmd += ["--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", langs, "--sub-format", "srt/vtt/best",
            "--sleep-subtitles", str(wait), "--sleep-requests", "2", "--ignore-errors", "--no-overwrites",
            "-o", str(folder / "%(playlist_index|1)03d - %(title).90s.%(ext)s"), url]
    print("Getting captions slowly, one lecture at a time. Please wait.")
    r = subprocess.run(cmd)
    if r.returncode and not list(folder.iterdir()):
        sys.exit("No captions could be fetched. Read the message above: is yt-dlp installed, does the playlist have captions, "
                 "or does YouTube ask to confirm that you are not a bot? Then use caption files: --from FOLDER")


def pick(files):
    """One subtitle file per lecture: hand made or original language first."""
    best = {}
    for f in sorted(files, key=order):
        stem, lang = f.stem, ""
        m = re.match(r"(.+)\.([a-z]{2,3}(?:-[A-Za-z]+)*)$", f.stem)
        if m:
            stem, lang = m[1], m[2]
        rank = (0 if lang.endswith("orig") else 1 if lang.startswith("hi") else 2 if lang.startswith("ur") else 3)
        if stem not in best or rank < best[stem][0]:
            best[stem] = (rank, f, stem)
    return [(f, stem) for _, f, stem in best.values()]


GUIDES = {"readme.md", "outline.md", "summary.md", "agents.md", "claude.md"}


def natural(path):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", path.name)]


def outline(course):
    """outline.md: every subject, chapter and lecture with its file. README.md: how the folder works."""
    if not course.is_dir():
        sys.exit(f"Folder not found: {course}")
    lines, table = [f"# {course.name}: outline", ""], []
    total = 0
    for s in sorted((d for d in course.iterdir() if d.is_dir() and not d.name.startswith(".")), key=natural):
        chapters = [(c, sorted(c.glob("*.md"), key=natural)) for c in sorted((d for d in s.iterdir() if d.is_dir()), key=natural)]
        chapters = [(c, l) for c, l in chapters if l]
        if not chapters:
            continue
        n = sum(len(l) for _, l in chapters)
        total += n
        table.append(f"| {s.name} | {len(chapters)} | {n} |")
        lines += [f"## {s.name}", ""]
        for c, lectures in chapters:
            lines += [f"### {c.name}", ""] + [f"- {l.stem}  (`{l.relative_to(course).as_posix()}`)" for l in lectures] + [""]
    if not total:
        sys.exit("No lectures found. Expected: Course / Subject / Chapter / Lecture.md")
    (course / "outline.md").write_text("\n".join(lines), encoding="utf-8")
    (course / "README.md").write_text(f"""# {course.name}

Lecture transcripts for my personal AI Box.

| Subject | Chapters | Lectures |
|---|---|---|
{chr(10).join(table)}

## What is where

- `README.md`: this file. Read it first.
- `outline.md`: every subject, chapter and lecture, with the path of its file. Use it to find a file.
- `summary.md`: short notes on what each chapter teaches. Use it for questions about the whole course.
- `AGENTS.md`: the rules for how the AI should answer me.
- `Subject / Chapter / Lecture N - topic.md`: the full transcript of one lecture.

## Inside a lecture file

At the top: title, subject and chapter. Below it: the words of the teacher in pieces of about one minute.
The time above a piece, for example `12:30`, is the minute in the video. Files without times were typed or pasted by hand.
A video of the same lecture may lie next to it with the same name.
""", encoding="utf-8")
    print(f"outline.md and README.md written: {total} lectures")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--subject")
    a.add_argument("--chapter")
    a.add_argument("--from", dest="source")
    a.add_argument("--outline", action="store_true", help="write outline.md and README.md for the finished course")
    a.add_argument("--out", default="Course 2026")
    a.add_argument("--langs", default=".*-orig,hi")
    a.add_argument("--wait", type=int, default=8, help="seconds between two lectures")
    p, a = a, a.parse_args()
    if a.outline:
        return outline(Path(a.out))
    if not (a.subject and a.chapter and a.source):
        p.error("--subject, --chapter and --from are needed")
    subject, chapter = safe(a.subject), safe(a.chapter)
    target = Path(a.out) / subject / chapter
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if re.match(r"https?://", a.source):
            from_youtube(a.source, folder, a.langs, a.wait)
        else:
            folder = Path(a.source)
            if not folder.is_dir():
                sys.exit(f"Folder not found: {folder}")
        files = pick([f for f in folder.iterdir() if f.suffix.lower() in SUBS])
        if not files:
            sys.exit("No subtitle or transcript files found.")
        target.mkdir(parents=True, exist_ok=True)
        have = {topic(re.sub(r"^Lecture \d+ - ", "", p.stem)) for p in target.glob("*.md")}
        number = max([int(m[1]) for p in target.glob("*.md") if (m := re.match(r"Lecture (\d+)", p.name))] or [0])
        made = empty = 0
        for f, stem in files:
            name = topic(stem)
            if name in have:
                continue
            text = markdown(name, subject, chapter, f)
            if not text:
                print("no words found, skipped:", stem)
                empty += 1
                continue
            number += 1
            made += 1
            (target / f"Lecture {number} - {name}.md").write_text(text, encoding="utf-8")
            print("ready:", f"{subject}/{chapter}/Lecture {number} - {name}.md")
    print(f"\n{made} new lectures in {target}" + (f", {empty} without captions" if empty else ""))


if __name__ == "__main__":
    main()
