#!/usr/bin/env python3
"""Make data/modules.json for the module map (modules.html) from the source folders.

    python3 tools/gen_modules.py
    python3 tools/gen_modules.py --source "../1) Source" --launcher "../4) Launcher"

What it reads:
- every module in <source>/modules/mod-*: its name, the first lines of its README, its GitHub page (the origin remote,
  only for github.com/Temucraft and github.com/TheSCREWEDSoftware);
- every addon in <source>/addons: the same, plus the Dependencies / OptionalDeps lines of its .toc files;
- the launcher (<launcher>) and TemucraftCrash (<source>/client-tools/TemucraftCrash).

How it finds links between them:
- "needs": a README line that says another module is needed or must be installed first, a table another module makes
  (CREATE TABLE in its SQL) used in this one's code or SQL, an addon's Dependencies / RequiredDeps.
- "works with": any other mention of a module in a README or settings file, "playerbot" in the code, a setting of another module read in the code, a shared
  header copied from another module (TemucraftPlayerSettings.h, TemucraftFlightBonus.h, TemucraftAddonMessage.h:
  the module talks to the Temucraft client), an addon's OptionalDeps.

Nothing is written but data/modules.json. Groups, the texts shown on the page, and links the scan can't see (or gets
wrong) go in data/modules-extra.json, which the page reads on top of this file; edit that one by hand.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_OWNERS = ("Temucraft", "TheSCREWEDSoftware")

# A header that several modules carry a copy of, and the module it belongs to.
SHARED_HEADERS = {
    "TemucraftPlayerSettings.h": ("mod-temucraft-player-settings", "reads the choices players make in its window"),
    "TemucraftFlightBonus.h": ("mod-temucraft-travel", "hands it a flight speed bonus"),
    "TemucraftAddonMessage.h": ("mod-temucraft-client-version", "talks to the Temucraft client's windows"),
}

NEEDS_WORDS = re.compile(r"\b(needs?|requires?|required|depends on|install\b[^.]*\bfirst)\b", re.I)
NOT_NEEDS = re.compile(r"\b(doesn't|does not|don't|do not|no|without|never)\b[^.]{0,20}\bneed", re.I)
SKIP_LINE = re.compile(r"^\s*(Before:|\|\s*[^|]*\|\s*Done)", re.I)
TOC_DEPS = re.compile(r"^##\s*(Dependencies|RequiredDeps|Dep\w*|OptionalDeps)\s*:\s*(.*)$", re.I | re.M)


def git_origin(path):
    try:
        out = subprocess.run(["git", "-C", path, "remote", "get-url", "origin"], capture_output=True, text=True,
                             timeout=30)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def public_url(origin):
    m = re.search(r"github\.com[:/]([^/]+)/([^/\s]+?)(?:\.git)?/?$", origin or "")
    if not m or m.group(1) not in PUBLIC_OWNERS:
        return None
    return "https://github.com/%s/%s" % (m.group(1), m.group(2))


def read(path, limit=2_000_000):
    try:
        if os.path.getsize(path) > limit:
            return ""
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def find_readme(path):
    for name in ("README.md", "README.MD", "readme.md", "README.rst", "README.txt", "README"):
        p = os.path.join(path, name)
        if os.path.isfile(p):
            return read(p)
    return ""


def plain(text):
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("**", "").replace("`", "").replace("\u2014", ", ").replace("\u2013", "-")
    return re.sub(r"\s+", " ", text).strip()


def summary(readme):
    """The first sentence of the README's first paragraph of text."""
    for para in re.split(r"\n\s*\n", readme):
        para = para.strip()
        if not para or para.startswith(("#", "[!", "<", "|", ">", "```", "![", "[![", "=", "-", "*")):
            continue
        if re.match(r"^[=\-]{3,}$", para) or para.lower().startswith(("temucraft version", "this program")):
            continue
        text = plain(para)
        if len(text) < 20:
            continue
        m = re.match(r"(.{20,}?[.!?])(\s|$)", text)
        text = m.group(1) if m else text
        return text if len(text) <= 260 else text[:257].rsplit(" ", 1)[0] + "..."
    return ""


def no_comments(text, sql=False):
    """The code without its comments, so a table or setting named in a comment isn't taken as used."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"(--|#)[^\n]*" if sql else r"//[^\n]*", " ", text)


def walk(path, exts, skip=("build", ".git", "out", "__pycache__", "node_modules")):
    for base, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            if f.lower().endswith(exts):
                yield os.path.join(base, f)


class Graph:
    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def add_edge(self, a, b, kind, why):
        if a == b or a not in self.nodes or b not in self.nodes:
            return
        key = (a, b)
        e = self.edges.setdefault(key, {"from": a, "to": b, "type": kind, "why": []})
        if kind == "needs":
            e["type"] = "needs"
        if why not in e["why"]:
            e["why"].append(why)


def scan_modules(g, mod_dir):
    names = sorted(d for d in os.listdir(mod_dir) if d.startswith("mod-") and os.path.isdir(os.path.join(mod_dir, d)))
    readmes, owned, conf_prefix = {}, {}, {}
    for name in names:
        path = os.path.join(mod_dir, name)
        url = public_url(git_origin(path))
        owner = url.split("/")[3] if url else ""
        if owner == "TheSCREWEDSoftware":
            kind = "ryan"
        elif name == "mod-temucraft" or name.startswith("mod-temucraft-"):
            kind = "temucraft"
        else:
            kind = "fork"
        readmes[name] = find_readme(path)
        g.nodes[name] = {"id": name, "name": name, "kind": kind, "url": url, "summary": summary(readmes[name]),
                         "client": os.path.isdir(os.path.join(path, "client"))}
        if name in ("mod-playerbots",):
            continue  # big, and makes no tables anyone else uses
        for sql in walk(os.path.join(path, "data"), (".sql",)):
            for t in re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)`?", read(sql), re.I):
                if re.match(r"(mod_|temucraft|custom_|chat_transmitter)", t, re.I):
                    owned.setdefault(t.lower(), set()).add(name)
        for conf in walk(os.path.join(path, "conf"), (".dist", ".conf")):
            for key in re.findall(r"^\s*#?\s*([A-Z][A-Za-z]+\.[A-Za-z]+)\.[A-Za-z.]+\s*=", read(conf), re.M):
                conf_prefix.setdefault(key, set()).add(name)
    # a table several modules make (a shared one, like mod_temucraft_character_setting) belongs to none of them
    owned = {t: next(iter(v)) for t, v in owned.items() if len(v) == 1}
    # a settings prefix more than one module uses (Temucraft.Racials, AiPlayerbot...) tells nothing
    conf_owner = {k: next(iter(v)) for k, v in conf_prefix.items() if len(v) == 1}

    table_re = re.compile(r"\b(%s)\b" % "|".join(sorted(map(re.escape, owned), key=len, reverse=True)), re.I) if owned else None
    conf_re = re.compile(r"\"(%s)\.[A-Za-z.]+\"" % "|".join(map(re.escape, conf_owner))) if conf_owner else None
    name_re = {n: re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(n)) for n in names}

    for name in names:
        path = os.path.join(mod_dir, name)
        # README mentions
        for line in readmes[name].splitlines():
            if SKIP_LINE.search(line):
                continue
            for other in names:
                if other == name or not name_re[other].search(line):
                    continue
                for sentence in re.split(r"(?<=[.;])\s+", line):
                    if not name_re[other].search(sentence):
                        continue
                    hard = NEEDS_WORDS.search(sentence) and not NOT_NEEDS.search(sentence)
                    g.add_edge(name, other, "needs" if hard else "works",
                               "its README says it needs it" if hard else "its README mentions it")
        # module names in the settings file's comments
        for conf in walk(os.path.join(path, "conf"), (".dist",)):
            text = read(conf)
            for other in names:
                if other != name and name_re[other].search(text):
                    g.add_edge(name, other, "works", "its settings file mentions it")
        if name == "mod-playerbots":
            continue
        src = os.path.join(path, "src")
        knows_bots = False
        for f in walk(src, (".h", ".hpp", ".cpp")):
            base = os.path.basename(f)
            if base in SHARED_HEADERS:
                g.add_edge(name, SHARED_HEADERS[base][0], "works", SHARED_HEADERS[base][1])
            text = no_comments(read(f))
            knows_bots = knows_bots or bool(re.search(r"playerbot", text, re.I))
            if table_re:
                for t in set(m.lower() for m in table_re.findall(text)):
                    if owned[t] != name:
                        g.add_edge(name, owned[t], "needs", "uses its table " + t)
            if conf_re:
                for k in set(conf_re.findall(text)):
                    if conf_owner[k] != name:
                        g.add_edge(name, conf_owner[k], "works", "reads its setting " + k + ".*")
        if knows_bots and "mod-playerbots" in g.nodes:
            g.add_edge(name, "mod-playerbots", "works", "its code knows about bots")
        if table_re:
            for f in walk(os.path.join(path, "data"), (".sql",)):
                if os.sep + "optional" in f or "/optional" in f:
                    continue  # optional reports and extras
                text = no_comments(read(f), sql=True)
                mine = set(t.lower() for t in re.findall(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?(\w+)", text, re.I))
                for t in set(m.lower() for m in table_re.findall(text)) - mine:
                    if owned[t] != name:
                        g.add_edge(name, owned[t], "needs", "its SQL uses the table " + t)


def scan_addons(g, addon_dir):
    if not os.path.isdir(addon_dir):
        return
    folder_owner, tocs = {}, {}
    names = sorted(d for d in os.listdir(addon_dir) if os.path.isdir(os.path.join(addon_dir, d)) and not d.startswith("."))
    for name in names:
        path = os.path.join(addon_dir, name)
        g.nodes["addon:" + name] = {"id": "addon:" + name, "name": name, "kind": "addon",
                                    "url": public_url(git_origin(path)), "summary": summary(find_readme(path))}
        for sub in os.listdir(path):
            subp = os.path.join(path, sub)
            toc = os.path.join(subp, sub + ".toc")
            if os.path.isfile(toc):
                folder_owner[sub.lower()] = "addon:" + name
                tocs.setdefault(name, []).append(read(toc))
    mods = [n for n, v in g.nodes.items() if v["kind"] != "addon"]
    for name in names:
        me = "addon:" + name
        for text in tocs.get(name, []):
            for field, value in TOC_DEPS.findall(text):
                for dep in re.split(r"[,\s]+", value):
                    other = folder_owner.get(dep.strip().lower())
                    if other and other != me:
                        hard = not field.lower().startswith("optional")
                        g.add_edge(me, other, "needs" if hard else "works",
                                   "its .toc needs " + dep if hard else "its .toc can use " + dep)
        readme = find_readme(os.path.join(addon_dir, name))
        for other in mods:
            if re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(other), readme):
                g.add_edge(me, other, "works", "its README mentions it")


def scan_tool(g, node_id, label, path, extra=None):
    if not os.path.isdir(path):
        return
    node = {"id": node_id, "name": label, "kind": "client", "url": public_url(git_origin(path)),
            "summary": summary(find_readme(path))}
    node.update(extra or {})
    g.nodes[node_id] = node


def main():
    server = os.path.dirname(ROOT)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", default=os.path.join(server, "1) Source"))
    ap.add_argument("--launcher", default=os.path.join(server, "4) Launcher"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "modules.json"))
    args = ap.parse_args()

    mod_dir = os.path.join(args.source, "modules")
    if not os.path.isdir(mod_dir):
        sys.exit("no modules folder at " + mod_dir)
    g = Graph()
    scan_modules(g, mod_dir)
    scan_addons(g, os.path.join(args.source, "addons"))

    version = ""
    m = re.search(r"<Version>([^<]+)</Version>", "".join(read(f) for f in walk(os.path.join(args.launcher, "src"), (".csproj",))))
    if m:
        version = m.group(1)
    scan_tool(g, "launcher", "Temucraft Launcher", args.launcher, {"version": version} if version else None)
    scan_tool(g, "TemucraftCrash", "TemucraftCrash", os.path.join(args.source, "client-tools", "TemucraftCrash"))
    cv = read(os.path.join(mod_dir, "mod-temucraft-client-version", "client", "VERSION")).strip()
    if cv and "mod-temucraft-client-version" in g.nodes:
        g.nodes["mod-temucraft-client-version"]["version"] = cv

    # nodes with their own text in modules-extra.json don't need the README's first sentence too
    try:
        with open(os.path.join(os.path.dirname(args.out), "modules-extra.json"), encoding="utf-8") as f:
            texts = {k for k, v in json.load(f).get("nodes", {}).items() if v.get("text")}
    except (OSError, ValueError):
        texts = set()
    for n in g.nodes.values():
        if n["id"] in texts:
            n["summary"] = ""

    edges = []
    for e in sorted(g.edges.values(), key=lambda e: (e["from"], e["to"])):
        e["why"] = "; ".join(e["why"][:3])
        edges.append(e)
    data = {
        "generated": datetime.date.today().isoformat(),
        "about": "Made by tools/gen_modules.py from the module and addon folders. Don't edit; edit modules-extra.json.",
        "nodes": sorted(g.nodes.values(), key=lambda n: n["id"].lower()),
        "edges": edges,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("%d nodes, %d links (%d needs) -> %s" % (len(data["nodes"]), len(edges),
          sum(e["type"] == "needs" for e in edges), os.path.relpath(args.out, ROOT)))


if __name__ == "__main__":
    main()
