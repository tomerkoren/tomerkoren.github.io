# tomerkoren.github.io

Source of [tomerkoren.github.io](https://tomerkoren.github.io/), a static page served by GitHub Pages.
`index.html` and `404.html` are generated: edit the files in `src/` and rebuild.

| File | What it holds |
| --- | --- |
| `src/publications.yml` | Preprints, papers (newest first) and technical reports |
| `src/people.yml` | Co-author homepages, linked wherever a name appears |
| `src/site.yml` | Header, intro, highlighted box, students, about |
| `src/template.html` | Page skeleton (head, metadata, footer) |
| `assets/css/site.css` | All styling, light and dark |
| `build.py` | Turns the above into `index.html` and `404.html` |

## Update the page

```sh
pip install pyyaml          # once
python3 build.py --check    # validate the YAML
python3 build.py            # regenerate index.html and 404.html
python3 -m http.server      # preview at http://localhost:8000
git commit -am "Update publications" && git push
```

GitHub Pages publishes the pushed `index.html` as is (`.nojekyll` turns off Jekyll).

### Add a paper

Add an entry at the top of `preprints:` in `src/publications.yml`:

```yaml
  - title: 'A New Paper: With a Subtitle'
    authors: [Some Student, Tomer Koren]
    arxiv: "2612.01234"
```

When it is accepted, move it under `papers:` (keeping newest first) and add `venue: ICML 2027`.
Optional fields: `details`, `status`, `note`, `award`, `extra`, `links`.
`build.py --check` catches the common slips: an arXiv id without quotes, a duplicate title or arXiv id,
a misspelled "Tomer Koren", or papers out of year order.
