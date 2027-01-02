.PHONY: site models page clean

BOOK := uv run jupyter book build --html --execute --strict

# The whole site, in _build/html. Each page downloads the ontologies that 223P
# imports, which sometimes fails, so try again; finished pages are not run twice.
site: models
	$(BOOK) || $(BOOK) || $(BOOK)
	cp -R CNAME site/. _build/html/

# Validate every model, and generate the pages and downloads
models:
	uv run build.py

# The same for one model, and build only its page: make page MODEL=mybuilding
page:
	uv run build.py $(MODEL)
	$(BOOK) pages/$(MODEL).md

clean:
	rm -rf site pages reports _build
