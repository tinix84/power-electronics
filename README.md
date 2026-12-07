# Power electronics course website

Published at https://tinix84.github.io/power-electronics/ by the [tinix84.github.io](https://github.com/tinix84/tinix84.github.io) site, which includes this repository as a submodule pinned to one commit. This repository no longer deploys to Pages itself.

This repository contains released, self-contained HTML reading copies. The canonical Markdown, figure generation and withheld solutions stay in the local teaching workspace. The release contains the seven named lesson copies and the foundation pages in the validated `foundation-pages.json` release list. The control lesson on pole placement versus small-signal models is a draft; its instructor guide and exercise solutions stay private. The magnetics Appendix A on the area product is a draft; the magnetics lesson it belongs to is not written yet. The current book contains the buck, boost, inverting buck–boost, four-switch non-inverting buck–boost and capacitor lessons. The standalone Lesson 2 URL holds the full boost lesson, with its public exercises and background chapters beside it. Assigned solution companions and private simulation material remain withheld. No solutions companion, scratch files, third-party reference downloads or private course files are published.

## Update and publish

The complete Quarto reading book uses the hashed public release under `content/quarto-book/`.
Export it from the canonical course with `2026/book/scripts/export_public.py` after the public edition passes its audit.
The website builder checks the edition, file paths and hashes before copying those files.
It rejects lesson sources, numerical programs and enrolled material.
The previous reading URLs remain available beside the book.
The foundation pages moved from `power-electronics-recap/` to `power-electronics-foundations/` (course ADR-0032). The builder writes a redirect page at each old address, and the redirect keeps the anchor.

1. Edit the canonical lesson Markdown in the adjacent course folders. Run the `scripts/build_preview.py` of each changed Lesson with the external `2brain_env` environment. Each Lesson builder writes its reading copy straight into `content/`.
2. From this folder, sync the foundation pages and the circuit figures, and validate the website:

```powershell
npm ci
& 'C:\Users\tinix\miniconda3\envs\2brain_env\python.exe' -X utf8 scripts/sync_content.py
& 'C:\Users\tinix\miniconda3\envs\2brain_env\python.exe' -X utf8 scripts/build_site.py
git diff --stat
git add content site scripts .github README.md .gitignore package.json package-lock.json
git commit -m 'Update public course reading'
git push origin main
```

3. Publish by moving the pin in tinix84.github.io to the new commit, then merge that change; the site's deploy builds this repository with `scripts/build_site.py` and serves the release at `/power-electronics/`:

```powershell
git -C courses/power-electronics fetch
git -C courses/power-electronics checkout <commit>
git add courses/power-electronics
```

Every push and pull request here builds an explicit release containing the reading pages and 26 circuit SVGs, validates internal links and anchors, and checks consent and desktop/mobile rendering in Chromium. The circuit checks verify SVG hashes, component counts, symbol references and the 26-group combined JSON. Pin only a commit whose run passed. The workflow can also be run manually from GitHub Actions. The pipeline does not rerun the scientific examples or regenerate lessons from Markdown.

Browser checks use the Chrome already installed on the Ubuntu 24.04 runner, with pinned Playwright 1.62.1. This keeps the same checks without downloading another browser or reinstalling system packages on every publication.

## Foundation reading pages

Start foundations at `power-electronics-foundations/index.html`. Readers choose one section or worked example at a time.
Each page has previous/next links and a link to the contents. `foundations.html` keeps the complete reading copy and its existing anchors.
Edit the private chapter Markdown sources, then run the foundation builder and the sync commands above.
Use `scripts/sync_content.py --foundations` to sync only these pages.
The sync validates every additional filename against the foundation page naming scheme.
Run `node scripts/check_browser.cjs PATH_TO_PLAYWRIGHT --foundations` for the foundation browser checks.

## Reading layout, mathematics and circuits

The offline builders share the teaching workspace's `reading.css` and use STIX math fonts. Web builds typeset the original TeX from each equation's accessible image label into static KaTeX HTML and MathML. The pinned renderer and embedded font files work without a CDN or runtime math scripts. Rendering errors fail the build instead of silently dropping a formula. Equation numbers and existing chapter anchors are preserved. The mobile contents menu and highlighted current chapter follow a book-style layout inspired by Quarto; this is not a Quarto project.

CircuiTikZ Designer JSON files are editable masters, not browser images. The [circuit gallery](https://tinix84.github.io/power-electronics/figures.html) publishes all 26 regenerated layouts as individual vector SVGs, with a combined Designer JSON, combined SVG and manifest under `content/circuit-figures/`. Some base layouts contain overlapping labels; the gallery identifies them as layouts for review. Established lesson illustrations, including their plots and placement sketches, stay in place until corrected layouts are ready to replace them.

The teaching workspace's `power-electronics-foundations/scripts/batch_circuitikz_exports.py merge` groups all 26 masters into a separated grid without rewriting the masters. It converts numeric text sizes to Designer 0.8.2's named sizes in the combined copy. Import `figures/circuitikz/batch/combined.json` into Designer with replacement enabled, then export the SVG once. Run the script's `split --svg PATH` command to split that export by its 26 native groups, measure tight bounds with Inkscape and retain each group's referenced symbols/glyphs. The manifest records source hashes, component counts and output hashes; an incomplete import/export fails the split. `sync_content.py` copies the explicit gallery assets into this repository. Do not rerun generators over hand-edited JSON.

## Site style

Every published page uses the editorial style of tinix84.github.io. `scripts/build_site.py` adds the site header to each page. The header links to a fixed list of site routes, such as `/projects/`, and the link check accepts only that list. `site/editorial.css` holds the site's colours, fonts, header and footer. Copy any change to the site's `editorial/editorial.css` tokens or header into this file. `site/site.css` styles the course home and the reading pages. `site/book.css` styles the Quarto book. The fonts in `site/fonts/` are copies of the site's fonts, with their licences.

The book has light mode only. The build removes the dark stylesheets and the dark-mode toggle from each book page. The build fails if a book page has unexpected dark-mode markup. The exported book in `content/quarto-book/` keeps its own hashes. The build changes only the published copies.

## Analytics

GA4 measurement ID: `G-H0BY8YR2Q8`. Google code loads only after analytics acceptance. Advertising consent stays denied; Google signals and ad personalization are disabled. Visitors can withdraw using the persistent settings button. Choices expire after 180 days; cookies are prefixed and scoped to this site's path. Query strings and URL fragments are excluded from configured page addresses.

Use GA4 Realtime to check opted-in visits. The property administrator should confirm the web stream URL, retention settings, enhanced measurement settings and privacy contact information before sharing the site broadly. This repository does not administer the Analytics property or promise personal visitor identification. The privacy page describes the implemented behavior and links to provider policies.
