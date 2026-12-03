% Several semirings and difference constraints in one program: a delivery van on a map.
%! app delivery.view


:- domain(dbm).
road(depot,a,2). road(a,b,3). road(depot,b,4). road(b,c,2). road(a,c,6).
place(X) :- road(X,_,_).
place(Y) :- road(_,Y,_).
% counting: the number of routes from the depot
:- table routes(_, sum).
routes(Y, N) :- road(depot, Y, _), N = 1.
routes(Z, N) :- routes(Y, N), road(Y, Z, _).
% (min, +): the shortest driving time
:- table fastest(_, min).
fastest(Y, D) :- road(depot, Y, D).
fastest(Z, D) :- fastest(Y, D0), road(Y, Z, D1), D is D0 + D1.
% difference bounds: arrival times when the van may wait up to 1 at every stop
arrive(depot, T) :- {T =:= 0}.
arrive(Y, T) :- arrive(X, T0), road(X, Y, D), {T - T0 >= D, T - T0 =< D + 1}.
% a constrained body, an ordinary head; then stratified negation
in_time(Y) :- arrive(Y, T), {T =< 5}.
late(Y) :- place(Y), Y \= depot, \+ in_time(Y).
:- show(routes/2). :- show(fastest/2). :- show(arrive/2). :- show(in_time/1). :- show(late/1).
