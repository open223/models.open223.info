"""Parse every model, so that a broken file is reported before the slow build."""

import os
import sys
from pathlib import Path

import rdflib

failed = False
for path in sorted(Path("models").glob("*.ttl")):
    try:
        rdflib.Graph().parse(path, format="turtle")
    except Exception as error:
        failed = True
        print(f"{path} could not be parsed:\n{error}\n")
        if os.environ.get("GITHUB_ACTIONS"):
            # shown on the pull request; %0A is how annotations spell a newline
            message = str(error).replace("%", "%25").replace("\n", "%0A")
            print(f"::error file={path}::{message}")

sys.exit(failed)
