/* hello.c - pdl from C: shortest paths over a graph kept as an array of structs, and the
   connected regions of a grid map kept as a plain array. */
#include <stdio.h>
#include <stdint.h>
#include "pdl.h"

typedef struct { int32_t from, to; float cost; uint8_t color; } Road;   /* color: not used */
typedef struct { uint16_t town; float dist; } Answer;

int main(void) {
    if (pdl_init(NULL, NULL) < 0) { fprintf(stderr, "%s\n", pdl_error()); return 1; }
    pdl_program *p = pdl_open(
        "dist(T, min(D)) :- home(T), D = 0.0.\n"
        "dist(B, min(D)) :- dist(A, D0), road(A, B, C), D is D0 + C.\n", NULL);
    if (!p) { fprintf(stderr, "%s\n", pdl_error()); return 1; }
    Road roads[] = { {0, 1, 2.5f, 7}, {1, 2, 1.0f, 7}, {0, 2, 4.0f, 7}, {2, 3, 0.5f, 7} };
    pdl_column rc[] = { PDL_FIELD(roads, from, PDL_I32), PDL_FIELD(roads, to, PDL_I32), PDL_FIELD(roads, cost, PDL_F32) };
    int32_t home = 0;
    pdl_column hc[] = { { &home, PDL_I32, 0, 0, 0 } };   /* stride 0: one value */
    if (pdl_set(p, "road", 4, rc, 3) < 0 || pdl_set(p, "home", 1, hc, 1) < 0 || pdl_run(p) < 0) {
        fprintf(stderr, "%s\n", pdl_error()); return 1;
    }
    Answer out[8];
    pdl_column oc[] = { PDL_FIELD(out, town, PDL_U16), PDL_FIELD(out, dist, PDL_F32) };
    long n = pdl_get(p, "dist", oc, 2, 8);
    for (long i = 0; i < n; i++) printf("town %u at %.2f\n", out[i].town, out[i].dist);
    /* a faster road: replace the facts, run again */
    roads[2].cost = 1.0f;
    pdl_set(p, "road", 4, rc, 3);
    n = pdl_get(p, "dist", oc, 2, 8);   /* (runs first: the facts changed) */
    for (long i = 0; i < n; i++)   /* (rows come in no set order) */
        if (out[i].town == 3) printf("after the new road: town 3 at %.2f\n", out[i].dist);
    pdl_close(p);

    /* the regions of a 6 x 4 map (1: land), cells stored row by row: x, y are index columns */
    uint8_t land[4][6] = { {1, 1, 0, 0, 1, 1}, {1, 0, 0, 0, 0, 1}, {0, 0, 1, 1, 0, 0}, {1, 0, 1, 1, 0, 1} };
    pdl_program *g = pdl_open(
        "land(X, Y) :- map(X, Y, 1).\n"
        "region(X, Y, min(L)) :- land(X, Y), L is Y * 100 + X.\n"
        "region(X2, Y, min(L)) :- region(X, Y, L), land(X2, Y), X2 is X + 1.\n"
        "region(X2, Y, min(L)) :- region(X, Y, L), land(X2, Y), X is X2 + 1.\n"
        "region(X, Y2, min(L)) :- region(X, Y, L), land(X, Y2), Y2 is Y + 1.\n"
        "region(X, Y2, min(L)) :- region(X, Y, L), land(X, Y2), Y is Y2 + 1.\n"
        "regions(sum(N)) :- region(X, Y, L), L is Y * 100 + X, N = 1.\n", "cpu");
    pdl_column mc[] = { PDL_GRID_X(6), PDL_GRID_Y(6), PDL_ARRAY(&land[0][0], PDL_U8) };
    pdl_set(g, "map", 24, mc, 3);
    int64_t regions = 0;
    pdl_column cc[] = { PDL_ARRAY(&regions, PDL_I64) };
    if (pdl_get(g, "regions", cc, 1, 1) < 0) { fprintf(stderr, "%s\n", pdl_error()); return 1; }
    printf("%lld regions of land\n", (long long)regions);
    pdl_close(g);
    pdl_finish();
    return 0;
}
