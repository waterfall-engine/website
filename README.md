# waterfallengine.com

The source of the Waterfall Engine web site: the home page and the REMIC API User's Guide.

- `content/guide.md`: the guide, exported from its document as Markdown. Replace it with a fresh export to update the guide.
- `content/landing.html`: the home page body.
- `templates/`: page chrome. `assets/style.css`: the stylesheet.
- `build.py`: builds `docs/`, which GitHub Pages serves. Needs `markdown` and `pygments`.

```
python3 build.py            # build docs/ and check every internal link
python3 build.py --serve    # build, then serve on http://localhost:8787/
```

`docs/` is committed so that what is served can be read in the repository.
