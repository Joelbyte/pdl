% brannoc_llm.lp - Brannoc Ashby with a language model to talk for him: his talk model
% (brannoc.lp) and the model as its agent (talk_llm.lp). The model proposes a move and words
% from what the rules tell it; the rules check both, act on what passes, and answer by
% themselves when nothing does. The model is loaded once (per pdl web process) and shared by
% every character that includes talk_llm.lp.
:- include('../../examples/games/vaults/brannoc.lp').
:- include('talk_llm.lp').
