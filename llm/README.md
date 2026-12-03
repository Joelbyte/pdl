# The language model, parked

Ember Vaults' characters talk by rules alone (`examples/games/vaults/talk_core.lp` and each character's
file, `brannoc.lp`, `lydia.lp`, ...). A language model as their agent was built, trained and
measured, and is kept here, out of the game, in case it comes back. Nothing in `examples/`,
`bench/` or `tests/` needs anything in this folder.

| path | what |
|---|---|
| `neurosym/llm_external.py` | the model as external predicates (`chat/2`, `pick/4`, `propose/5`, `judge/2`, `choose/4`): Qwen3-4B-Instruct on MLX (or PyTorch), its trained adapter fused in at load, about 4.5 GB on the GPU |
| `neurosym/brannoc.lp`, `neurosym/compare.py`, `neurosym/README.md` | the first neurosymbolic example (a shopkeeper whose words are the model's, vetted by rules) and how well the model ranks his moves |
| `talk/talk_llm.lp` | the agent: the model reads the line as an intent the rules list, proposes moves that fit and words; the rules check the words, a judge checks lore |
| `talk/brannoc_llm.lp`, `talk/lydia_llm.lp` | a character with the agent: its own file and `talk_llm.lp` |
| `talk/talk_agent.lp` | the agent with no character (training and evaluation) |
| `bench/talk_train.py` | tasks, check, SFT (LoRA), GRPO and evaluation; its work files in `~/.cache/pdl-models/talk-work` |
| `bench/talk_characters*.json`, `bench/talk_answers*.json` | the teacher's data: 24 characters for training, 4 held out, more negotiation lines, Lydia; customers' lines with readings, and answers |
| `bench/talk_tasks_lydia.py`, `bench/talk_reading_brief.md` | Lydia's tasks and check; the brief for more reading data |
| `tests/` | the agent with a scripted model, and the model as externals (a small model, a broken one) |

The models live in `~/.cache/pdl-models` (Qwen3-4B-Instruct-2507, its MLX conversions, the
adapter `Qwen3-4B-Instruct-2507-talk`). Results and lessons: `docs/notes.md`, "The agent
redesigned".

**To bring it back** into the game: in `examples/games/vaults/vaults.view`, run
`../../llm/talk/brannoc_llm.lp` (and `lydia_llm.lp`) instead of `brannoc.lp` (`lydia.lp`) in
the `:- program(...)` lines, and serve without `PDL_LLM=off`. The hooks it uses are still in
`talk_core.lp` (`llm_meant/1`, `llm_move/1`, `llm_say/1`: empty without it). Its tests:

    python -m pytest -q llm/tests
    python llm/bench/talk_train.py eval      # one model process at a time: about 5 GB
