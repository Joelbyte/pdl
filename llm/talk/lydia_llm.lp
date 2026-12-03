% lydia_llm.lp - Lydia with a language model to talk for Lydia: the talk model (lydia.lp) and the
% model as its agent (talk_llm.lp), as brannoc_llm.lp is for Brannoc. The model proposes a move and
% words from what the rules tell it; the rules check both, act on what passes, and answer by
% themselves when nothing does (always, with PDL_LLM=off). The model is loaded once (per pdl web
% process) and shared by every character that includes talk_llm.lp.
:- include('../../examples/games/vaults/lydia.lp').
:- include('talk_llm.lp').
