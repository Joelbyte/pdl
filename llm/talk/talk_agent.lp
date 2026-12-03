% talk_agent.lp - the talk model with a language model as its agent (talk_llm.lp), and no
% character yet: who it is - persona/2, ware/1, base_price/2, item_name/3, lex/2 (words for its
% things and topics), knows/2, char_tpl/4 - is given as facts (bench/talk_train.py trains the model
% on many characters this way, so that any character can use it).
:- include('../../examples/games/vaults/talk_core.lp').
:- include('../../examples/games/vaults/talk_weights.lp').
:- include('talk_llm.lp').
