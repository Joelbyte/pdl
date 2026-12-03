# Round 1, C (fight) and D (chaos): what the case memory cannot fix

The memory groups for these breaks are in `bench/talk_memory_lydia/round1_cd.jsonl`. The drops are in `drop_cd.txt` and the
scene tags in `scene_cd.txt`. The patterns below need rules, the harness or the records.

1. **Records beat memory even when they answer the wrong question kind.** "where is the bell" gets `bell_in_shrine` (where it
   *was*) three times running. "Brannoc is where?" gets `brannoc_who`. "wat if u die" gets `bell_over_stick` (what happens on
   success), and that line names "the twin" at trust 2, below the incense's trust 3. The kb match should check the question
   kind (where/now, who, what-if) before `mem_off_topic` hands the line to a record.
2. **`not_said` matches words, not meaning.** "you said an oath" after "I swore to bring it back" got "I don't recall saying
   that". The check needs synonyms (swore/oath/promise) or the topic of the last reply.
3. **Repeats go unnoticed.** The same question asked three times gets the same fact reworded three times. A rule over
   `said/3` could say "You asked that twice. ..." once, then answer more plainly.
4. **Two questions in one line.** The memory answers the first and names the second only for the pairs it has lines for. A
   rule that splits on "and", "also" or a second "?" would cover all pairs.
5. **"what?" after a reply.** The memory restates the last *topic* (one group per prev topic). A rule that re-says the
   last reply, shorter, from `said/3` would be exact.
6. **Low hit points are ignored.** At 3/30 hp, "what should I do?" gets general tactics. The memory covers this only when
   the line itself says "hurt" or "dying". A rule on `pc/5` hp (hp low and ask_help, so hurt advice first) would cover it.
7. **"Good." (`decline`/`ok_then`) answers negative statements:** "I don't have any potions left", "Don't kill it while
   I'm beside it". `ok_then` should need something pending (an offer or a question from Lydia).
8. **Fight-scene opener plus a full answer contradict each other.** "Not now. Left side. Help, or stand clear." followed
   by three sentences of answer (D3, and in wait D5 and D14). In fight, give either the bark or the answer, not both.
   In part, an unknown line should end at the parting opener, with no "Say it plainer." after it (C26, D35).
9. **Part-scene templates.** "why can't you stay" got `thank_sympathy` ("Thank you. That is kind.") and "will I see you
   again" got a farewell that also starts with "Thank you.": two thanks in a row. "i will miss you" got `promise_ack` ("I
   will hold you to that."). Feelings phrased "I will ..." should not read as promises.
10. **`welcome` assumes help.** The template "No thanks. We both lived." is wrong in wait and alone, where the player did
    not help. Gate it on the ally and part scenes. The memory groups that thank for help are now tagged ally/part.
11. **Order state in the dialogue** (C6-C11, C15: the harness does not set hold/ally after stay_here or leave_yes). The
    talk should also trust its own last order answer from `said/3`, so that "I wait here" is not followed by "I am at
    your side".
12. **Game facts the memory cannot know:** how many foes are left (C38), whether anything came by while Lydia waited (C8),
    and the level the player is on. The part scene is level 3, yet many lines say "the second floor". The memory groups
    that name the floor are now tagged out of part. A `gfact(depth, D)` would let rules count and name the floor.
13. **Trade template versus "no way back up".** "I do not trade. Brannoc does. Go to him." But Brannoc is on level 1 and
    the stairs only go down. Suggest "Brannoc does, up top." (The memory's shop lines say "up top" and "behind us now".)
14. **Gendered address read as a topic.** "Thanks, brother" pulled up Corwin. `r1c_thanks_kin` covers the common forms. A
    rule could treat brother/sister/sir/lady as address (a vocative after a comma or at the end of the line), not as a
    topic word.
15. **Trusted twin not chosen.** At trust 4, "so ur a woman?" gave the low-trust line again (D30), even though
    `lp_woman_are_you_trusted` exists. Check that the harness passes trust and that the `gguard` twin is picked. (The
    lore's rule of one hint per conversation still applies.)
