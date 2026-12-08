CLICK ?= /tmp/click
BASE  ?= cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
PY    ?= python

all: run lint test

$(CLICK)/.git:
	git clone --quiet https://github.com/pallets/click.git $(CLICK)
	git -C $(CLICK) checkout --quiet $(BASE)

run: $(CLICK)/.git
	$(PY) -m taskforge run --repo $(CLICK) --commit $(BASE) --out runs/main/tasks --python "$$(which $(PY))"
	$(PY) -m taskforge.report runs/main/forge_report.json

lint:
	harbor lint --ignore shared-verifier runs/main/tasks/*

test:
	$(PY) -m pytest tests -q

negative-control:
	$(PY) scripts/negative_control.py $(CLICK) "$$(which $(PY))"
