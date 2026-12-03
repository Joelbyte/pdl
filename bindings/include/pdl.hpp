// pdl.hpp - C++ bindings for pdl (header-only, over pdl.h).
//
// A relation is filled from a container of the program's own structs, one member pointer
// per column, and answers are read back the same way - no conversion code, no copies on the
// host (the engine reads the struct fields in place, with the struct's size as the stride):
//
//     struct Unit { int id; float x, y, z; std::uint16_t cell; };
//     std::vector<Unit> units = ...;
//
//     pdl::init();                                    // $PDL_PYTHON, $PDL_ROOT
//     pdl::program flow(source);                      // pdl source text; MPS if there is one
//     flow.set("unit", units, &Unit::id, &Unit::cell);  // unit(Id, Cell)
//     flow.run();
//
//     struct Step { std::int32_t cell; std::uint8_t dir; };
//     std::vector<Step> steps;
//     flow.get("arrow", steps, &Step::cell, &Step::dir);   // resized to the answers
//
// Columns without a container: pdl::column(pointer, stride), pdl::grid_x(w) / grid_y(w) (the
// cells of a w x h grid stored row by row), pdl::constant(value); then
// set_columns(pred, rows, {...}). pdl::skip leaves an answer column out.
//
// Errors (pdl's parse errors included) are pdl::error exceptions. Build and link as for
// pdl.h (C++17).
#ifndef PDL_HPP
#define PDL_HPP

#include <cstdint>
#include <initializer_list>
#include <iterator>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

#include "pdl.h"

namespace pdl {

struct error : std::runtime_error {
    explicit error(const std::string &what) : std::runtime_error(what) {}
};

template <class T> struct type_of;   // the pdl_type of a C++ element type
template <> struct type_of<std::int8_t>   { static constexpr pdl_type value = PDL_I8; };
template <> struct type_of<std::int16_t>  { static constexpr pdl_type value = PDL_I16; };
template <> struct type_of<std::int32_t>  { static constexpr pdl_type value = PDL_I32; };
template <> struct type_of<std::int64_t>  { static constexpr pdl_type value = PDL_I64; };
template <> struct type_of<std::uint8_t>  { static constexpr pdl_type value = PDL_U8; };
template <> struct type_of<std::uint16_t> { static constexpr pdl_type value = PDL_U16; };
template <> struct type_of<std::uint32_t> { static constexpr pdl_type value = PDL_U32; };
template <> struct type_of<std::uint64_t> { static constexpr pdl_type value = PDL_U64; };
template <> struct type_of<float>         { static constexpr pdl_type value = PDL_F32; };
template <> struct type_of<double>        { static constexpr pdl_type value = PDL_F64; };
template <> struct type_of<bool>          { static constexpr pdl_type value = PDL_U8; };
#if defined(__APPLE__) || defined(_WIN32)   // (long is a distinct type from int64_t there)
template <> struct type_of<long>          { static constexpr pdl_type value = sizeof(long) == 8 ? PDL_I64 : PDL_I32; };
template <> struct type_of<unsigned long> { static constexpr pdl_type value = sizeof(long) == 8 ? PDL_U64 : PDL_U32; };
#endif

inline void check(long r) {
    if (r < 0) throw error(pdl_error());
}

inline void init(const char *python = nullptr, const char *root = nullptr) { check(pdl_init(python, root)); }

// ---------------------------------------------------------------- columns
struct skip_t {};
constexpr skip_t skip{};   // an answer column left out

template <class S, class M>
pdl_column field(const S *rows, M S::*m) {
    static_assert(std::is_arithmetic_v<M>, "a column is a number field");
    return pdl_column{rows ? static_cast<const void *>(&(rows->*m)) : nullptr, type_of<std::remove_cv_t<M>>::value,
                      static_cast<std::ptrdiff_t>(sizeof(S)), 0, 0};
}
template <class S>
pdl_column field(const S *, skip_t) { return pdl_column{nullptr, PDL_I64, 0, 0, 0}; }

template <class T>
pdl_column column(const T *data, std::ptrdiff_t stride = sizeof(T)) {
    return pdl_column{data, type_of<std::remove_cv_t<T>>::value, stride, 0, 0};
}
template <class T>
pdl_column constant(const T &value) { return pdl_column{&value, type_of<std::remove_cv_t<T>>::value, 0, 0, 0}; }
inline pdl_column grid_x(std::int64_t w) { return pdl_column{nullptr, PDL_INDEX, 0, 1, w}; }
inline pdl_column grid_y(std::int64_t w) { return pdl_column{nullptr, PDL_INDEX, 0, w, 0}; }
inline pdl_column index(std::int64_t div = 1, std::int64_t mod = 0) { return pdl_column{nullptr, PDL_INDEX, 0, div, mod}; }

// ---------------------------------------------------------------- programs
class program {
    pdl_program *p_ = nullptr;
    explicit program(pdl_program *p) : p_(p) {
        if (!p_) throw error(pdl_error());
    }

  public:
    explicit program(const std::string &source, const char *device = nullptr)
        : program(pdl_open(source.c_str(), device)) {}
    static program file(const std::string &path, const char *device = nullptr) {
        return program(pdl_open_file(path.c_str(), device));
    }
    program(program &&o) noexcept : p_(std::exchange(o.p_, nullptr)) {}
    program &operator=(program &&o) noexcept {
        if (this != &o) {
            pdl_close(p_);
            p_ = std::exchange(o.p_, nullptr);
        }
        return *this;
    }
    program(const program &) = delete;
    program &operator=(const program &) = delete;
    ~program() { pdl_close(p_); }

    // facts of pred from a container of structs (vector, array, span: data() and size()),
    // one member pointer per column; set replaces, add extends
    template <class C, class... M>
    program &set(const char *pred, const C &rows, M... members) {
        pdl_column cols[] = {field(std::data(rows), members)...};
        check(pdl_set(p_, pred, std::size(rows), cols, sizeof...(M)));
        return *this;
    }
    template <class C, class... M>
    program &add(const char *pred, const C &rows, M... members) {
        pdl_column cols[] = {field(std::data(rows), members)...};
        check(pdl_add(p_, pred, std::size(rows), cols, sizeof...(M)));
        return *this;
    }
    program &set_columns(const char *pred, std::size_t rows, std::initializer_list<pdl_column> cols) {
        check(pdl_set(p_, pred, rows, cols.begin(), static_cast<int>(cols.size())));
        return *this;
    }

    program &run() {
        check(pdl_run(p_));
        return *this;
    }
    double seconds() const { return pdl_seconds(p_); }
    long count(const char *pred) {
        long n = pdl_count(p_, pred);
        check(n);
        return n;
    }

    // the answers of pred into a container of structs (resized to their number), one member
    // pointer (or pdl::skip) per column
    template <class C, class... M>
    C &get(const char *pred, C &out, M... members) {
        long n = count(pred);
        out.resize(static_cast<std::size_t>(n));
        pdl_column cols[] = {field(out.data(), members)...};
        check(pdl_get(p_, pred, cols, sizeof...(M), out.size()));
        return out;
    }
    template <class S, class... M>
    std::vector<S> rows(const char *pred, M... members) {
        std::vector<S> out;
        get(pred, out, members...);
        return out;
    }
    // the answers into existing columns (capacity rows at most); returns how many
    long get_columns(const char *pred, std::size_t capacity, std::initializer_list<pdl_column> cols) {
        long n = pdl_get(p_, pred, cols.begin(), static_cast<int>(cols.size()), capacity);
        check(n);
        return n;
    }
};

}   // namespace pdl
#endif
