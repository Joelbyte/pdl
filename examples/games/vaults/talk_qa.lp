% talk_qa.lp - questions answered from what a character knows, for talk_core.lp: a line is read
% as a small logical form, answered by querying the character's knowledge, and the answer's
% reasons are the proof - the facts and rules that made it true - put into words.
%
%   knowledge  facts f(T) about entities: prop(E, Attr), rel(E, Rel, E2), isa(E, Class),
%              not(T) for exceptions; rules d(T, Reasons) :- ... derive more, Reasons the
%              facts they rest on. Kinds pass on to their members (isa), unless an exception
%              says otherwise. k(T, Reasons): known, and why.
%   reading    the kind of question (yes/no, why, where, what, who; "tell me about"), its
%              subject (a thing named, "you", "I", "here", or "it" - what we were talking
%              about), a property (dangerous, lonely, ...) or a relation (has, likes, ...)
%              and its object: lf/1, e.g. yn(prop(shop, dangerous)), why(rel(self, likes, cat)),
%              describe(warden); "and the rats?" asks the last question of something else
%   answer     yes, with the reasons; no, with the opposite and its reasons (an antonym, an
%              exception); "why?" one step down the last answer's proof; not known - a
%              character's own line about the thing, else it says it cannot say
%   words      each fact said by its own sentence (says/2) or made from the parts: the
%              entity's name (name/3, plural/1), the verb's forms (verb/3), agreement, "not"
%
% A character gives the facts (f/1, d/2 rules), names, sentences and its voice (voice/3: how
% it says yes, no, "I cannot say"); talk_common.lp holds what any character knows.

:- dynamic f/1, d/2, name/3, plural/1, says/2, says_not/2, here_is/1, here_w/1, voice/3, about/1, claimed/1.
:- dynamic guarded/2, attr_word/2, verb/3, maybe/2, thinks/2, antonym/2, recent/2, male/1, female/1, last_q/1, pname/1, scale/3.

% ---------------------------------------------------------------- what is known, and why
isa_t(X, C) :- f(isa(X, C)).
isa_t(X, C) :- f(isa(X, B)), isa_t(B, C).
k(T, []) :- f(T).
k(T, R) :- d(T, R).
k(prop(X, A), [isa(X, C), prop(C, A)]) :- isa_t(X, C), k(prop(C, A), _), \+ f(not(prop(X, A))).
k(rel(X, R, Y), [isa(X, C), rel(C, R, Y)]) :- isa_t(X, C), k(rel(C, R, Y), _), \+ f(not(rel(X, R, Y))).
k(isa(X, C), []) :- isa_t(X, C), \+ f(isa(X, C)).
% what is known false: an exception, or the opposite property
kn(T, []) :- f(not(T)).
kn(prop(X, A), [prop(X, B)]) :- opposite(A, B), k(prop(X, B), _).
kn(rel(X, R, Y), [rel(X, R2, Y)]) :- opposite(R, R2), k(rel(X, R2, Y), _).
opposite(A, B) :- antonym(A, B).
opposite(A, B) :- antonym(B, A).
% the shortest proof
klen(T, L, R) :- k(T, R), length(R, L).
kmin(T, L) :- k(T, _), aggregate_all(min(L2), klen(T, L2, _), L).
kkey(T, K, R) :- kmin(T, L), klen(T, L, R), term_to_atom(R, K).
best(T, R) :- kkey(T, _, _), aggregate_all(min(K), kkey(T, K, _), K0), kkey(T, K0, R).

% ---------------------------------------------------------------- reading a question
wh_q(K) :- sense(_, wh(K)).
any_wh :- wh_q(_).
clause_first(C, J) :- clause(C), C > 0, aggregate_all(min(J2), clause_of(J2, C), J).
lead_word(J) :- clause_first(_, J).
lead_word(J) :- clause_first(_, J0), tok(J0, W), filler(W), J is J0 + 1.
filler(and). filler(so). filler(but). filler(well). filler(oh). filler(then). filler(hey). filler(hm). filler(um).
filler(also). filler(now). filler(okay). filler(ok).
yn_form :- lead_word(J), sense(J, aux).
qt(why) :- wh_q(why).
qt(where) :- wh_q(where), \+ wh_q(why).
qt(who) :- wh_q(who), \+ wh_q(why), \+ wh_q(where).
qt(what) :- wh_q(what), \+ wh_q(why), \+ wh_q(where), \+ wh_q(who).
qt(what) :- wh_q(which), \+ wh_q(why), \+ wh_q(where), \+ wh_q(who), \+ wh_q(what).
qt(how) :- wh_q(how), \+ wh_q(why), \+ wh_q(where), \+ wh_q(who), \+ wh_q(what).
qt(yn) :- \+ any_wh, yn_form.
qt(yn) :- \+ any_wh, asked.
qt(yn) :- \+ any_wh, attr(_), \+ sense(_, tell_w).        % ("must be lonely": a statement asking to be told)
qt(tell) :- \+ any_wh, sense(_, tell_w).                   % ("tell me about the warden")
qt(tell) :- wh_q(what), sense(_, about_w).                 % ("what about the ember")
% what is named: things, the character, the player, here, and "it" (what we were talking of)
m(I, E) :- sense(I, thing(E)).
m(I, E) :- sense(I, topic(E)).
m(I, X) :- sense(I, item(X)), ware(X).
m(I, self) :- sense(I, you), tok(I, W), \+ poss_word(W).
m(I, player) :- sense(I, me), tok(I, W), \+ poss_word(W), \+ taken_me(I).
taken_me(I) :- tok(I, _), J is I - 1, tok(J, W), me_taker(W).   % ("tell me about ...": not about me)
me_taker(tell). me_taker(show). me_taker(give). me_taker(let). me_taker(teach). me_taker(remind). me_taker(help).
m(I, P) :- tok(I, W), here_word(W), here_is(P).
m(I, E) :- tok(I, W), it_word(W), ref(W, E), \+ poss_noun(I).
poss_noun(I) :- tok(I, W), poss_pron(W), J is I + 1, noun_at(J).   % ("his lantern": the lantern, not him)
noun_at(J) :- sense(J, thing(_)).
noun_at(J) :- sense(J, topic(_)).
noun_at(J) :- sense(J, item(_)).
pron(he, male). pron(him, male). pron(his, male). pron(she, female). pron(her, female). pron(hers, female).
pron(it, thing). pron(its, thing). pron(they, many). pron(them, many). pron(their, many). pron(those, many).
pron(these, many). pron(that, any). pron(this, any). pron(there, any).
fits(E, male) :- recent(E, _), male(E).
fits(E, female) :- recent(E, _), female(E).
fits(E, thing) :- recent(E, _), \+ male(E), \+ female(E), \+ plural(E).
fits(E, many) :- recent(E, _), plural(E).
fits(E, any) :- recent(E, _).
fits(E, male) :- recent(E, _), \+ male(E), \+ female(E), animal_like(E), \+ some_male.   % ("he" for the cat)
fits(E, female) :- recent(E, _), \+ female(E), animal_like(E), \+ some_female.
fits(E, many) :- recent(E, _), \+ plural(E), \+ some_many.
some_male :- recent(E, _), male(E).
some_female :- recent(E, _), female(E).
some_many :- recent(E, _), plural(E).
animal_like(E) :- recent(E, _), isa_t(E, animal).
animal_like(E) :- recent(E, _), isa_t(E, person).
ref_t(W, E, T) :- tok(_, W), pron(W, K), fits(E, K), recent(E, T).
ref_last(W, T) :- ref_t(W, _, _), aggregate_all(max(T2), ref_t(W, _, T2), T).
ref(W, E) :- center(W, E).
ref(W, E) :- \+ centered(W), ref_last(W, T), aggregate_all(min(E2), ref_t(W, E2, T), E).
last_subj(E) :- last_q(F), F = yn(T), arg(1, T, E).
last_subj(E) :- last_q(F), F = why(T), arg(1, T, E).
last_subj(E) :- last_q(F), functor(F, N, 1), center_f(N), arg(1, F, E).
last_subj(E) :- last_q(F), F = value(E, _).
last_subj(E) :- last_q(F), F = compare(_, E, _).
center_f(where). center_f(describe). center_f(opinion). center_f(name_of).
fitsg(E, male) :- last_subj(E), male(E).
fitsg(E, female) :- last_subj(E), female(E).
fitsg(E, thing) :- last_subj(E), \+ male(E), \+ female(E), \+ plural(E).
fitsg(E, many) :- last_subj(E), plural(E).
fitsg(E, any) :- last_subj(E).
center(W, E) :- tok(_, W), pron(W, K), last_subj(E), atom(E), \+ person(E), fitsg(E, K).
centered(W) :- center(W, _).
ref(W, E) :- tok(_, W), it_word(W), \+ centered(W), \+ ref_last(W, _), about(E).
poss_word(your). poss_word(yours). poss_word(my). poss_word(mine). poss_word(thy). poss_word(thine). poss_word(ur).
here_word(here). here_word(place).
here_word(W) :- here_w(W).   % (the character's own word for where it stands - Brannoc's shop: brannoc_world.lp)
it_word(it). it_word(that). it_word(this). it_word(he). it_word(she). it_word(him). it_word(her).
it_word(they). it_word(them). it_word(those). it_word(these). it_word(there). it_word(its). it_word(his). it_word(their).
person(self). person(player).
% verbs: the lexicon's senses that are relations
vb(I, has) :- sense(I, have_w), \+ lead_word(I).   % ("have you ...": asking, not having)
vb(I, likes) :- sense(I, like_w), \+ looks_before(I).
looks_before(I) :- tok(I, _), J is I - 1, tok(J, W), look_w(W).
look_w(look). look_w(looks). look_w(looked). look_w(feel). look_w(sound). look_w(seem).
vb(I, wants) :- sense(I, want_w).
vb(I, R) :- sense(I, rel(R)).
any_vb :- vb(_, _).
vb_at(I) :- aggregate_all(min(J), vb(J, _), I).
the_vb(R) :- vb_at(I), aggregate_all(min(R2), vb(I, R2), R).
attr(A) :- aggregate_all(min(J), sense(J, prop(_)), I), aggregate_all(min(A2), sense(I, prop(A2)), A).
% the subject: the first thing named before the verb (or at all); the object: the first after
subj_at(I, E) :- vb_at(V), m(I, E), I < V.
subj_at(I, E) :- \+ any_vb, attr(_), m(I, E).
subj_at(I, E) :- bare, m(I, E), \+ person(E).                    % ("what do you dream about": the dreams)
subj_at(I, E) :- bare, m(I, E), person(E), \+ thing_named.
thing_named :- m(_, E), \+ person(E).
subj_i(I) :- aggregate_all(min(J), subj_at(J, _), I).
subj(E) :- subj_i(I), aggregate_all(min(E2), subj_at(I, E2), E).
obj_at(I, E) :- vb_at(V), m(I, E), I > V.
obj_i(I) :- aggregate_all(min(J), obj_at(J, _), I).
obj(E) :- obj_i(I), aggregate_all(min(E2), obj_at(I, E2), E).
any_subj :- subj(_).
% ellipsis: "and the rats?", "what about you?" - the last question, of another thing
bare :- \+ attr(_), \+ any_vb.
ellipsis :- bare, tok(1, and), subj(_).
ellipsis :- bare, tok(1, what), tok(2, about), subj(_).
ellipsis :- bare, tok(1, how), tok(2, about), subj(_).
% the logical forms, each with a rank (the lowest is read)
lf_c(1, F) :- ellipsis, subj(E), last_q(L), L = where(_), F = where(E).
lf_c(1, F) :- ellipsis, subj(E), last_q(L), L = value(_, M), F = value(E, M).
lf_c(1, yn(T)) :- ellipsis, subj(E), claimed(prop(_, A)), T = prop(E, A), \+ last_where.
last_where :- last_q(L), functor(L, N, _), where_value(N).
where_value(where). where_value(value).
lf_c(1, yn(T)) :- ellipsis, subj(E), claimed(rel(S, R, _)), person(S), E \== S, T = rel(S, R, E).
lf_c(1, yn(T)) :- ellipsis, subj(E), claimed(rel(S, R, O)), \+ person(S), T = rel(E, R, O).
lf_c(2, why_last) :- qt(why), \+ attr(_), \+ any_vb, \+ subj_named.   % ("why?", "why not?": of the last answer)
subj_named :- subj_at(I, _), tok(I, W), \+ it_word(W).
lf_c(2, why(prop(S, A))) :- qt(why), subj(S), attr(A).
lf_c(2, why(rel(S, R, O))) :- qt(why), subj(S), the_vb(R), obj(O).
lf_c(3, yn(prop(S, A))) :- qt(yn), subj(S), attr(A).
lf_c(3, yn(prop(S, A))) :- qt(how), subj(S), attr(A), \+ measure(_).   % ("how dangerous is it?")
measure(age) :- qt(how), tok(J, how), tok(K, W), K is J + 1, measure_w(W, age).
measure(M) :- qt(how), tok(J, how), tok(K, W), K is J + 1, measure_w(W, M).
measure_w(old, age). measure_w(big, size). measure_w(large, size). measure_w(tall, size). measure_w(deep, depth).
measure_w(long, duration). measure_w(far, distance). measure_w(heavy, weight).
lf_c(2, value(S, M)) :- measure(M), subj(S).
level_n(N) :- sense(_, ord(N)).
level_n(N) :- tok(I, W), level_w(W), J is I + 1, tok(J, X), atom_number(X, N), integer(N).
level_n(N) :- tok(I, W), level_w(W), J is I + 1, sense(J, num(N)).
level_n(N) :- tok(_, W), atom_concat(lvl, X, W), atom_number(X, N), integer(N).
level_w(level). level_w(lvl). level_w(floor). level_w(levels).
other_thing :- m(_, E), concrete(E), E \== stairs, E \== vaults.
lf_c(1, who_rel(on_level, N)) :- level_n(N), \+ other_thing, \+ any_wh_where, \+ sup(_).
lf_c(1, yn(rel(S, on_level, N))) :- level_n(N), qt(yn), subj(S), other_thing.
any_wh_where :- wh_q(where).
lf_c(2, value(S, age)) :- sense(_, w(age)), owner(_, S).                 % ("what is your age")
count_w(W) :- qt(how), tok(J, how), tok(K, many), K is J + 1, tok(L, W), L is K + 1.
lf_c(2, count(W)) :- count_w(W).
% which is the worst, is X worse than Y, which is stronger, X or Y
sup(A) :- sense(_, sup(A)).
sup(A) :- tok(J, most), sense(K, prop(A)), K is J + 1.
cmp(A) :- sense(_, cmp(A)).
cmp(A) :- tok(J, more), sense(K, prop(A)), K is J + 1.
two(E1, E2) :- m(I, E1), m(J, E2), I < J, E1 \== E2, \+ person(E1), \+ person(E2), concrete(E1), concrete(E2).
concrete(E) :- m(_, E), name(E, _, _).   % (a thing with a name, not a topic of talk)
lf_c(1, compare(A, E1, E2)) :- cmp(A), two(E1, E2).
lf_c(1, compare(A, E1, E2)) :- sup(A), two(E1, E2), sense(_, w(or)).
% "is the warden the worst of them?": is it the top of its kind
lf_c(1, is_top(A, E)) :- sup(A), qt(yn), subj(E), \+ two(_, _), \+ person(E), isa_t(E, monsters).
lf_c(2, superlative(A, C)) :- sup(A), \+ two(_, _), kind_named(C), \+ top_asked.
top_asked :- sup(_), qt(yn), subj(E), \+ person(E), isa_t(E, monsters).
lf_c(2, superlative(A, monsters)) :- sup(A), \+ two(_, _), \+ kind_named(_), \+ top_asked.
kind_named(C) :- m(_, C), f(isa(_, C)).
lf_c(3, yn(rel(S, R, O))) :- qt(yn), subj(S), the_vb(R), obj(O).
lf_c(4, where(S)) :- qt(where), subj(S), \+ heard_from.
heard_from :- sense(_, w(V)), src_verb(V).   % ("where did you hear that?": a source - talk_know.lp's)
src_verb(hear). src_verb(heard). src_verb(learn). src_verb(learned). src_verb(learnt). src_verb(read).
lf_c(4, what_rel(S, R)) :- qt(what), subj(S), the_vb(R), \+ obj(_).
lf_c(4, what_rel(S, R)) :- qt(who), subj(S), the_vb(R), \+ obj(_).
lf_c(4, who_rel(R, O)) :- qt(who), \+ any_subj, the_vb(R), obj(O).
lf_c(4, who_rel(R, O)) :- qt(what), \+ any_subj, the_vb(R), obj(O).
lf_c(4, opinion(O)) :- the_vb(thinks), obj(O).
owner(I, self) :- tok(I, W), your_word(W).
owner(I, player) :- tok(I, W), my_word(W).
owner(I, E) :- tok(I, W), pron(W, _), ref(W, E), poss_pron(W).
your_word(your). your_word(ur). your_word(thy). your_word(yer). my_word(my). my_word(mine).
poss_pron(his). poss_pron(her). poss_pron(its). poss_pron(their).
lf_c(2, name_of(E)) :- sense(J, name_w), owner(I, E), I < J, \+ owned_after(I).
lf_c(2, name_of(E)) :- sense(J, name_w), owner(I, _), owned(I, E), I < J.
owned(I, E) :- owner(I, _), K is I + 1, m(K, E), \+ person(E).
owned(I, E) :- owner(I, _), K is I + 1, tok(K, W), atom_concat(W0, s, W), atom_concat(W0, '\'s', W2), W2 \== W, m(K, E).
owned_after(I) :- owned(I, _).
lf_c(2, name_of(E)) :- sense(_, name_w), wh_q(what), \+ owner(_, _), subj(E), \+ person(E).
lf_c(5, describe(S)) :- qt(what), subj(S), bare.
lf_c(5, describe(S)) :- qt(who), subj(S), bare.
lf_c(5, describe(S)) :- qt(tell), subj(S), bare.
lf_c(6, describe(S)) :- qt(yn), subj(S), bare, \+ ellipsis, ntoks(N), N =< 3.          % ("kobolds?", "the warden?")
lf_c(6, ask_of(S)) :- qt(yn), subj(S), bare, \+ ellipsis, ntoks(N), N > 3.               % ("did he dig the vaults himself?")
lf_c(7, ask_of(S)) :- qt(what), subj(S), bare, told(S), \+ qt(tell).                       % (asked again, of something else)
% the fact about it that shares the most words with the question: said as it is, else "I don't know"
q_word(W) :- tok(_, W0), word_as(W0, W), atom_length(W, L), L >= 4, \+ it_word(W), \+ q_dull(W), \+ q_subj_w(W).
q_subj_w(W) :- q_now(ask_of(S)), m(K, S), tok(K, W0), word_as(W0, W).   % (the thing asked of: in every fact of it, no match)
q_dull(W) :- tok(_, W0), word_as(W0, W), dull_q(W).
dull_q(W) :- stop_w(W, dull).   % (talk_words.lp)
q_stem(W, St) :- q_word(W), atom_length(W, L), L >= 6, atom_concat(St, ing, W).
q_stem(W, St) :- q_word(W), atom_length(W, L), L >= 5, atom_concat(St, ed, W).
q_stem(W, St) :- q_word(W), atom_length(W, L), L >= 5, atom_concat(St, s, W).
q_stem(W, W) :- q_word(W).
of_fact(S, F, T) :- q_now(ask_of(S)), f(F), arg(1, F, S), says(F, T).
of_fact(S, F, T) :- q_now(ask_of(S)), d(F, _), arg(1, F, S), says(F, T).
hit(F, W) :- of_fact(_, F, T), q_stem(W, St), string_lower(T, Lo), sub_string(Lo, _, _, _, St).
hits(F, N) :- of_fact(_, F, _), aggregate_all(count, hit(F, _), N), N > 0.
best_hit(F) :- aggregate_all(max(N), hits(_, N), N0), aggregate_all(min(K), (hits(F2, N0), term_to_atom(F2, K)), K0), hits(F, N0), term_to_atom(F, K0).
piece(lead, 0, pos, F) :- q_now(ask_of(_)), best_hit(F), k(F, _).
ans_text(T) :- q_now(ask_of(_)), body(T).
ans_text(T) :- q_now(ask_of(S)), \+ any_piece, S \== self, pick_voice(unsure, T).
ans_text(T) :- q_now(ask_of(self)), \+ any_piece, pick_voice(personal, T).
lf_rank(R) :- aggregate_all(min(K), lf_c(K, _), R).
lf(F) :- lf_rank(R), aggregate_all(min(K), (lf_c(R, F2), term_to_atom(F2, K)), K0), lf_c(R, F), term_to_atom(F, K0).
lf_subj(F, S) :- lf_c(_, F), F = yn(T), arg(1, T, S).
lf_subj(F, S) :- lf_c(_, F), F = why(T), arg(1, T, S).
lf_subj(F, S) :- lf_c(_, F), functor(F, N, 1), N \== yn, N \== why, arg(1, F, S).
lf_subj(F, S) :- lf_c(_, F), F = what_rel(S, _).
lf_subj(F, O) :- lf_c(_, F), F = who_rel(_, O).
lf_subj(F, S) :- lf_c(_, F), F = value(S, _).
lf_subj(F, S) :- lf_c(_, F), F = name_of(S).
lf_subj(F, S) :- lf_c(_, F), F = compare(_, S, _).

% ---------------------------------------------------------------- the answer: pieces to say
% piece(Role, Key, Polarity, Fact): a lead (what is so) and reasons (why), in Key order
q_now(F) :- lf(F), qa_on.
verdict(yes) :- q_now(yn(T)), k(T, _).
verdict(no) :- q_now(yn(T)), \+ k(T, _), kn(T, _).
verdict(unknown) :- q_now(yn(T)), \+ k(T, _), \+ kn(T, _).
asserted(T) :- q_now(yn(T)), k(T, _).
asserted(T) :- q_now(why(T)), k(T, _).
denied(T) :- q_now(yn(T)), \+ k(T, _), kn(T, _).
denied(T) :- q_now(why(T)), \+ k(T, _), kn(T, _).
nbest(T, R) :- denied(T), aggregate_all(min(K), (kn(T, R2), term_to_atom(R2, K)), K0), kn(T, R), term_to_atom(R, K0).
piece(lead, 0, pos, T) :- asserted(T), best(T, []).
piece(reason, J, pos, F) :- asserted(T), best(T, R), \+ inherited(T, _, _), nth1(J, R, F).
inherited(T, C, T2) :- asserted(T), best(T, [isa(X, C), T2]), arg(1, T, X), arg(1, T2, C).
piece(reason, 1, pos, like(C, T)) :- inherited(T, C, _).
piece(reason, 2, pos, F) :- inherited(T, _, _), arg(1, T, X), colour(X, F), F \== T.
colour(X, F) :- inherited(T, _, _), arg(1, T, X), aggregate_all(min(K), colour_k(X, K, _), K0), colour_k(X, K0, F).
colour_k(X, K, F) :- inherited(T, _, _), arg(1, T, X), f(F), arg(1, F, X), says(F, _), F \== T, term_to_atom(F, K).
piece(lead, 0, neg, T) :- denied(T), nbest(T, []).
piece(lead, 0, pos, F) :- denied(T), nbest(T, [F]), best(F, _).
piece(reason, J, pos, F) :- denied(T), nbest(T, [F0]), best(F0, R), nth1(J, R, F).
piece(reason, 1, pos, F) :- denied(T), nbest(T, []), arg(1, T, X), colour_d(X, F).   % (no, and something true of it)
colour_d(X, F) :- denied(T), nbest(T, []), arg(1, T, X), \+ says_not(T, _), aggregate_all(min(K), colour_dk(X, K, _), K0), colour_dk(X, K0, F).
colour_dk(X, K, F) :- denied(T), arg(1, T, X), f(F), arg(1, F, X), says(F, _), term_to_atom(F, K).
% "why?" again: one step down the last answer's proof
deeper(I, F, R2) :- q_now(why_last), claimed(T), best(T, R), nth1(I, R, F), best(F, R2), R2 \== [].
piece(reason, 1, pos, F) :- q_now(why_last), claimed(more(E1, _, _)), k(F, _), F = rel(E1, on_level, _).
piece(reason, 2, pos, F) :- q_now(why_last), claimed(more(_, _, E2)), k(F, _), F = rel(E2, on_level, _).
has_deeper :- deeper(_, _, _).
piece(reason, K, pos, G) :- deeper(I, _, R2), nth1(J, R2, G), K is I * 100 + J.
% where, what, who
piece(lead, K, pos, rel(S, R, O)) :- q_now(where(S)), place_rel(R), k(rel(S, R, O), _), term_to_atom(O, K).
place_rel(on_level). place_rel(lives_in). place_rel(in). place_rel(under). place_rel(beside).
piece(lead, K, pos, rel(S, R, O)) :- q_now(what_rel(S, R)), k(rel(S, R, O), _), term_to_atom(O, K).
piece(lead, K, pos, rel(S, R, O)) :- q_now(who_rel(R, O)), k(rel(S, R, O), _), term_to_atom(S, K).
piece(lead, 0, pos, rel(self, likes, O)) :- q_now(opinion(O)), k(rel(self, likes, O), _).
piece(lead, 0, pos, rel(self, dislikes, O)) :- q_now(opinion(O)), k(rel(self, dislikes, O), _).
% a measure: a fact of it (his age, the depth of the vaults)
piece(lead, 0, pos, rel(S, M, V)) :- q_now(value(S, M)), best_v(S, M, V).
piece(lead, 0, pos, prop(S, A)) :- q_now(value(S, M)), \+ best_v(S, M, _), measure_attr(M, A), k(prop(S, A), _).   % ("how big": big)
measure_attr(size, big). measure_attr(age, old). measure_attr(depth, deep). measure_attr(distance, far).
best_v(S, M, V) :- q_now(value(S, M)), aggregate_all(min(K), (k(rel(S, M, V2), _), term_to_atom(V2, K)), K0), k(rel(S, M, V), _), term_to_atom(V, K0).
% how many: a fact whose value is that many of the kind named ("how many levels": levels(5))
counted(F, K) :- f(F), functor(F, rel, 3), arg(3, F, V), compound(V), functor(V, K, 1).
count_fact(F) :- q_now(count(W)), counted(F, W).
count_fact(F) :- q_now(count(W)), atom_concat(W0, s, W), counted(F, W0).
piece(lead, 0, pos, F) :- aggregate_all(min(K), (count_fact(F2), term_to_atom(F2, K)), K0), count_fact(F), term_to_atom(F, K0).
% the worst of a kind, and which of two: a scale (scale(Attr, Thing, Value): the character's)
member_of(C, E) :- q_now(superlative(_, C)), isa_t(E, C), \+ level_n(_).
member_of(C, E) :- q_now(superlative(_, C)), isa_t(E, C), level_n(N), k(rel(E, on_level, N), _).   % ("the worst on the fourth")
top_v(E, V) :- q_now(is_top(A, _)), isa_t(E, monsters), scale(A, E, V).
top_one(E) :- aggregate_all(max(V), top_v(_, V), V0), aggregate_all(min(E2), top_v(E2, V0), E).
piece(lead, 0, pos, top(E, A)) :- q_now(is_top(A, _)), top_one(E).
is_top_yes :- q_now(is_top(_, E)), top_one(E).
ans_text(T) :- q_now(is_top(_, _)), is_top_yes, body(B), pick_voice(yes, Y), atomic_list_concat([Y, " ", B], T).
ans_text(T) :- q_now(is_top(_, _)), \+ is_top_yes, body(B), pick_voice(no, Y), atomic_list_concat([Y, " ", B], T).
% "is a ghoul more dangerous than an ogre?": yes or no, then which
yn_compare :- q_now(F), functor(F, compare, 3), qt(yn).
cmp_yes :- q_now(compare(_, X, _)), cmp_win(X, _).
ans_text(T) :- yn_compare, cmp_yes, body(B), pick_voice(yes, Y), atomic_list_concat([Y, " ", B], T).
ans_text(T) :- yn_compare, \+ cmp_yes, body(B), pick_voice(no, Y), atomic_list_concat([Y, " ", B], T).
% what became of it ("what happened to corwin", "what became of the lord", "how did he die")
fate_cue :- tok(_, W), fate_w(W).
fate_cue :- wh_q(how), tok(_, W), death_w(W).
fate_w(happened). fate_w(happen). fate_w(became). fate_w(become). fate_w(fate). fate_w(befell). fate_w(befall).
death_w(die). death_w(died). death_w(lose). death_w(lost).
lf_c(2, fate(E)) :- fate_cue, subj(E), \+ owner_self_only(E).
lf_c(2, fate(E)) :- fate_cue, owner(I, _), owned(I, E).
owner_self_only(self).
piece(lead, K, pos, rel(E, fate, V)) :- q_now(fate(E)), k(rel(E, fate, V), _), term_to_atom(V, K).
% how to beat it ("how do i defeat the warden", "its weakness?")
advice_cue :- tok(_, W), fight_w(W), a_q_or_how.
a_q_or_how :- wh_q(how).
a_q_or_how :- asked.
a_q_or_how :- tok(_, weakness).
fight_w(defeat). fight_w(beat). fight_w(kill). fight_w(fight). fight_w(slay). fight_w(survive). fight_w(handle).
fight_w(weakness). fight_w(weak). fight_w(avoid). fight_w(escape). fight_w(outrun). fight_w(hurt). fight_w(stop).
lf_c(2, advice(E)) :- advice_cue, subj(E), \+ person(E).
piece(lead, K, pos, rel(E, beaten_by, V)) :- q_now(advice(E)), k(rel(E, beaten_by, V), R), R == [], term_to_atom(V, K).
piece(lead, K, pos, rel(E, beaten_by, V)) :- q_now(advice(E)), \+ own_advice(E), \+ guarded(E, _), k(rel(E, beaten_by, V), _), term_to_atom(V, K).
own_advice(E) :- q_now(advice(E)), k(rel(E, beaten_by, _), []).
ans_text(T) :- q_now(advice(E)), \+ any_piece, guarded(E, T).
guarded_q :- q_now(advice(E)), guarded(E, _).
sup_v(E, V) :- q_now(superlative(A, C)), member_of(C, E), scale(A, E, V).
sup_best(E) :- aggregate_all(max(V), sup_v(_, V), V0), aggregate_all(min(E2), sup_v(E2, V0), E).
piece(lead, 0, pos, top(E, A)) :- q_now(superlative(A, _)), sup_best(E).
piece(reason, 1, pos, F) :- q_now(superlative(A, _)), level_scale(A), sup_best(E), scale_why(E, F).
level_scale(dangerous). level_scale(safe). level_scale(strong).
cmp_v(E, V) :- q_now(compare(A, E, _)), scale(A, E, V).
cmp_v(E, V) :- q_now(compare(A, _, E)), scale(A, E, V).
cmp_win(E1, E2) :- q_now(compare(_, X, Y)), cmp_v(X, VX), cmp_v(Y, VY), VX > VY, E1 = X, E2 = Y.
cmp_win(E1, E2) :- q_now(compare(_, X, Y)), cmp_v(X, VX), cmp_v(Y, VY), VY > VX, E1 = Y, E2 = X.
cmp_same :- q_now(compare(_, X, Y)), cmp_v(X, V), cmp_v(Y, V).
piece(lead, 0, pos, more(E1, A, E2)) :- q_now(compare(A, _, _)), cmp_win(E1, E2).
piece(reason, 1, pos, F) :- cmp_win(E1, E2), scale_why(E1, F), \+ same_why(E1, E2).
piece(reason, 2, pos, F) :- cmp_win(E1, E2), scale_why(E2, F), \+ same_why(E1, E2).
same_why(E1, E2) :- cmp_win(E1, E2), k(rel(E1, on_level, L), _), k(rel(E2, on_level, L), _).
piece(lead, 0, pos, same(X, A, Y)) :- q_now(compare(A, X, Y)), cmp_same.
scale_why(E, F) :- piece_ent(E), aggregate_all(min(K), (scale_reason(E, F2), term_to_atom(F2, K)), K0), scale_reason(E, F), term_to_atom(F, K0).
piece_ent(E) :- sup_best(E).
piece_ent(E) :- cmp_win(E, _).
piece_ent(E) :- cmp_win(_, E).
scale_reason(E, rel(E, on_level, L)) :- piece_ent(E), k(rel(E, on_level, L), _).
% a name
piece(lead, 0, pos, rel(E, named, N)) :- q_now(name_of(E)), E \== player, E \== self, name(E, N0, _), atom_string(N, N0).
% describe: the character's own words of it, else what is known of it (a few facts)
own_words(E, T) :- d_words(E, T).
d_words(E, T) :- q_now(describe(E)), knows(E, T), \+ told(E).
own_words(E, T) :- q_now(opinion(E)), \+ piece(lead, _, _, _), thinks(E, T).
about_fact(E, T) :- q_now(describe(E)), \+ d_words(E, _), f(T), functor(T, N, _), N \== not, arg(1, T, E), \+ plain_kind(T).
plain_kind(T) :- f(T), functor(T, isa, 2).
generic(place). generic(person). generic(animal).
fact_key(T, K) :- about_fact(E, T), \+ plain_prop(E, T), term_to_atom(T, K).
% its plain properties in one sentence ("the warden is big, patient and strong")
plain_prop(E, T) :- about_fact(E, T), T = prop(E, _), \+ says(T, _).
piece(fact, '0', pos, props(E)) :- q_now(describe(E)), plain_prop(E, _).
p_word(E, K, W) :- plain_prop(E, prop(E, A)), attr_word(A, W), term_to_atom(A, K).
p_word(E, K, W) :- plain_prop(E, prop(E, A)), \+ attr_word(A, _), atom_string(A, S0), split_string(S0, "_", "", Ps), atomic_list_concat(Ps, " ", W), term_to_atom(A, K).
p_last(E, K) :- p_word(E, _, _), aggregate_all(max(K2), p_word(E, K2, _), K).
p_rest(E, R) :- p_last(E, K0), findall(K-W, p_rest_w(E, K0, K, W), Ps), Ps \== [], keysort(Ps, Ss), pairs_values(Ss, Ws), atomic_list_concat(Ws, ", ", R).
p_rest_w(E, K0, K, W) :- p_last(E, K0), p_word(E, K, W), K \== K0.
p_list(E, L) :- p_last(E, K0), p_word(E, K0, W0), p_rest(E, R), atomic_list_concat([R, " and ", W0], L).
p_list(E, L) :- p_last(E, K0), p_word(E, K0, L), \+ p_rest(E, _).
gen(props(E), pos, S) :- sayable(pos, props(E)), np(E, N), be(E, pos, B), p_list(E, L), atomic_list_concat([N, " ", B, " ", L], S).
need(E) :- sayable(_, props(E)).
fact_before(K, K2) :- fact_key(_, K), fact_key(_, K2), K2 @< K.
piece(fact, K, pos, T) :- fact_key(T, K), aggregate_all(count, fact_before(K, _), N), N < 3.
any_piece :- piece(_, _, _, _).

% ---------------------------------------------------------------- the answer in words
sayable(P, T) :- piece(_, _, P, T).
sayable(P, T) :- piece(_, _, P, like(_, T)).
say(T, pos, S) :- sayable(pos, T), says(T, S).
say(T, pos, S) :- sayable(pos, T), \+ says(T, _), \+ says_kind(T, _), gen(T, pos, S).
say(T, pos, S) :- sayable(pos, T), \+ says(T, _), says_kind(T, S).
% (a member's fact said as its kind's is: "fight them one at a time")
says_kind(T, S) :- sayable(_, T), T = rel(X, R, Y), isa_t(X, C), says(rel(C, R, Y), S).
say(T, neg, S) :- sayable(neg, T), says_not(T, S).
say(T, neg, S) :- sayable(neg, T), \+ says_not(T, _), gen(T, neg, S).
say(like(C, T), pos, S) :- piece(_, _, pos, like(C, T)), name(C, Sg, _), gen(T, pos, S0), atomic_list_concat(["like any ", Sg, ", ", S0], S).
need(X) :- sayable(_, prop(X, _)).
need(X) :- sayable(_, rel(X, _, _)).
need(Y) :- sayable(_, rel(_, _, Y)).
need(X) :- sayable(_, isa(X, _)).
need(E) :- sayable(_, top(E, _)).
need(E) :- sayable(_, more(E, _, _)).
need(E) :- sayable(_, more(_, _, E)).
need(E) :- sayable(_, same(E, _, _)).
need(E) :- sayable(_, same(_, _, E)).
need(E) :- sayable(_, rel(E, named, _)).
top_word(dangerous, "the worst of them"). top_word(safe, "the least of them"). top_word(big, "the biggest").
top_word(strong, "the strongest"). top_word(fast, "the fastest"). top_word(small, "the smallest").
more_word(dangerous, "worse than"). more_word(safe, "less dangerous than"). more_word(big, "bigger than").
more_word(strong, "stronger than"). more_word(fast, "faster than"). more_word(small, "smaller than").
gen(top(E, A), pos, S) :- sayable(pos, top(E, A)), np(E, N), be(E, pos, B), top_word(A, W), atomic_list_concat([N, " ", B, " ", W], S).
gen(more(E1, A, E2), pos, S) :- sayable(pos, more(E1, A, E2)), np(E1, N1), obj_np(E2, N2), be(E1, pos, B), more_word(A, W),
    atomic_list_concat([N1, " ", B, " ", W, " ", N2], S).
gen(same(X, A, Y), pos, S) :- sayable(pos, same(X, A, Y)), np(X, N1), np(Y, N2), attr_or(A, W),
    atomic_list_concat([N1, " and ", N2, " are about as ", W, " as each other"], S).
attr_or(A, W) :- sayable(_, same(_, A, _)), attr_word(A, W).
attr_or(A, W) :- sayable(_, same(_, A, _)), \+ attr_word(A, _), atom_string(A, W).
poss_of(E, "his") :- need(E), male(E).
poss_of(E, "her") :- need(E), female(E).
poss_of(E, "its") :- need(E), \+ male(E), \+ female(E).
gen(rel(E, named, N), pos, S) :- sayable(pos, rel(E, named, N)), poss_of(E, P), atomic_list_concat([P, " name is ", N], S).
need(X) :- verdict(unknown), q_now(yn(prop(X, _))).
np(self, "I"). np(player, "you").
np(E, S) :- need(E), name(E, _, Pl), plural(E), S = Pl.
np(E, S) :- need(E), name(E, Sg, _), \+ plural(E), S = Sg.
np(E, S) :- need(E), atom(E), \+ name(E, _, _), E \== self, E \== player, atom_string(E, S0), split_string(S0, "_", "", Ps), atomic_list_concat(Ps, " ", S).
np(E, S) :- need(E), number(E), number_string(E, S).
obj_np(self, "me").
obj_np(player, "you").
obj_np(E, S) :- need(E), E \== self, E \== player, np(E, S).
third(X) :- need(X), X \== self, X \== player, \+ plural(X).
be(self, pos, "am"). be(self, neg, "am not"). be(player, pos, "are"). be(player, neg, "are not").
be(X, pos, "is") :- third(X). be(X, neg, "is not") :- third(X).
be(X, pos, "are") :- need(X), plural(X). be(X, neg, "are not") :- need(X), plural(X).
aw(A, W) :- sayable(_, prop(_, A)), attr_word(A, W).
aw(A, W) :- sayable(_, prop(_, A)), \+ attr_word(A, _), atom_string(A, S0), split_string(S0, "_", "", Ps), atomic_list_concat(Ps, " ", W).
gen(prop(X, A), P, S) :- sayable(P, prop(X, A)), np(X, N), be(X, P, B), aw(A, W), atomic_list_concat([N, " ", B, " ", W], S).
vforms(R, T3, B) :- sayable(_, rel(_, R, _)), verb(R, T3, B).
vforms(R, T3, T3) :- sayable(_, rel(_, R, _)), \+ verb(R, _, _), atom_string(R, S0), split_string(S0, "_", "", Ps), atomic_list_concat(Ps, " ", T3).
% (a thing that does not live lies, or is, where it is: still_verb)
animate(E) :- need(E), isa_t(E, monsters).
animate(E) :- need(E), isa_t(E, person).
animate(E) :- need(E), isa_t(E, animal).
animate(self). animate(player).
still(X, R) :- sayable(_, rel(X, R, _)), still_verb(R, _, _), \+ animate(X).
vf(X, R, T3, B) :- sayable(_, rel(X, R, _)), still(X, R), still_verb(R, T3, B).
vf(X, R, T3, B) :- sayable(_, rel(X, R, _)), \+ still(X, R), vforms(R, T3, B).
still_verb(on_level, "lies on level", "lie on level"). still_verb(lives_in, "is in", "are in").
vp(X, R, pos, V) :- vf(X, R, V, _), third(X).
vp(X, R, pos, V) :- vf(X, R, _, V), need(X), \+ third(X).
vp(X, R, neg, V) :- vf(X, R, _, B), third(X), atom_concat('does not ', B, V).
vp(X, R, neg, V) :- vf(X, R, _, B), need(X), \+ third(X), atom_concat('do not ', B, V).
gen(rel(X, R, Y), P, S) :- sayable(P, rel(X, R, Y)), R \== named, np(X, N), vp(X, R, P, V), obj_np(Y, M), atomic_list_concat([N, " ", V, " ", M], S).
cls(C, X, S) :- sayable(_, isa(X, C)), plural(X), name(C, _, S).
cls(C, X, S) :- sayable(_, isa(X, C)), \+ plural(X), name(C, Sg, _), article(Sg, Ar), atomic_list_concat([Ar, " ", Sg], S).
cls_word(Sg) :- sayable(_, isa(X, C)), \+ plural(X), name(C, Sg, _).
article(W, "an") :- cls_word(W), sub_atom(W, 0, 1, _, C), vowel(C).
article(W, "a") :- cls_word(W), sub_atom(W, 0, 1, _, C), \+ vowel(C).
vowel(a). vowel(e). vowel(i). vowel(o). vowel(u).
gen(isa(X, C), P, S) :- sayable(P, isa(X, C)), np(X, N), be(X, P, B), cls(C, X, Cn), atomic_list_concat([N, " ", B, " ", Cn], S).
% sentences, capitals, the parts joined
to_cap(S) :- said_piece(lead, _, S0), S = S0.
to_cap(L) :- lead_join(L).
to_cap(R) :- reason_text(R).
to_cap(S) :- said_piece(fact, _, S).
cap(S, C) :- to_cap(S), sub_string(S, 0, 1, _, F), string_upper(F, U), sub_string(S, 1, _, 0, Rest), string_concat(U, Rest, C).
said_piece(Role, K, S) :- piece(Role, K, P, T), say(T, P, S).
lead_join(L) :- any_piece, findall(K-S, said_piece(lead, K, S), Ps), Ps \== [], keysort(Ps, Ss), pairs_values(Ss, Vs),
    atomic_list_concat(Vs, ", and ", L).
lead_text(L) :- lead_join(L0), cap(L0, L).
reason_text(R) :- any_piece, findall(K-S, said_piece(reason, K, S), Ps), Ps \== [], keysort(Ps, Ss), pairs_values(Ss, Vs),
    atomic_list_concat(Vs, ", and ", R).
fact_sentence(K, C) :- said_piece(fact, K, S), cap(S, C).
fact_text(T) :- any_piece, findall(K-S, fact_sent1(K, S), Ps), Ps \== [], keysort(Ps, Ss), pairs_values(Ss, Vs),
    atomic_list_concat(Vs, ". ", T0), atomic_list_concat([T0, "."], T).
fact_sent1(K, S) :- fact_sentence(_, S), aggregate_all(min(K2), fact_sentence(K2, S), K).   % (two facts, one sentence: once)
has_lead :- lead_text(_).
has_reason :- reason_text(_).
body(B) :- has_lead, has_reason, lead_text(L), reason_text(R), atomic_list_concat([L, ": ", R, "."], B).
body(B) :- has_lead, \+ has_reason, lead_text(L), atomic_list_concat([L, "."], B).
body(B) :- \+ has_lead, has_reason, reason_text(R0), cap(R0, R), atomic_list_concat([R, "."], B).
% the voice: yes, no, not known, the bottom of a proof (a character's own, else the core's)
voice_of(K, I, T) :- own_voice(K, I, T).
voice_of(K, I, T) :- core_voice(K, I, T), \+ own_voice(K, _, _).
own_voice(K, I, T) :- voice(K, I, T).
% (no voice of its own for a kind its template says already - personal: the character's char_tpl(personal, ...)
% lines, each one part, are its voice too; a voice/3 of that kind replaces them)
own_voice(K, I, T) :- tpl_voice(K), \+ voice(K, _, _), char_tpl(K, N, 1, T), \+ char_tpl(K, N, 2, _), I is N - 1.
tpl_voice(personal).
core_voice(yes, 0, "Yes."). core_voice(no, 0, "No."). core_voice(unsure, 0, "I could not say.").
core_voice(bedrock, 0, "That is simply how it is."). core_voice(personal, 0, "That is a longer story than I have breath for.").
core_voice(unknown_where, 0, "Where? That I could not tell you."). core_voice(unknown_value, 0, "I never measured it.").
core_voice(unknown_count, 0, "More than I have counted."). core_voice(unknown_name, 0, "If it has a name, I never learned it."). core_voice(already, 0, "I have told you all I know of that."). core_voice(not_known, 0, "Not that I know of."). core_voice(unknown_thing, 0, "I know nothing of that.").
n_voice(K, N) :- voice_of(K, _, _), aggregate_all(count, voice_of(K, _, _), N).
pick_voice(K, T) :- n_voice(K, N), turn_now(Tn), I is Tn mod N, voice_of(K, I, T).
% the whole answer
ans_text(T) :- verdict(yes), body(B), pick_voice(yes, Y), atomic_list_concat([Y, " ", B], T).
ans_text(T) :- verdict(no), body(B), pick_voice(no, Y), atomic_list_concat([Y, " ", B], T).
ans_text(T) :- verdict(unknown), q_now(yn(Q)), maybe(Q, T).
ans_text(T) :- verdict(unknown), q_now(yn(Q)), \+ maybe(Q, _), \+ subj_knows(Q), topic_named(Tp), knows(Tp, T), \+ told(Tp), \+ lf_subj(yn(Q), self).

ans_text(T) :- verdict(unknown), q_now(yn(Q)), \+ maybe(Q, _), \+ topic_fit(Q), \+ lf_subj(yn(Q), self), pick_voice(unsure, T).
ans_text(T) :- verdict(unknown), q_now(yn(Q)), \+ maybe(Q, _), \+ topic_fit(Q), lf_subj(yn(Q), self), pick_voice(personal, T).
topic_fit(Q) :- q_now(yn(Q)), \+ subj_knows(Q), topic_named(Tp), knows(Tp, _), \+ told(Tp), \+ lf_subj(yn(Q), self).
subj_knows(Q) :- lf_subj(yn(Q), E), knows(E, _), \+ person(E).
subj_knows(Q) :- lf_subj(yn(Q), E), told(E).
topic_named(T) :- aggregate_all(min(T2), (said_topic(T2), knows(T2, _)), T).
ans_text(T) :- q_now(why(_)), body(T).
ans_text(T) :- q_now(why(_)), \+ any_piece, pick_voice(bedrock, T).
ans_text(T) :- q_now(why_last), body(T).
ans_text(T) :- q_now(why_last), \+ any_piece, pick_voice(bedrock, T).
ans_text(T) :- q_now(F), wordy(F), \+ who_group(_), body(T).
% who lives on a level, in one sentence ("ghouls, ogres and wraiths live on level 4"), the things apart
wg(N, S, K) :- q_now(who_rel(on_level, N)), piece(lead, _, pos, rel(S, on_level, N)), animate(S), np(S, Nm), atom_string(K, Nm).
who_group(N) :- q_now(who_rel(on_level, N)), aggregate_all(count, wg(N, _, _), C), C >= 2.
wg_last(N, K) :- who_group(N), aggregate_all(max(K2), wg(N, _, K2), K).
wg_rest(N, R) :- wg_last(N, K0), findall(K-K, wg_rest_k(N, K0, K), Ps), keysort(Ps, Ss), pairs_values(Ss, Ws), atomic_list_concat(Ws, ", ", R).
wg_rest_k(N, K0, K) :- wg_last(N, K0), wg(N, _, K), K \== K0.
wg_text(N, T) :- wg_last(N, K0), wg_rest(N, R), atomic_list_concat([R, " and ", K0, " live on level ", N], T0), cap(T0, T).
to_cap(T0) :- wg_last(N, K0), wg_rest(N, R), atomic_list_concat([R, " and ", K0, " live on level ", N], T0).
to_cap(S1) :- q_now(who_rel(on_level, N)), piece(lead, _, pos, rel(X, on_level, N)), \+ animate(X), say(rel(X, on_level, N), pos, S1).
still_text(N, T) :- q_now(who_rel(on_level, N)), findall(S, still_one(N, S), Ss), Ss \== [], atomic_list_concat(Ss, ". ", T).
still_one(N, S) :- q_now(who_rel(on_level, N)), piece(lead, _, pos, rel(X, on_level, N)), \+ animate(X), say(rel(X, on_level, N), pos, S1), cap(S1, S).
ans_text(T) :- who_group(N), wg_text(N, G), still_text(N, S), atomic_list_concat([G, ". ", S, "."], T).
ans_text(T) :- who_group(N), wg_text(N, G), \+ still_text(N, _), atomic_list_concat([G, "."], T).
ans_text(T) :- q_now(F), wordy(F), \+ any_piece, own_words(_, T).
ans_text(T) :- q_now(F), wordy(F), \+ any_piece, \+ own_words(_, _), \+ loose_fit(F), \+ guarded_q, unknown_kind(F, K), pick_voice(K, T).
loose_q(F) :- q_now(F), functor(F, N, _), loose_f(N).
loose_f(what_rel). loose_f(opinion).
loose_fit(F) :- loose_q(F), own_words(_, _).
unknown_kind(F, K) :- q_now(F), functor(F, N, _), unknown_k(N, K).
unknown_kind(F, unsure) :- q_now(F), functor(F, N, _), \+ unknown_k(N, _).
unknown_k(where, unknown_where). unknown_k(value, unknown_value). unknown_k(count, unknown_count).
unknown_k(name_of, unknown_name). unknown_k(fate, unknown_fate). unknown_k(advice, no_advice).
voice_of(K, I, T) :- voice(unsure, I, T), fallback_voice(K), \+ own_voice(K, _, _), \+ core_voice(K, _, _).
fallback_voice(unknown_where). fallback_voice(unknown_value). fallback_voice(unknown_count). fallback_voice(unknown_name).
fallback_voice(personal). fallback_voice(unknown_fate). fallback_voice(no_advice).
subj_k(F) :- lf_subj(F, E), knows(E, _), \+ person(E).
wordy(F) :- q_now(F), functor(F, N, _), wordy_f(N), \+ yn_compare.
wordy_f(where). wordy_f(what_rel). wordy_f(who_rel). wordy_f(opinion). wordy_f(value). wordy_f(count).
wordy_f(superlative). wordy_f(compare). wordy_f(name_of). wordy_f(fate). wordy_f(advice).
ans_text(T) :- q_now(describe(E)), own_words(E, T).
ans_text(T) :- q_now(describe(E)), \+ own_words(E, _), fact_text(T).
ans_text(T) :- q_now(describe(E)), \+ own_words(E, _), \+ fact_text(_), told(E), pick_voice(already, T).
ans_text(T) :- q_now(describe(E)), \+ own_words(E, _), \+ fact_text(_), \+ told(E), pick_voice(unsure, T).
answered :- ans_text(_).
% what the answer claimed (a "why?" next asks about it)
claim(T) :- asserted(T).
claim(F) :- denied(T), nbest(T, [F]).
claim(F) :- piece(lead, 0, pos, F), F = more(_, _, _).
claim(T) :- piece(lead, _, pos, T), k(T, _), \+ asserted(_), \+ denied(_).

% ---------------------------------------------------------------- what was talked of (carried)
mentioned_now(E) :- m(I, E), \+ person(E), tok(I, W), \+ it_word(W).
mentioned_now(E) :- q_now(F), lf_ent_q(F, E), \+ person(E).
mentioned_now(E) :- piece(lead, _, _, T), arg(1, T, E), atom(E), \+ person(E), E \== self.
lf_ent_q(F, E) :- lf_subj(F, E).
recent1(E, T) :- mentioned_now(E), \+ said_ment(E), turn_now(Now), T is 2 * Now.   % (when: the player's at 2t,
recent1(E, T) :- said_ment(E), turn_now(Now), T is 2 * Now + 1.                    % his reply's at 2t+1 - talk_discourse.lp)
recent1(E, T) :- recent(E, T), \+ mentioned_now(E), \+ said_ment(E), turn_now(Now), T >= 2 * Now - 16.
last_q1(F) :- q_now(F).
last_q1(F) :- last_q(F), \+ q_now(_).
