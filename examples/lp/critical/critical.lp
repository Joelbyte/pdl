% (max, +): critical path of a project (earliest finish times in a precedence DAG).
%! app critical.view
task(design,3). task(build,5). task(test,2). task(docs,4). task(ship,1).
after(build,design). after(test,build). after(docs,design). after(ship,test). after(ship,docs).
:- table finish(_, max).
finish(T,F) :- task(T,D), \+ has_pred(T), F = D.
finish(T,F) :- task(T,D), after(T,P), finish(P,F0), F is F0 + D.
has_pred(T) :- after(T,_).
:- table makespan(max).
makespan(F) :- finish(_,F).
:- show(finish/2).
:- show(makespan/1).
