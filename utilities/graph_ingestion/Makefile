.PHONY: install ingest ingest-dir status formats lint test

PYTHON := python
MAIN   := $(PYTHON) main.py

install:
	pip install -r requirements.txt

ingest:
	@echo "Usage: make ingest FILE=path/to/document.pptx [UPLOAD=--upload]"
	$(MAIN) ingest $(FILE) $(UPLOAD)

ingest-dir:
	@echo "Usage: make ingest-dir DIR=./documents/ [RECURSIVE=--recursive] [UPLOAD=--upload]"
	$(MAIN) ingest-dir $(DIR) $(RECURSIVE) $(UPLOAD)

status:
	$(MAIN) db-status

formats:
	$(MAIN) list-formats

lint:
	ruff check . --fix

test:
	pytest tests/ -v
