# Runs the cocotb tests through run_tests.py (Icarus Verilog).
#   make                      all test modules
#   make MODULES=test_smoke   selected modules
#   make WAVES=1              also save waveforms

ifeq ($(OS),Windows_NT)
PYTHON ?= $(abspath ../.venv/Scripts/python.exe)
else
PYTHON ?= $(abspath ../.venv/bin/python)
endif

.PHONY: test
test:
	"$(PYTHON)" run_tests.py $(MODULES) $(if $(WAVES),--waves)

# Checks that the functional tests detect known faults, on temporary RTL copies
.PHONY: faults
faults:
	"$(PYTHON)" fault_injection.py
