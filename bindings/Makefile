# The C/C++ bindings of pdl: build/libpdl.a (link it with Python: see LDLIBS) and examples.
#   make            the library and the examples
#   make test       run the examples, with PDL_PYTHON = $(PYTHON) and PDL_ROOT = this checkout
# PYTHON is the Python of the environment pdl's dependencies (torch, numpy) are installed in;
# its headers and libpython are linked, e.g.  make PYTHON=/path/to/venv/bin/python
PYTHON ?= python3
PYINC  := $(shell $(PYTHON) -c "import sysconfig; print(sysconfig.get_paths()['include'])")
PYLIB  := $(shell $(PYTHON) -c "import sysconfig; print(sysconfig.get_config_var('LIBDIR'))")
PYVER  := $(shell $(PYTHON) -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')")
BUILD  ?= build
CFLAGS   += -O2 -Wall -Iinclude
CXXFLAGS += -O2 -Wall -std=c++17 -Iinclude
LDLIBS   := -L$(PYLIB) -lpython$(PYVER) -Wl,-rpath,$(PYLIB)

all: $(BUILD)/libpdl.a $(BUILD)/hello_c $(BUILD)/hello_cpp

$(BUILD)/pdl.o: src/pdl.c include/pdl.h | $(BUILD)
	$(CC) $(CFLAGS) -I$(PYINC) -c $< -o $@
$(BUILD)/libpdl.a: $(BUILD)/pdl.o
	ar rcs $@ $^
$(BUILD)/hello_c: examples/hello.c $(BUILD)/libpdl.a
	$(CC) $(CFLAGS) $< -o $@ $(BUILD)/libpdl.a $(LDLIBS)
$(BUILD)/hello_cpp: examples/hello.cpp include/pdl.hpp $(BUILD)/libpdl.a
	$(CXX) $(CXXFLAGS) $< -o $@ $(BUILD)/libpdl.a $(LDLIBS)
$(BUILD):
	mkdir -p $@

test: all
	PDL_PYTHON=$(PYTHON) PDL_ROOT=$(abspath ..) $(BUILD)/hello_c
	PDL_PYTHON=$(PYTHON) PDL_ROOT=$(abspath ..) $(BUILD)/hello_cpp

clean:
	rm -rf $(BUILD)
.PHONY: all test clean
