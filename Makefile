PYTHON ?= python
VENV ?= .venv
VENV_PY ?= $(VENV)/Scripts/python.exe
PIP ?= $(VENV_PY) -m pip
APP := -m voice_record_agent
RUN := $(VENV_PY) $(APP) --config config.json

DEVICE ?=
OUT ?=
FMT ?= wav
SEC ?= 10
N ?= 20
TARGET ?= latest

.PHONY: help venv deps install run menu shell record list delete devices r ls rm dv ui

help:
	@echo make install
	@echo make run      # launch menu UI
	@echo make menu     # launch menu UI
	@echo make record
	@echo make list
	@echo make delete TARGET=latest
	@echo make devices
	@echo make r
	@echo make ls
	@echo make rm TARGET=1
	@echo make dv

venv:
	$(PYTHON) -m venv $(VENV)

deps:
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

install: venv deps
	$(PIP) install -e .

run: install
	$(RUN) menu

menu: install
	$(RUN) menu

shell: install
	$(RUN) shell

record: install
	$(RUN) record --seconds $(SEC) --format $(FMT) $(if $(DEVICE),--device "$(DEVICE)",) $(if $(OUT),--output-dir "$(OUT)",)

list: install
	$(RUN) list --limit $(N) $(if $(OUT),--output-dir "$(OUT)",)

delete: install
	$(RUN) delete "$(TARGET)" $(if $(OUT),--output-dir "$(OUT)",)

devices: install
	$(RUN) devices

r: record

ls: list

rm: delete

dv: devices

ui: menu
