/* pdl.c - the C bindings: an embedded Python calling pdl.capi (see pdl.h).

   Any thread may call (one call at a time runs): after pdl_init the main thread gives up
   Python's global lock, and every call takes it for its duration - so a game can run pdl on a
   worker thread while it renders. Error messages are per thread. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "pdl.h"

struct pdl_program { long handle; };

static PyObject *capi = NULL;
static PyThreadState *main_state = NULL;   /* the main thread's, while it does not hold the lock */
static _Thread_local char error[4096] = "";

#define ENTER PyGILState_STATE gil_ = PyGILState_Ensure()
#define LEAVE PyGILState_Release(gil_)

static void set_error(const char *msg) { snprintf(error, sizeof error, "%s", msg); }

/* the pending Python exception as the error message */
static void py_error(void) {
    PyObject *type, *value, *tb;
    PyErr_Fetch(&type, &value, &tb);
    PyErr_NormalizeException(&type, &value, &tb);
    PyObject *s = value ? PyObject_Str(value) : NULL;
    const char *name = type ? ((PyTypeObject *)type)->tp_name : "error";
    snprintf(error, sizeof error, "%s: %s", name, s ? PyUnicode_AsUTF8(s) : "?");
    Py_XDECREF(s);
    Py_XDECREF(type);
    Py_XDECREF(value);
    Py_XDECREF(tb);
}

const char *pdl_error(void) { return error; }

int pdl_init(const char *python, const char *pdl_root) {
    if (capi) return 0;
    if (!python) python = getenv("PDL_PYTHON");
    if (!python) python = getenv("GDL_PYTHON");      /* (the old name: PDL was gdl) */
    if (!pdl_root) pdl_root = getenv("PDL_ROOT");
    if (!pdl_root) pdl_root = getenv("GDL_ROOT");
    if (!python || !pdl_root) {
        set_error("pdl_init: give the Python of pdl's environment and pdl's directory "
                  "(or set PDL_PYTHON and PDL_ROOT)");
        return -1;
    }
    if (!Py_IsInitialized()) {
        PyConfig config;
        PyConfig_InitPythonConfig(&config);
        config.install_signal_handlers = 0;   /* (the host program's signals stay its own) */
        PyStatus st = PyConfig_SetBytesString(&config, &config.program_name, python);
        if (!PyStatus_Exception(st)) st = Py_InitializeFromConfig(&config);
        PyConfig_Clear(&config);
        if (PyStatus_Exception(st)) {
            set_error(st.err_msg ? st.err_msg : "pdl_init: Python did not start");
            return -1;
        }
    }
    int started = main_state == NULL && PyGILState_Check();
    PyObject *path = PySys_GetObject("path");   /* (borrowed) */
    PyObject *root = PyUnicode_FromString(pdl_root);
    PyList_Insert(path, 0, root);
    Py_DECREF(root);
    capi = PyImport_ImportModule("pdl.capi");
    if (!capi) { py_error(); return -1; }
    if (started) main_state = PyEval_SaveThread();   /* (calls take the lock: any thread) */
    return 0;
}

void pdl_finish(void) {
    if (!capi) return;
    if (main_state) {
        PyEval_RestoreThread(main_state);
        main_state = NULL;
    } else {
        PyGILState_Ensure();
    }
    Py_CLEAR(capi);
    if (Py_IsInitialized()) Py_FinalizeEx();
}

static pdl_program *opened(PyObject *r) {
    if (!r) { py_error(); return NULL; }
    pdl_program *p = malloc(sizeof *p);
    p->handle = PyLong_AsLong(r);
    Py_DECREF(r);
    return p;
}

pdl_program *pdl_open(const char *source, const char *device) {
    if (!capi) { set_error("pdl_open: call pdl_init first"); return NULL; }
    ENTER;
    pdl_program *p = opened(PyObject_CallMethod(capi, "open", "ss", source, device ? device : ""));
    LEAVE;
    return p;
}

pdl_program *pdl_open_file(const char *path, const char *device) {
    if (!capi) { set_error("pdl_open_file: call pdl_init first"); return NULL; }
    ENTER;
    pdl_program *p = opened(PyObject_CallMethod(capi, "open_file", "ss", path, device ? device : ""));
    LEAVE;
    return p;
}

void pdl_close(pdl_program *p) {
    if (!p) return;
    if (capi && Py_IsInitialized()) {
        ENTER;
        PyObject *r = PyObject_CallMethod(capi, "close", "l", p->handle);
        if (!r) PyErr_Clear();
        Py_XDECREF(r);
        LEAVE;
    }
    free(p);
}

/* the column descriptions as a Python list of (address, type, stride, div, mod); NULL data
   (but for index columns): None */
static PyObject *specs(const pdl_column *cols, int ncols) {
    PyObject *l = PyList_New(ncols);
    for (int i = 0; i < ncols; i++) {
        const pdl_column *c = &cols[i];
        PyObject *s;
        if (!c->data && c->type != PDL_INDEX) {
            s = Py_None;
            Py_INCREF(s);
        } else {
            s = Py_BuildValue("(KiLLL)", (unsigned long long)(uintptr_t)c->data, (int)c->type,
                              (long long)c->stride, (long long)c->div, (long long)c->mod);
        }
        PyList_SET_ITEM(l, i, s);
    }
    return l;
}

static int put(pdl_program *p, const char *pred, size_t rows, const pdl_column *cols, int ncols, int add) {
    for (int i = 0; i < ncols && rows > 0; i++)   /* (no rows: no memory needed) */
        if (!cols[i].data && cols[i].type != PDL_INDEX) {
            set_error("pdl_set: a column without data");
            return -1;
        }
    ENTER;
    PyObject *l = specs(cols, ncols);
    PyObject *r = PyObject_CallMethod(capi, "set_columns", "lsnOi", p->handle, pred, (Py_ssize_t)rows, l, add);
    Py_DECREF(l);
    int ok = r ? 0 : -1;
    if (!r) py_error();
    Py_XDECREF(r);
    LEAVE;
    return ok;
}

int pdl_set(pdl_program *p, const char *pred, size_t rows, const pdl_column *cols, int ncols) {
    return put(p, pred, rows, cols, ncols, 0);
}

int pdl_add(pdl_program *p, const char *pred, size_t rows, const pdl_column *cols, int ncols) {
    return put(p, pred, rows, cols, ncols, 1);
}

int pdl_run(pdl_program *p) {
    ENTER;
    PyObject *r = PyObject_CallMethod(capi, "run", "l", p->handle);
    int ok = r ? 0 : -1;
    if (!r) py_error();
    Py_XDECREF(r);
    LEAVE;
    return ok;
}

double pdl_seconds(pdl_program *p) {
    ENTER;
    PyObject *r = PyObject_CallMethod(capi, "seconds", "l", p->handle);
    double s = r ? PyFloat_AsDouble(r) : -1.0;
    if (!r) py_error();
    Py_XDECREF(r);
    LEAVE;
    return s;
}

long pdl_count(pdl_program *p, const char *pred) {
    ENTER;
    PyObject *r = PyObject_CallMethod(capi, "count", "ls", p->handle, pred);
    long n = r ? PyLong_AsLong(r) : -1;
    if (!r) py_error();
    Py_XDECREF(r);
    LEAVE;
    return n;
}

long pdl_get(pdl_program *p, const char *pred, const pdl_column *cols, int ncols, size_t capacity) {
    ENTER;
    PyObject *l = specs(cols, ncols);
    PyObject *r = PyObject_CallMethod(capi, "get", "lsnO", p->handle, pred, (Py_ssize_t)capacity, l);
    Py_DECREF(l);
    long n = r ? PyLong_AsLong(r) : -1;
    if (!r) py_error();
    Py_XDECREF(r);
    LEAVE;
    return n;
}
