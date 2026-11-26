# temucraft.github.io

The Temucraft website: what Temucraft is (a project for Ryan, his friends and family, with every change public), every module it uses and how they fit together, and the addon list.

- `index.html`: the home page, with what Temucraft has now.
- `modules.html` and `modules.js`: the module map. Every module, client piece and Temucraft addon as a box in its group,
  with lines for "needs" (solid, with an arrow) and "works with" (dashed); hover a box for what it does, click it to see
  only its links. A plain list of the same is below the map. It reads `data/modules.json` and `data/modules-extra.json`.
- `data/modules.json`: made by `tools/gen_modules.py`, don't edit it. Run it again after modules change:

      python3 tools/gen_modules.py

  It reads `../1) Source/modules`, `../1) Source/addons`, `../4) Launcher` and `../1) Source/client-tools/TemucraftCrash`
  (`--source` and `--launcher` to point elsewhere): each one's README, its GitHub page (only Temucraft and
  TheSCREWEDSoftware repositories), and the links it can find in the READMEs, settings files, code, SQL tables and
  addon .toc files.
- `data/modules-extra.json`: by hand. The groups, the text shown for each box, pieces the scan can't find (the client
  patch, Questie, modules not in the local source), links to add or to change, and wrong links to drop (`removeEdges`).
  The page reads it on top of `modules.json`, so editing it needs no new scan.
- `addons.html`: the windows built into the Temucraft client, and the launcher's addon list read from `addons.json`.
- `addons.json`: the same format as the launcher's (`name`, `description`, `repo` as `owner/name`, `branch`,
  `path` inside the repo, `folders`, `required`, `category`). Keep it in step with the release folder's `addons.json`
  (leave out entries named after other servers).
- `style.css`: dark, or light when the computer is set to light.

To publish it, push this folder to `Temucraft/temucraft.github.io`; GitHub Pages serves it at https://temucraft.github.io.
