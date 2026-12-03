// hello.cpp - pdl from C++: facts from a vector of structs, answers into another.
#include <cstdint>
#include <cstdio>
#include <vector>
#include "pdl.hpp"

struct Road { std::int32_t from, to; float cost; };
struct Dist { std::uint16_t town; float dist; };

int main() {
    try {
        pdl::init();
        pdl::program p("dist(T, min(D)) :- home(T), D = 0.0.\n"
                       "dist(B, min(D)) :- dist(A, D0), road(A, B, C), D is D0 + C.\n");
        std::vector<Road> roads{{0, 1, 2.5f}, {1, 2, 1.0f}, {0, 2, 4.0f}, {2, 3, 0.5f}};
        std::int32_t home = 0;
        p.set("road", roads, &Road::from, &Road::to, &Road::cost);
        p.set_columns("home", 1, {pdl::constant(home)});
        std::vector<Dist> d;
        for (const Dist &x : p.get("dist", d, &Dist::town, &Dist::dist))
            std::printf("town %u at %.2f\n", x.town, x.dist);
        auto towns = p.rows<Dist>("dist", &Dist::town, pdl::skip);   // only the towns
        std::printf("%zu towns reached\n", towns.size());
        try {
            pdl::program bad("p(X :- q(X).");
        } catch (const pdl::error &e) {
            std::printf("a syntax error is an exception: %.40s...\n", e.what());
        }
    } catch (const pdl::error &e) {
        std::fprintf(stderr, "%s\n", e.what());
        return 1;
    }
    return 0;
}
