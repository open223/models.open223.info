"""Validate the models and generate everything the site needs from them.

    uv run build.py                 # every model
    uv run build.py mybuilding      # only models/mybuilding.ttl

For each model this writes

    site/                 the downloads: original, compiled and with imports
    pages/<name>.md       its page, from examples/<name>.md and page-template.md
    reports/<name>.txt    the SHACL report, if it does not conform to 223P

A model that does not conform is reported, but does not fail the build. A file
that is not valid Turtle does.
"""

import os
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import rdflib
from ontoenv import OntoEnv
from rdflib import RDF, RDFS
from shifty import PreparedValidator

S223 = rdflib.Namespace("http://data.ashrae.org/standard223#")
S223_ONTOLOGY = "http://data.ashrae.org/standard223/1.0/model/all"
S223_FILE = "ontologies/223p.ttl"
SITE_URL = "https://models.open223.info"
# Where a page's code loads its model from. CI sets this to the commit being built.
MODEL_BASE_URL = os.environ.get("MODEL_BASE_URL") or Path("models").resolve().as_uri()

# The classes that a page counts instances of
COUNTED_CLASSES = [
    "Equipment",
    "Connection",
    "ConnectionPoint",
    "ExternalReference",
    "FunctionBlock",
    "PhysicalSpace",
    "DomainSpace",
    "Zone",
    "Property",
]

DEFAULT_QUERIES = [
    {
        "description": "Select all triples from model.",
        "query": "SELECT * WHERE {\n  ?s ?p ?o\n}\nLIMIT 10",
    }
]
QUERY_PREFIXES = """\
PREFIX s223: <http://data.ashrae.org/standard223#>
PREFIX unit: <http://qudt.org/vocab/unit/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX quantitykind: <http://qudt.org/vocab/quantitykind/>
PREFIX qudt: <http://qudt.org/schema/qudt/>
PREFIX sh: <http://www.w3.org/ns/shacl#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
"""


def main(names):
    names = names or sorted(path.stem for path in Path("models").glob("*.ttl"))
    models = parse_models(names)

    # 223P and everything it imports: the shapes and rules for every model
    env = OntoEnv(temporary=True, search_directories=["ontologies"])
    env.update()
    shapes, _ = env.get_closure(S223_ONTOLOGY)
    validator = PreparedValidator(shapes)
    ontology = env.copy_graph(S223_ONTOLOGY)
    queries = tomllib.loads(Path("queries.toml").read_text(encoding="utf-8"))

    for folder in ("site/models", "site/compiled", "site/withimports", "pages", "reports"):
        Path(folder).mkdir(parents=True, exist_ok=True)

    for name, model in models.items():
        write_page(name, model, ontology, queries.get(name, DEFAULT_QUERIES))
        # originals are served from both / and /models/
        for folder in ("site", "site/models"):
            Path(folder, f"{name}.ttl").write_bytes(Path(f"models/{name}.ttl").read_bytes())
            model.serialize(f"{folder}/{name}.jsonld", format="json-ld", indent=4)

        # Adds the inferred triples to the model. 223P also has advisory shapes
        # (sh:Info, sh:Warning), which do not count against a model.
        conforms, _, report = validator.validate(
            model, in_place=True, minimum_severity="violation"
        )
        write_report(name, conforms, report)
        model.serialize(f"site/compiled/{name}.ttl", format="turtle")
        env.import_dependencies(model)
        model.serialize(f"site/withimports/{name}.ttl", format="turtle")


def parse_models(names):
    """Parse all models first, so that every syntax error is reported right away."""
    models, failed = {}, False
    for name in names:
        path = f"models/{name}.ttl"
        try:
            models[name] = rdflib.Graph().parse(path, format="turtle")
        except Exception as error:
            failed = True
            print(f"❌ {path} could not be read:\n{error}\n")
            if os.environ.get("GITHUB_ACTIONS"):
                # shown on the pull request; %0A is how annotations spell a newline
                message = str(error).replace("%", "%25").replace("\n", "%0A")
                print(f"::error file={path}::{message}")
    if failed:
        sys.exit(1)
    return models


def write_report(name, conforms, report):
    path = Path(f"reports/{name}.txt")
    if conforms:
        path.unlink(missing_ok=True)
        print(f"✅ {name}", flush=True)
        entry = f"✅ {name}\n\n"
    else:
        path.write_text(report, encoding="utf-8")
        print(f"❌ {name} does not conform to 223P: see {path}", flush=True)
        entry = (
            f"<details><summary>❌ {name}</summary>\n\n"
            f"````text\n{report[:5000]}\n````\n\n</details>\n\n"
        )
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write(entry)


def write_page(name, model, ontology, queries):
    values = {
        "NAME": name,
        "WARNING": out_of_date_warning(f"models/{name}.ttl"),
        "DESCRIPTION": Path(f"examples/{name}.md").read_text(encoding="utf-8"),
        "QUERIES": query_table(name, queries),
        "COMPONENTS": component_table(model, ontology),
        "MODEL_URL": f"{MODEL_BASE_URL}/{name}.ttl",
    }
    page = Path("page-template.md").read_text(encoding="utf-8")
    for key, value in values.items():
        page = page.replace(f"@@{key}@@", value)
    Path(f"pages/{name}.md").write_text(page, encoding="utf-8")


def out_of_date_warning(model_path):
    ontology_date, model_date = last_commit(S223_FILE), last_commit(model_path)
    if model_date >= ontology_date:
        return ""
    return f"""\
```{{warning}}
This model has not been updated since the last revision of the 223P ontology and it may not pass validation.

- 223P was last updated on {ontology_date:%Y-%m-%d %H:%M:%S}
- model file was last updated on {model_date:%Y-%m-%d %H:%M:%S}
```
"""


def last_commit(path):
    date = subprocess.check_output(["git", "log", "-1", "--format=%cI", "--", path], text=True)
    # a file that is not committed yet counts as modified now
    return datetime.fromisoformat(date.strip()) if date.strip() else datetime.now().astimezone()


def query_table(name, queries):
    rows = ["| Description | Query URL |", "| --- | --- |"]
    for query in queries:
        params = {
            "query": QUERY_PREFIXES + query["query"],
            "url": f"{SITE_URL}/withimports/{name}.ttl",
        }
        link = f"https://query.open223.info/?{urlencode(params)}"
        rows.append(f"| {query['description']} | <a href='{link}'>Query Link</a> |")
    return "\n".join(rows)


def component_table(model, ontology):
    # the class hierarchy comes from both: models can define their own subclasses
    classes = model + ontology

    def label(cls):
        if cls in S223:
            short = cls.removeprefix(S223)
            return f"[{short}](https://explore.open223.info/s223/{short}.html)"
        return f"`{classes.namespace_manager.normalizeUri(cls)}`"

    rows = ["| Parent Class | Class | Instances |", "| --- | --- | --- |"]
    for root in (S223[name] for name in COUNTED_CLASSES):
        subclasses = set(classes.transitive_subjects(RDFS.subClassOf, root)) - {root}
        # only the model's own instances: 223P contains some too
        members = {label(cls): set(model.subjects(RDF.type, cls)) for cls in subclasses}
        # direct instances are those without a more specific type
        members["Direct instances"] = set(model.subjects(RDF.type, root)).difference(
            *members.values()
        )
        for cls, found in sorted(members.items(), key=lambda item: (-len(item[1]), item[0])):
            if found:
                rows.append(f"| {label(root)} | {cls} | {len(found)} |")
    return "\n".join(rows)


if __name__ == "__main__":
    main(sys.argv[1:])
