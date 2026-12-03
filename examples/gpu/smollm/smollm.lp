% A chat model in Datalog: SmolLM2-135M-Instruct (Hugging Face, Apache 2.0), a Llama of 135M
% parameters - 30 layers, 9 attention heads sharing 3 keys and values, 576 dimensions, a
% vocabulary of 49,152 byte-level pieces - tuned to follow a conversation. Like llm.lp, the
% rules do everything; smollm.py gives what is the model's (Engine.set_table: the weights as
% arrays, emb/3 ... w3/4; set_facts: the vocabulary piece/2, the merges merge/3, the
% byte-level characters byte_char/2, the shape dim/1 ...) and runs a conversation.
%
%   tokenizing   the new parts of the conversation (part(K, Text), special(K, Id): the chat
%                template's <|im_start|> and <|im_end|>), each text split as GPT-2 splits it
%                (words with the space before them, single digits, runs of punctuation,
%                contractions) and its bytes merged by the merges' ranks within each word;
%   the network  for the positions not in the cache: RMSNorm, attention with rotary positions
%                (each head's dimension D turned with D + 32 by P * theta^(-D/32): the halves
%                of a head, as Hugging Face's Llama), SwiGLU, 30 layers, the layer the stage;
%   predicting   the logits after the last position only (the embedding again, tied), the next
%                piece the likeliest (greedy), and its text.
%
% One run predicts one piece. smollm.py carries the sequence (seq1 -> seq) and the cache
% (kcache1 -> kcache, vcache1 -> vcache) to the next run: a piece added is one position to
% compute. Checked against smollm.py's references (Hugging Face's tokenizer and forward pass
% rewritten in Python and NumPy): the same pieces, the same logits up to float32 rounding.

%! device cpu

:- use_module(library(aggregate)).
:- dynamic part/2, special/2, seq/2, kcache/5, vcache/5, piece/2, merge/3, byte_char/2.
:- dynamic dim/1, hidden/1, layers/1, heads/1, kv_heads/1, rope_theta/1.
:- dynamic emb/3, rms_att/3, rms_ffn/3, rms_final/2, wq/4, wk/4, wv/4, wo/4, w1/4, w2/4, w3/4.

% ---------------------------------------------------------------- tokenizing
% the characters of each text part (I from 1): their code, kind, and byte-level character
code(K, I, B) :- part(K, S), string_length(S, N), between(1, N, I), string_code(I, S, B).
kind(K, I, letter) :- code(K, I, B), B >= 0'a, B =< 0'z.
kind(K, I, letter) :- code(K, I, B), B >= 0'A, B =< 0'Z.
kind(K, I, letter) :- code(K, I, B), B > 127.
kind(K, I, digit) :- code(K, I, B), B >= 0'0, B =< 0'9.
kind(K, I, space) :- code(K, I, B), space_code(B).
kind(K, I, other) :- code(K, I, B), B < 128, \+ alnum(B), \+ space_code(B).
space_code(32). space_code(9). space_code(10). space_code(13).
alnum(B) :- between(48, 57, B).
alnum(B) :- between(65, 90, B).
alnum(B) :- between(97, 122, B).
% where a word begins (GPT-2's split: 's|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|
% \s+(?!\S)|\s+, digits one by one first): a space before a word belongs to it, the last of a
% run of spaces before a word too
first(K, 1) :- code(K, 1, _).
first(K, I) :- kind(K, I, A), I0 is I - 1, kind(K, I0, B), A \== B, \+ joins(K, I0), \+ in_contraction(K, I).
first(K, I) :- kind(K, I, digit), I > 1.
first(K, I) :- I0 is I - 1, kind(K, I0, digit), code(K, I, _).
first(K, I) :- kind(K, I, space), I0 is I - 1, kind(K, I0, space), I1 is I + 1, kind(K, I1, A), A \== space.   % (the last space of a run, before a word)
first(K, I) :- contraction(K, I0, N), I is I0 + N, code(K, I, _).
first(K, I) :- contraction(K, I, _), I > 1.
% joins(K, I): the space at I begins the word after it (not a digit: Digits split it off first)
joins(K, I) :- kind(K, I, space), I1 is I + 1, kind(K, I1, A), A \== space, A \== digit.
% contractions: ' followed by s, t, m, d, re, ve, ll (lower case)
contraction(K, I, 2) :- code(K, I, 39), I1 is I + 1, code(K, I1, B), one(B).   % (s t m d never begin re ve ll)
contraction(K, I, 3) :- code(K, I, 39), I1 is I + 1, I2 is I + 2, code(K, I1, B1), code(K, I2, B2), two(B1, B2).
one(0's). one(0't). one(0'm). one(0'd).
two(0'r, 0'e). two(0'v, 0'e). two(0'l, 0'l).
in_contraction(K, I) :- contraction(K, I0, N), N1 is N - 1, between(1, N1, J), I is I0 + J.
% round R of byte-pair merging: bpe(R, K, I, T), the piece at position I of part K (a merged
% pair keeps its left position); the pair of best rank merges, within a word only
bpe(0, K, I, T) :- code(K, I, B), byte_char(B, C), piece(T, C).
fuse(A, B, T, N) :- merge(X, Y, N), piece(A, X), piece(B, Y), string_concat(X, Y, S), piece(T, S).
:- table right_of(_, _, _, min).
right_of(R, K, I, J) :- bpe(R, K, I, _), bpe(R, K, J, _), J > I.
pair(R, K, I, J, T, N) :- bpe(R, K, I, A), right_of(R, K, I, J), \+ first(K, J), bpe(R, K, J, B), fuse(A, B, T, N).
:- table best(_, _, min), merged(_, _, min).
best(R, K, N) :- pair(R, K, _, _, _, N).
merged(R, K, I) :- pair(R, K, I, _, _, N), best(R, K, N).
bpe(R1, K, I, T) :- merged(R, K, I), pair(R, K, I, _, T, N), best(R, K, N), R1 is R + 1.
bpe(R1, K, J, T) :- bpe(R, K, J, T), merged(R, K, I), J \== I, \+ pair(R, K, I, J, _, _), R1 is R + 1.
done(K, R) :- bpe(R, K, _, _), \+ merged(R, K, _).
% the new pieces in order: the parts in order, a part's pieces in order (a special token: one)
new_piece(K, I, T) :- done(K, R), bpe(R, K, I, T).
new_piece(K, 0, T) :- special(K, T).
new_token(P, T) :- new_piece(K, I, T), base(B), aggregate_all(count, earlier(K, I, _, _), N), P is B + N.
earlier(K, I, K2, I2) :- new_piece(K, I, _), new_piece(K2, I2, _), K2 < K.
earlier(K, I, K, I2) :- new_piece(K, I, _), new_piece(K, I2, _), I2 < I.
base(N) :- aggregate_all(count, seq(_, _), N).

% the sequence: the conversation so far (carried), and the new pieces
token(P, T) :- seq(P, T).
token(P, T) :- new_token(P, T).
size(N) :- aggregate_all(count, token(_, _), N).
last(P) :- size(N), P is N - 1.
cached(P) :- kcache(1, P, 0, 0, _).
fresh(P) :- token(P, _), \+ cached(P).

% ---------------------------------------------------------------- the network
layer(L) :- rms_att(L, 0, _).
hs(N) :- dim(D), heads(H), N is D // H.          % a head's dimensions (64)
half(M) :- hs(N), M is N // 2.                   % (32)
group(G) :- heads(H), kv_heads(K), G is H // K.  % heads sharing a key and value (3)
wqh(L, H, D, I, W) :- wq(L, O, I, W), hs(N), H is O // N, D is O mod N.
wkh(L, H, D, I, W) :- wk(L, O, I, W), hs(N), H is O // N, D is O mod N.
wvh(L, H, D, I, W) :- wv(L, O, I, W), hs(N), H is O // N, D is O mod N.
woh(L, O, H, D, W) :- wo(L, O, I, W), hs(N), H is I // N, D is I mod N.
% rotary positions: dimension D (< 32) of a head turned with D + 32 by P * theta^(-D/32)
rot(P, D, C, S) :- fresh(P), half(M), M1 is M - 1, between(0, M1, D), rope_theta(B),
    F is B ** (-float(D) / M), C is cos(P * F), S is sin(P * F).

% x(L, P, D, V): the residual stream after layer L at position P (layer 0: the embedding)
x(0, P, D, V) :- fresh(P), token(P, T), emb(T, D, V).

:- table ss(_, _, sum).
ss(L, P, Q) :- x(K, P, _, V), L is K + 1, layer(L), Q is V * V.
h(L, P, D, H) :- x(K, P, D, V), L is K + 1, ss(L, P, Q), rms_att(L, D, G), dim(N), H is V * G / sqrt(Q / N + 1.0e-5).
:- table q(_, _, _, _, sum), k(_, _, _, _, sum), v(_, _, _, _, sum).
q(L, P, H, D, S) :- h(L, P, I, X), wqh(L, H, D, I, W), S is W * X.
k(L, P, H, D, S) :- h(L, P, I, X), wkh(L, H, D, I, W), S is W * X.
v(L, P, H, D, S) :- h(L, P, I, X), wvh(L, H, D, I, W), S is W * X.
% (one rule a rotation, the partner looked up: dimension D's partner E and the sign of its sine)
partner(D, E, -1.0) :- half(M), M1 is M - 1, between(0, M1, D), E is D + M.
partner(D, E, 1.0) :- half(M), hs(N), N1 is N - 1, between(M, N1, D), E is D - M.
turn(P, D, C, S) :- rot(P, D, C, S).
turn(P, D, C, S) :- rot(P, D0, C, S), half(M), D is D0 + M.
qr(L, P, H, D, R) :- q(L, P, H, D, A), partner(D, E, G), q(L, P, H, E, B), turn(P, D, C, S), R is A * C + G * B * S.
kr(L, P, H, D, R) :- k(L, P, H, D, A), partner(D, E, G), k(L, P, H, E, B), turn(P, D, C, S), R is A * C + G * B * S.
% scores of head H at P against each earlier position Q: this run's keys and the cache's
:- table score(_, _, _, _, sum).
kv_head(H, KH) :- heads(N), M is N - 1, between(0, M, H), group(G), KH is H // G.
score(L, H, P, Q, S) :- qr(L, P, H, D, A), kv_head(H, KH), kr(L, Q, KH, D, B), S is A * B.
score(L, H, P, Q, S) :- qr(L, P, H, D, A), kv_head(H, KH), kcache(L, Q, KH, D, B), S is A * B.
:- table top_score(_, _, _, max), z(_, _, _, sum).
top_score(L, H, P, M) :- score(L, H, P, Q, M), Q =< P.
e(L, H, P, Q, E) :- score(L, H, P, Q, S), Q =< P, top_score(L, H, P, M), hs(N), E is exp((S - M) / sqrt(N)).
z(L, H, P, Z) :- e(L, H, P, _, Z).
att(L, H, P, Q, A) :- e(L, H, P, Q, E), z(L, H, P, Z), A is E / Z.
:- table mix(_, _, _, _, sum), attn(_, _, _, sum).
mix(L, P, H, D, Y) :- att(L, H, P, Q, A), kv_head(H, KH), v(L, Q, KH, D, V), Y is A * V.
mix(L, P, H, D, Y) :- att(L, H, P, Q, A), kv_head(H, KH), vcache(L, Q, KH, D, V), Y is A * V.
attn(L, P, O, Y) :- mix(L, P, H, D, M), woh(L, O, H, D, W), Y is W * M.
mid(L, P, D, V) :- x(K, P, D, X), L is K + 1, attn(L, P, D, A), V is X + A.
:- table ss2(_, _, sum), gate(_, _, _, sum), up(_, _, _, sum), ffn(_, _, _, sum).
ss2(L, P, Q) :- mid(L, P, _, V), Q is V * V.
h2(L, P, D, H) :- mid(L, P, D, V), ss2(L, P, Q), rms_ffn(L, D, G), dim(N), H is V * G / sqrt(Q / N + 1.0e-5).
gate(L, P, J, S) :- h2(L, P, D, X), w1(L, J, D, W), S is W * X.
up(L, P, J, S) :- h2(L, P, D, X), w3(L, J, D, W), S is W * X.
neuron(L, P, J, V) :- gate(L, P, J, G), up(L, P, J, U), V is G / (1 + exp(-G)) * U.
ffn(L, P, D, Y) :- neuron(L, P, J, N), w2(L, D, J, W), Y is W * N.
x(L, P, D, V) :- mid(L, P, D, M), ffn(L, P, D, Y), V is M + Y.

% ---------------------------------------------------------------- predicting
:- table ssf(sum), logit(_, sum).
ssf(Q) :- layers(L), last(P), x(L, P, _, V), Q is V * V.
final(D, H) :- layers(L), last(P), x(L, P, D, V), ssf(Q), rms_final(D, G), dim(N), H is V * G / sqrt(Q / N + 1.0e-5).
logit(T, S) :- final(D, H), emb(T, D, W), S is W * H.
:- table top_logit(max).
top_logit(M) :- logit(_, M).
next(T) :- top_logit(M), logit(T, M).
% the sequence and the cache for the next run
seq1(P, T) :- token(P, T).
seq1(N, T) :- size(N), next(T).
kcache1(L, P, H, D, R) :- kcache(L, P, H, D, R).
kcache1(L, P, H, D, R) :- kr(L, P, H, D, R).
vcache1(L, P, H, D, V) :- vcache(L, P, H, D, V).
vcache1(L, P, H, D, V) :- v(L, P, H, D, V).

% ---------------------------------------------------------------- the next piece's text
% its byte-level characters back to bytes (a byte above 127, part of a letter of another
% alphabet, is left out)
next_char(I, C) :- next(T), piece(T, S), string_length(S, N), between(1, N, I), I0 is I - 1, sub_string(S, I0, 1, _, U),
    byte_char(B, U), B < 128, char_code(C0, B), atom_string(C0, C).
next_text(0, "").
next_text(I, S) :- next_text(I0, S0), I is I0 + 1, next(T), piece(T, X), string_length(X, N), I =< N, next_char(I, C), string_concat(S0, C, S).
next_text(I, S) :- next_text(I0, S), I is I0 + 1, next(T), piece(T, X), string_length(X, N), I =< N, \+ next_char(I, _).
said(S) :- next(T), piece(T, X), string_length(X, N), next_text(N, S).
