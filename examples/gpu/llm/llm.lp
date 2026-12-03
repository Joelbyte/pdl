% A language model in Datalog: a small pre-trained transformer that tells stories.
%
% The network is Karpathy's stories260K (https://huggingface.co/karpathy/tinyllamas, MIT
% licence): a Llama of 260,000 parameters - 5 layers, 8 attention heads, 64 dimensions, a
% vocabulary of 512 pieces - trained on TinyStories, simple stories for small children. Its
% weights are facts (llm_weights.lp, written by llm_weights.py from the downloaded files); the
% rules here do everything else:
%   tokenizing   the prompt (a string) into pieces, by byte-pair merging: the best-scoring
%                pair of neighbours is merged, round after round (the round is the stage);
%   embedding    each piece's vector, looked up;
%   the layers   one at a time (the layer is the stage, as in neural.lp): attention - RMSNorm,
%                queries, keys and values, rotary positions (RoPE), causal softmax, two heads
%                sharing each key and value - then the feed-forward network (SwiGLU), each
%                added to the residual stream;
%   predicting   the logits at every position (the embeddings again, tied), the next piece
%                (the likeliest: greedy), and the story so far, decoded back into text.
% One run predicts one piece. The page (llm.view) makes the sequence seq1 its seq for the
% next run, so the story grows a piece per run; the first run starts from the prompt.
%
% What to look at: neuron(L, P, J, V), the activation of hidden unit J (of 172) of layer L's
% feed-forward network at position P - the page shows which fire for which piece - and
% att(L, H, P, Q, A), how much head H at position P attends to position Q. off(L, J)
% silences a unit (as neural.lp's off does), to see what changes. promotes(L, J, K, T): the
% pieces a unit pushes the prediction towards most (K = 1..3), through the output layer.
%
% Checked against llama2.c's forward pass in NumPy (python examples/gpu/llm/llm_weights.py DIR
% --check, and tests/test_gpu_examples.py): the same pieces, the same story.

%! device cpu
%! app llm.view
%! view grid neuron t=1 x=3 y=2 value=4
%! view grid prob x=1 y=2 value=3

:- include('llm_weights.lp').
:- use_module(library(aggregate)).   % (aggregate_all: built in)

% given by the page: the prompt, the sequence so far (after the first run), silenced units
:- dynamic query/1, seq/2, off/2, kcache/5, vcache/5, resume/4.

prompt(S) :- query(S).
prompt("Once upon a time") :- \+ asked.
asked :- query(_).

% ---------------------------------------------------------------- tokenizing (byte-pair merges)
% the characters (I from 1), each its piece (or, if none is, its byte's: <0x..>, ASCII only)
char(I, C) :- prompt(S), string_length(S, N), between(1, N, I), I0 is I - 1, sub_string(S, I0, 1, _, C).
piece_of(C, T) :- piece(T, C, _).
start(0, 1).                                  % <s>, the beginning
start(1, T) :- prompt(S), S \== "", piece(T, " ", _).   % a space before the text
start(J, T) :- char(I, C), J is I + 1, piece_of(C, T).
start(J, T) :- char(I, C), J is I + 1, \+ piece_of(C, _), char_code(C, K), K < 128, T is K + 3.
% fuse(A, B, T): pieces A and B, side by side, make piece T
fuse(A, B, T) :- piece(T, S, _), string_concat(X, Y, S), X \== "", Y \== "", piece(A, X, _), piece(B, Y, _).
% round R: bpe(R, I, T), the piece at position I (positions keep the first character's
% number: a merged pair keeps its left one); the best pair (the highest-scoring merge, the
% leftmost of equals) is merged, until no pair merges
bpe(0, I, T) :- start(I, T).
:- table right_of(_, _, min).
right_of(R, I, J) :- bpe(R, I, _), bpe(R, J, _), J > I.
pair(R, I, J, T, S) :- bpe(R, I, A), right_of(R, I, J), bpe(R, J, B), fuse(A, B, T), piece(T, _, S).
:- table best(_, max), merged(_, min).
best(R, S) :- pair(R, _, _, _, S).
merged(R, I) :- pair(R, I, _, _, S), best(R, S).
bpe(R1, I, T) :- merged(R, I), pair(R, I, _, T, S), best(R, S), R1 is R + 1.
bpe(R1, K, T) :- bpe(R, K, T), merged(R, I), K \== I, \+ pair(R, I, K, _, _), R1 is R + 1.
% the last round's pieces, numbered from 0
done(R) :- bpe(R, _, _), \+ merged(R, _).
prompt_piece(I, T) :- done(R), bpe(R, I, T).
prompt_token(P, T) :- prompt_piece(I, T), aggregate_all(count, (prompt_piece(J, _), J < I), P).

% the sequence: the page's (carried from the last run), or the prompt's
token(P, T) :- seq(P, T).
token(P, T) :- \+ continued, prompt_token(P, T).
continued :- seq(_, _).
size(N) :- aggregate_all(count, token(_, _), N).
last(P) :- size(N), P is N - 1.

% a key-value cache (as every transformer's inference keeps one; given by the page, which
% carries it from run to run): each layer's rotated keys kcache(L, P, H, D, R) and values
% vcache(L, P, H, D, V) at the positions already computed. A run computes only the positions
% after them (fresh/1): a piece added, one position - the keys and values of the earlier ones
% are all its attention needs of them (causal: nothing earlier depends on what comes later).
% With no cache (here) every position is fresh.
cached(P) :- kcache(_, P, _, _, _).
fresh(P) :- token(P, _), \+ cached(P).
% A run can also resume at a layer: resume(K, P, D, V), the input of layer K + 1 at a cached
% position (kept by the page), the layers before it not computed again for that position (a
% unit silenced in layer 3 changes nothing before it: the page resumes there, its cache of
% layers 1-3's keys and values kept).

% ---------------------------------------------------------------- the network
layer(L) :- rms_att(L, 0, _).
hs(N) :- dim(D), heads(H), N is D // H.         % a head's dimensions (8)
group(G) :- heads(H), kv_heads(K), G is H // K.  % heads sharing a key and value (2)
% the attention weights by head: wq(L, O, I, W) with O = head * hs + dimension
wqh(L, H, D, I, W) :- wq(L, O, I, W), hs(N), H is O // N, D is O mod N.
wkh(L, H, D, I, W) :- wk(L, O, I, W), hs(N), H is O // N, D is O mod N.
wvh(L, H, D, I, W) :- wv(L, O, I, W), hs(N), H is O // N, D is O mod N.
woh(L, O, H, D, W) :- wo(L, O, I, W), hs(N), H is I // N, D is I mod N.
% rotary positions: dimensions D, D + 1 (D even) of each head turned by P * 10000^(-D/hs)
rot(P, D, C, S) :- token(P, _), hs(N), M is N - 1, between(0, M, D), D mod 2 =:= 0,
    F is 10000 ** (-float(D) / N), C is cos(P * F), S is sin(P * F).

% x(L, P, D, V): the residual stream after layer L at position P (layer 0: the embedding)
x(0, P, D, V) :- fresh(P), token(P, T), emb(T, D, V).
x(K, P, D, V) :- resume(K, P, D, V).

% attention: RMSNorm, then queries, keys, values for every position
:- table ss(_, _, sum).
ss(L, P, Q) :- x(K, P, _, V), L is K + 1, layer(L), Q is V * V.
h(L, P, D, H) :- x(K, P, D, V), L is K + 1, ss(L, P, Q), rms_att(L, D, G), dim(N), H is V * G / sqrt(Q / N + 1.0e-5).
:- table q(_, _, _, _, sum), k(_, _, _, _, sum), v(_, _, _, _, sum).
q(L, P, H, D, S) :- h(L, P, I, X), wqh(L, H, D, I, W), S is W * X.
k(L, P, H, D, S) :- h(L, P, I, X), wkh(L, H, D, I, W), S is W * X.
v(L, P, H, D, S) :- h(L, P, I, X), wvh(L, H, D, I, W), S is W * X.
qr(L, P, H, D, R) :- q(L, P, H, D, A), D mod 2 =:= 0, D1 is D + 1, q(L, P, H, D1, B), rot(P, D, C, S), R is A * C - B * S.
qr(L, P, H, D, R) :- q(L, P, H, D, B), D mod 2 =:= 1, D0 is D - 1, q(L, P, H, D0, A), rot(P, D0, C, S), R is A * S + B * C.
kr(L, P, H, D, R) :- k(L, P, H, D, A), D mod 2 =:= 0, D1 is D + 1, k(L, P, H, D1, B), rot(P, D, C, S), R is A * C - B * S.
kr(L, P, H, D, R) :- k(L, P, H, D, B), D mod 2 =:= 1, D0 is D - 1, k(L, P, H, D0, A), rot(P, D0, C, S), R is A * S + B * C.
% scores: head H at P against every position Q, by its group's key (kv_head: the heads sharing
% a key and value) - this run's keys and the cache's, summed apart (no union of them made each
% run); the softmax below reads those up to P (causal). (Every pair, and the group as a table,
% not H // G: the scores and the mix are then tensor contractions - einsums, dense.py - not a
% row per product.)
:- table score(_, _, _, _, sum).
kv_head(H, KH) :- heads(N), M is N - 1, between(0, M, H), group(G), KH is H // G.
score(L, H, P, Q, S) :- qr(L, P, H, D, A), kv_head(H, KH), kr(L, Q, KH, D, B), S is A * B.   % (scaled by 1/sqrt(hs) below)
score(L, H, P, Q, S) :- qr(L, P, H, D, A), kv_head(H, KH), kcache(L, Q, KH, D, B), S is A * B.
% softmax over Q up to P of the scores / sqrt(hs) (less the largest: no overflow)
:- table top_score(_, _, _, max), z(_, _, _, sum).
top_score(L, H, P, M) :- score(L, H, P, Q, M), Q =< P.
e(L, H, P, Q, E) :- score(L, H, P, Q, S), Q =< P, top_score(L, H, P, M), hs(N), E is exp((S - M) / sqrt(N)).
z(L, H, P, Z) :- e(L, H, P, _, Z).
att(L, H, P, Q, A) :- e(L, H, P, Q, E), z(L, H, P, Z), A is E / Z.
% the heads' mix of values, projected back (wo), added to the stream
:- table mix(_, _, _, _, sum), attn(_, _, _, sum).
mix(L, P, H, D, Y) :- att(L, H, P, Q, A), kv_head(H, KH), v(L, Q, KH, D, V), Y is A * V.
mix(L, P, H, D, Y) :- att(L, H, P, Q, A), kv_head(H, KH), vcache(L, Q, KH, D, V), Y is A * V.
attn(L, P, O, Y) :- mix(L, P, H, D, M), woh(L, O, H, D, W), Y is W * M.
mid(L, P, D, V) :- x(K, P, D, X), L is K + 1, attn(L, P, D, A), V is X + A.

% the feed-forward network: RMSNorm, then SwiGLU - silu(w1 h) * (w3 h) - then w2, added
:- table ss2(_, _, sum), gate(_, _, _, sum), up(_, _, _, sum), ffn(_, _, _, sum).
ss2(L, P, Q) :- mid(L, P, _, V), Q is V * V.
h2(L, P, D, H) :- mid(L, P, D, V), ss2(L, P, Q), rms_ffn(L, D, G), dim(N), H is V * G / sqrt(Q / N + 1.0e-5).
gate(L, P, J, S) :- h2(L, P, D, X), w1(L, J, D, W), S is W * X.
up(L, P, J, S) :- h2(L, P, D, X), w3(L, J, D, W), S is W * X.
% neuron(L, P, J, V): hidden unit J of layer L at position P (a silenced one: none, as 0)
neuron(L, P, J, V) :- gate(L, P, J, G), up(L, P, J, U), \+ off(L, J), V is G / (1 + exp(-G)) * U.
ffn(L, P, D, Y) :- neuron(L, P, J, N), w2(L, D, J, W), Y is W * N.
x(L, P, D, V) :- mid(L, P, D, M), ffn(L, P, D, Y), V is M + Y.

% ---------------------------------------------------------------- predicting
:- table ssf(_, sum), logit(_, _, sum).
final(P, D, H) :- layers(L), x(L, P, D, V), ssf(P, Q), rms_final(D, G), dim(N), H is V * G / sqrt(Q / N + 1.0e-5).
ssf(P, Q) :- layers(L), x(L, P, _, V), Q is V * V.
logit(P, T, S) :- final(P, D, H), emb(T, D, W), S is W * H.
% prob(P, T, Pr): the chance of piece T after position P (a softmax over the vocabulary)
:- table top_logit(_, max), zl(_, sum).
top_logit(P, M) :- logit(P, _, M).
el(P, T, E) :- logit(P, T, S), top_logit(P, M), E is exp(S - M).
zl(P, Z) :- el(P, _, Z).
prob(P, T, Pr) :- el(P, T, E), zl(P, Z), Pr is E / Z.
% guess(P, K, T, Pr): the K-th likeliest next piece after position P (K = 1..5)
:- table kth(_, _, max).
kth(1, P, S) :- logit(P, _, S).
kth(K1, P, S) :- kth(K, P, M), K < 5, K1 is K + 1, logit(P, _, S), S < M.
guess(P, K, T, Pr) :- kth(K, P, S), logit(P, T, S), prob(P, T, Pr).
% the next piece: the likeliest after the last position (greedy decoding)
next(T) :- last(P), guess(P, 1, T, _).
% the sequence for the next run: this one and its next piece
seq1(P, T) :- token(P, T).
seq1(N, T) :- size(N), next(T).

% ---------------------------------------------------------------- decoding
% a piece's text: its own, or its byte's (<0x0A>: a new line); after <s>, without the space
text(T, X) :- piece(T, X, _), T > 258.
text(T, X) :- between(3, 130, T), K is T - 3, char_code(C, K), atom_string(C, X).
shown(P, X) :- token(P, T), P > 1, text(T, X).
shown(1, X) :- token(1, T), text(T, Y), sub_string(Y, 0, 1, _, " "), sub_string(Y, 1, _, 0, X).
shown(1, X) :- token(1, T), text(T, X), \+ sub_string(X, 0, 1, _, " ").
so_far(0, "").
so_far(P, S) :- so_far(K, S0), P is K + 1, shown(P, X), string_concat(S0, X, S).
story(S) :- last(P), so_far(P, S).

% ---------------------------------------------------------------- what a unit promotes
% promotes(L, J, K, T): the K-th piece (K = 1..3) that unit J of layer L pushes the
% prediction towards most: its output weights (w2), through the final RMSNorm's gains, onto
% each piece's embedding (the logit lens; the same for every prompt)
:- table push(_, _, _, sum), kpush(_, _, _, max).
push(L, J, T, S) :- w2(L, D, J, W), rms_final(D, G), emb(T, D, E), S is W * G * E.
kpush(1, L, J, S) :- push(L, J, _, S).
kpush(K1, L, J, S) :- kpush(K, L, J, M), K < 3, K1 is K + 1, push(L, J, _, S), S < M.
promotes(L, J, K, T) :- kpush(K, L, J, S), push(L, J, T, S).

% ---------------------------------------------------------------- queries
% (pdl web asks them of the program as it stands: the prompt alone, before any piece is added)
% the prompt's pieces - <s> (piece 0) aside - as byte-pair merging leaves them:
% ?- prompt_token(P, T), text(T, X).
%    P = 1, T = 403, X = " Once" ;
%    P = 2, T = 407, X = " upon" ;
%    P = 3, T = 261, X = " a" ;
%    P = 4, T = 378, X = " time".
% the next piece, the likeliest, and the second likeliest:
% ?- next(T), text(T, X).
%    T = 432, X = ",".
% ?- last(P), guess(P, 2, T, _), text(T, X).
%    P = 4, T = 383, X = " there".
% unit 112 of layer 1: where in the prompt it fires (above 1: at ' a' alone), and the three
% pieces it pushes the prediction towards most (' a' first: it passes on what it sees)
% ?- neuron(1, P, 112, _V), _V > 1.0, token(P, T), text(T, X).
%    P = 3, T = 261, X = " a".
% ?- promotes(1, 112, K, T), text(T, X).
%    K = 1, T = 261, X = " a" ;
%    K = 2, T = 306, X = "ll" ;
%    K = 3, T = 284, X = " m".
% how many units of layer 3 fire at ' time' (piece 4) with more than 1 (either sign):
% ?- aggregate_all(count, (neuron(3, 4, _, V), abs(V) > 1.0), N).
%    N = 3.
