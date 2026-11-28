PY ?= .venv/bin/python

.PHONY: test eval

test:
	$(PY) -m pytest

eval:
	$(PY) -m vizier.eval
