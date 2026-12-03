# C and C++ bindings

`include/pdl.h` (C) and `include/pdl.hpp` (C++, header-only over the C API) let a C or C++
program use pdl on its own data: a game keeps its state in its own structs and arrays, and pdl
reads them and writes answers back without conversion code and without copies on the host.

```cpp
struct Unit { float x, z; std::int32_t id, cx, cy, flock; bool alive; };
std::vector<Unit> units;

pdl::init();                                   // $PDL_PYTHON (pdl's venv python), $PDL_ROOT
pdl::program swarm = pdl::program::file("swarm.lp");   // MPS where there is one
swarm.set("at", units, &Unit::cx, &Unit::cy, &Unit::id);   // at(CX, CY, Id) - replaces

struct Pair { std::int32_t a, b; };
std::vector<Pair> pairs;
swarm.get("near", pairs, &Pair::a, &Pair::b);  // runs (the facts changed), then reads
```

## The design

**A column is memory, a type and a stride.** pdl's relations are tables of numbers; a game's
data is arrays of structs. So the interface is the column - `{pointer, type, stride}` - not
the row: `&units[0].cx` with stride `sizeof(Unit)` is the column `cx` of every unit, wherever
the struct puts it and whatever else is in it. The C++ header makes columns from member
pointers (`&Unit::cx`), with the element type deduced. There is no per-row code on either
side:

* **In:** each column becomes a numpy view of the host's memory (strided: no copy); the engine
  turns a column into its ids in one vectorized step (an integer v is 2v, a float the id of its
  float32 bits; int8...uint64, float, double), and the table goes to the device.
* **Out:** answers are decoded a column at a time (integers, floats) and written through
  writable views straight into the host's structs, converted to each field's type
  (`std::uint16_t`, `float`, ...). `get` resizes a vector to the number of answers first.
* **Columns that are not in memory:** an index column `(row / div) % mod` gives the cells of a
  grid stored row by row (`pdl::grid_x(w)`, `pdl::grid_y(w)`): `terrain(X, Y, Kind, Level)`
  is two index columns and two fields of the cell array. A stride of 0 repeats one value for
  every row (`pdl::constant(goal)`).
* **Per frame:** `set` replaces a relation's facts (`add` extends them); the next `run`, `count`
  or `get` evaluates the program again from them. Programs are compiled once; a run of a
  small program costs a few ms. Data stays on the device between runs: a run reuses every
  stratum whose inputs did not change (with its keys and indexes), so a program run each
  frame with new unit positions recomputes only what depends on them (a game's flow fields
  stay on the GPU; only the units' next steps are computed and read back). Setting identical
  facts again changes nothing.
* **Values** are integers (-2^61 <= n < 2^61) and floats, as everywhere in pdl; signed
  integer columns pass through as they are. Symbols (strings) are not passed through the
  bindings (yet).
* **Errors** are return codes and `pdl_error()` in C, `pdl::error` exceptions in C++ (pdl's
  parse errors included).

**The engine runs in an embedded Python** (PyTorch, MPS). `pdl_init(python, root)` starts
the Python of pdl's virtual environment (its `bin/python`: the venv and its packages are found
from it) and imports pdl from `root`; the host links `libpdl.a` and `libpython`. Any thread may
call: after `pdl_init` the main thread gives up Python's global lock and every call takes it, so
a game can run pdl on a worker thread while it renders (calls are serialized; error messages
are per thread).

| C | C++ |
|---|---|
| `pdl_init(python, root)`, `pdl_finish()` | `pdl::init(python, root)` |
| `pdl_open(source, device)`, `pdl_open_file(path, device)`, `pdl_close(p)` | `pdl::program(source, device)`, `pdl::program::file(path, device)` |
| `pdl_set` / `pdl_add(p, pred, rows, cols, ncols)` | `p.set` / `p.add(pred, container, &S::field...)`, `p.set_columns(pred, rows, {...})` |
| `pdl_run(p)`, `pdl_seconds(p)` | `p.run()`, `p.seconds()` |
| `pdl_count(p, pred)`, `pdl_get(p, pred, cols, ncols, capacity)` | `p.count(pred)`, `p.get(pred, vector, &S::field... or pdl::skip)`, `p.rows<S>(...)` |
| `PDL_FIELD(array, field, type)`, `PDL_ARRAY(ptr, type)`, `PDL_GRID_X(w)`, `PDL_GRID_Y(w)` | `pdl::field`, `pdl::column`, `pdl::grid_x`, `pdl::grid_y`, `pdl::constant`, `pdl::index` |

## Building

```bash
make -C bindings          # build/libpdl.a, build/hello_c, build/hello_cpp
make -C bindings test     # runs the examples
```

Link a program with `bindings/build/libpdl.a` and Python
(`-L$(python -c "import sysconfig;print(sysconfig.get_config_var('LIBDIR'))") -lpython3.14`, plus
an rpath), as the Makefile here does. `examples/hello.c` and `examples/hello.cpp`
show both APIs.
