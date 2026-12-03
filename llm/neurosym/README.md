# Neurosymbolic examples

Programs that consult a neural model through external predicates (`docs/language.md`,
External predicates; `pdl/external.py`): the rules decide what may be asked and what follows,
the model answers.

| file | what |
|---|---|
| `brannoc.lp` | A small shopkeeper. His words are a language model's reply (`chat/2`), vetted by the rules for a family game; what he does is the likeliest of the moves the shop and the purse allow, ranked by the model (`choose/4`, a neural predicate: a probability per option the rules give). A sale the purse cannot pay is never offered. |
| `llm_external.py` | A language model as `chat/2`, `pick/4`, `propose/5`, `judge/2` and `choose/4`: Qwen3-4B-Instruct (Apache 2.0), or SmolLM2-Instruct (Apache 2.0, smaller) when that is what is downloaded. Loaded once per process (`pdl.external.resident`), in the background as soon as a program loads the file, and shared by every program, character and feature: one model, other contexts. MLX on Apple GPUs (4-bit weights, converted once beside the model's files; the adapter fused into them at 8 bits when it loads - applied as it runs, its small layers more than double a step - and run on a thread of its own; each decoding step brings back from the GPU only what decoding needs: the likeliest pieces, the normalizer, the pieces that keep a reply on its lines; what MLX keeps of freed buffers capped and handed back after each call: about 4.5 GB in all for Qwen3-4B), PyTorch through transformers elsewhere. A prefix cache: a context that begins as a recent one did is read only for what it adds. The adapter trained for Ember Vaults' talk (`llm/bench/talk_train.py`) is applied when it loads. |
| `compare.py` | How well the model ranks Brannoc's moves, with the options in both orders. |

`pick(+Messages, +Lines, -Line, -LogP)` is a reading: which of the lines the program gives the
reply is, the likeliest few by a beam search over the pieces that keep it on one of them -
letter by letter, however the model would split them into pieces - each with its log
probability. `propose(+Messages, +Lines, +K, -Text, -LogP)` gives up to K replies that begin with
one of the lines (the model choosing among them the same way) and go on in its own words to the
end of the line: the first greedy, the others sampled with a seed from the input (a function of
its input, as an external must be), each with its mean log probability per piece. So the model
can write no move the program does not allow; what it says, the program checks. `judge(+Messages,
-P)` is the model's probability of yes, asked of it without its adapter (a model trained against
the judge does not judge itself). Ember Vaults uses all three (`llm/talk/talk_llm.lp`).

`choose/4` lists the options in every cyclic order and averages, and divides each by its
probability for an empty message (contextual calibration, Zhao et al. 2021): small models
otherwise favour a place in the list.

With `PDL_LLM=off`, in the browser (Pyodide), with no model downloaded, or when it fails to
load or to run, the predicates have no solutions and a program falls back on its rules. The
model's files live in `~/.cache/pdl-models` (`PDL_LLM_MODEL` names another; `PDL_LLM_ADAPTER` an
adapter, or off; `PDL_LLM_BACKEND` mlx or torch; `PDL_LLM_BITS` 4 or 8).
