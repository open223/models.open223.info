# models.open223.info

Example [ASHRAE 223P](https://open223.info) models, and the site that publishes
them at [models.open223.info](https://models.open223.info).

## Adding a model

1. Put the model in `models/<name>.ttl`.
2. Describe it in `examples/<name>.md`: a title, then whatever a reader should know.
   The downloads, queries, component counts and validation code are added for you.
3. Add `pages/<name>.md` to the `toc:` in `myst.yml`.
4. Optionally, add example queries to `queries.toml`, under `[[<name>]]`.

Then check it. You need [uv](https://docs.astral.sh/uv/):

```shell
uv run build.py <name>     # does it conform to 223P?
make page MODEL=<name>     # the same, and build its page in _build/html/
```

If it does not conform, the full report is in `reports/<name>.txt`. That does not
stop it from being published, but a file that is not valid Turtle does.

## If the pull request check fails

Click *Details* on the failed `deploy-book` check.

- **`❌ models/<name>.ttl could not be read`**: the file is not valid Turtle. The
  error says where.
- **A page failed to build**: the error names the page. If it is
  `OntologyImportsNotFound`, a download failed even after retrying; re-run the job.

To see which models conform to 223P, including when the check passes, open the run's
*Summary* page. The full reports are attached there as `validation-reports`.

## How it works

`make site` builds everything, in two steps:

1. `build.py` loads 223P and the ontologies it imports with
   [OntoEnv](https://ontoenv.gtf.fyi), then runs inference and validation on each
   model with [shifty](https://shifty.gtf.fyi). It writes the pages to `pages/`, from
   `examples/` and `page-template.md`, and the downloads to `site/`.
2. [Jupyter Book](https://jupyterbook.org) runs the code in each page and builds the
   site in `_build/html/`.

CI does the same, and deploys `main`. Nothing generated is committed, and
`make clean` removes all of it.

Two versions in this repository are tied to others, and may need updating together:

- The theme in `myst.yml` has to support the `jupyter-book` in `uv.lock`.
- BuildingMOTIF, which the pages use, asks for older versions of OntoEnv and shifty.
  `override-dependencies` in `pyproject.toml` overrides that.
