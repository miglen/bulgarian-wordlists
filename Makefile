PYTHON ?= python3
.PHONY: build watch check test stats

build:
	$(PYTHON) scripts/build.py

watch:
	$(PYTHON) scripts/build.py --watch

check: test
	$(PYTHON) scripts/build.py --check

test:
	$(PYTHON) -m unittest discover -s tests

stats:
	@$(PYTHON) scripts/validate.py --stats

.PHONY: install-hooks test-hooks

install-hooks:
	$(PYTHON) scripts/git_hooks.py install

test-hooks:
	$(PYTHON) tests/hooks.py
