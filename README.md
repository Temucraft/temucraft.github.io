# temucraft.github.io

The Temucraft website: what Temucraft is (a project for Ryan, his friends and family, with every change public), every module it uses and what it does, and the addon list.

- `index.html`: the home page.
- `addons.html`: the addons built into the Temucraft client, and the launcher's addon list read from `addons.json`.
- `addons.json`: the same format as the launcher's (`name`, `description`, `repo` as `owner/name`, `branch`,
  `path` inside the repo, `folders`, `required`, `category`). Keep it in step with the release folder's `addons.json`.

To publish it, create the repository `Temucraft/temucraft.github.io` and push this folder; GitHub Pages serves it at
https://temucraft.github.io.
