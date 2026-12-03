% Brannoc at his counter, a language model the logic consults (neurosymbolic: the rules decide
% what may happen, the model what is likely). The model is SmolLM2-135M-Instruct in PyTorch,
% given to the rules as two external predicates (llm_external.py, pdl/external.py):
%
%   chat(+Messages, -Reply)              his words: the model's reply to the conversation
%   choose(+Messages, +Options, -O, -P)  a neural predicate: each option the rules offer, with
%                                        the model's probability that it is what he does
%
% What he may do follows from the shop's stock and the player's purse; the model only ranks
% those moves, and the likeliest is done. A sale he cannot make is never offered, whatever
% the model would say.

:- use_python('llm_external.py').
:- external((chat(+list, -string), choose(+list, +list, -term, -float))).   % (SWI-Prolog reads this form too)
:- dynamic heard/1, purse/1.

heard("I'd like a healing potion, please. Here are 5 gold.").
purse(12).

persona("You are Brannoc, a gruff but kind one-eyed shopkeeper at the top of a dungeon. You sell healing potions for 5 gold and swords for 20 gold. Answer in one or two short sentences, in words fit for children.").
price(potion, 5).
price(sword, 20).

% his words: the model's reply - unless a word of it is unfit for a family game, then a line
% of his own (the logic vets what the model says, too)
reply(R) :- heard(L), persona(S), chat([system(S), user(L)], R).
says(R) :- reply(R), \+ unfit(R).
says("Hmph. What'll it be, then?") :- reply(R), unfit(R).
unfit(R) :- reply(R), string_lower(R, Low), split_string(Low, " ,.!?;:'\"()-", " ,.!?;:'\"()-", Ws), member(W, Ws), rude(W).
rude("ass"). rude("damn"). rude("hell"). rude("bloody"). rude("kill"). rude("dead"). rude("blood").

% what he may do: sell what the purse pays for, talk, or turn the player away
may(sell(X)) :- price(X, P), purse(G), G >= P.
may(talk).
may(refuse).
options(Os) :- findall(M, may(M), Os).
% the model's belief over those moves, and the move: the likeliest
belief(M, P) :- heard(L), persona(S), options(Os), choose([system(S), user(L)], Os, M, P).
:- table best(max).
best(P) :- belief(_, P).
does(M) :- belief(M, P), best(P).

% ?- does(M).
% ?- may(M).
