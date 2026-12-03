/* pdl.h - C bindings for pdl, the PLATO Datalog engine.

   A program is pdl source text. Its input relations are filled from the host program's own
   memory and its answers written back into it, a column at a time: a column is a base
   address, an element type and a stride (in bytes), so a field of an array of structs is a
   column as it stands -

       typedef struct { int32_t id; float x, y, z; uint16_t cell; } Unit;
       Unit units[N];
       pdl_column cols[] = { PDL_FIELD(units, id, PDL_I32), PDL_FIELD(units, cell, PDL_U16) };
       pdl_set(prog, "unit", N, cols, 2);

   - and nothing is copied on the host: the engine reads the columns in place (vectorized),
   converts them to its ids and runs on the GPU (MPS) or the CPU. Answers come back the same
   way, converted to each column's type. Index columns (row / div % mod) give the coordinates
   of a grid's cells without memory; a stride of 0 repeats one value for every row.

   Values are integers (-2^61 <= n < 2^61) or floats, as everywhere in pdl.

   The engine runs in an embedded Python (PyTorch). pdl_init needs the Python of the
   environment pdl is installed in (its venv's bin/python) and the directory that holds the
   pdl package; NULL takes $PDL_PYTHON and $PDL_ROOT. Any thread may call (calls are
   serialized: a game can run pdl on a worker thread while it renders); errors are per thread.

   Errors: functions return a negative value (or NULL); pdl_error() says why.

   Building: `make -C bindings PYTHON=/path/to/python` builds bindings/build/libpdl.a (and
   the examples, in bindings/examples). Link a program with libpdl.a and that Python's
   libpython (see LDLIBS in bindings/Makefile), and run it with PDL_PYTHON set to the same
   Python and PDL_ROOT to the directory that holds the pdl package.
*/
#ifndef PDL_H
#define PDL_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    PDL_I8, PDL_I16, PDL_I32, PDL_I64, PDL_U8, PDL_U16, PDL_U32, PDL_U64, PDL_F32, PDL_F64,
    PDL_INDEX            /* no memory: the value is (row / div) % mod (mod 0: no modulus) */
} pdl_type;

typedef struct {
    const void *data;    /* the first row's value (NULL for PDL_INDEX) */
    pdl_type type;
    ptrdiff_t stride;    /* bytes from one row's value to the next; 0: the same value for all */
    int64_t div, mod;    /* PDL_INDEX only */
} pdl_column;

/* a field of an array of structs: PDL_FIELD(array, field, type) */
#define PDL_FIELD(array, field, t) \
    ((pdl_column){ (const void *)&(array)[0].field, (t), (ptrdiff_t)sizeof((array)[0]), 0, 0 })
/* a plain array */
#define PDL_ARRAY(ptr, t) ((pdl_column){ (const void *)(ptr), (t), (ptrdiff_t)sizeof(*(ptr)), 0, 0 })
/* the cells of a w x h grid stored row by row: x = row % w, y = row / w */
#define PDL_GRID_X(w) ((pdl_column){ NULL, PDL_INDEX, 0, 1, (w) })
#define PDL_GRID_Y(w) ((pdl_column){ NULL, PDL_INDEX, 0, (w), 0 })

typedef struct pdl_program pdl_program;

int pdl_init(const char *python, const char *pdl_root);
void pdl_finish(void);
const char *pdl_error(void);

/* device: "mps", "cpu", or NULL (MPS where there is one) */
pdl_program *pdl_open(const char *source, const char *device);
pdl_program *pdl_open_file(const char *path, const char *device);
void pdl_close(pdl_program *p);

/* replace (pdl_set) or extend (pdl_add) the facts of pred: rows x ncols columns */
int pdl_set(pdl_program *p, const char *pred, size_t rows, const pdl_column *cols, int ncols);
int pdl_add(pdl_program *p, const char *pred, size_t rows, const pdl_column *cols, int ncols);

/* evaluate (pdl_count / pdl_get also run first if facts changed since the last run) */
int pdl_run(pdl_program *p);
double pdl_seconds(pdl_program *p);   /* the last run's time */

/* the number of answers of pred; write up to capacity of them into cols (a column with
   data NULL is skipped); returns the number written */
long pdl_count(pdl_program *p, const char *pred);
long pdl_get(pdl_program *p, const char *pred, const pdl_column *cols, int ncols, size_t capacity);

#ifdef __cplusplus
}
#endif
#endif
