# More customer lines after a price is named (reading data)

The shopkeeper talker's reader (a small language model) confuses what customers say right after
the shopkeeper names a price: haggling read as declining, accepting read as declining, mild
grumbles and thanks read as declining. Write more such exchanges, each line tagged with its
correct reading.

For each character in `bench/talk_characters.json` (24 of them: use their goods ids and prices
from that file), write 12 two-line conversations:

1. the customer asks a price: `ask_price(Item, Qty)` (vary the item and the quantity 1 to 4, and
   the phrasing);
2. the customer reacts to the price the shopkeeper names (the price is Qty times the item's price,
   give or take a little), one of:
   - `haggle(N)`: offers a lower sum N, said in the line ("would you do 22?", "make it 10 and it's
     a deal", "28?? I'll give you 20", "how about twelve") - at least 4 of the 12;
   - `haggle(none)`: wants it cheaper, no sum ("bit steep", "any discount for a regular?", "can you
     do better?", "that's a lot for a scarf") - at least 2;
   - `accept`: takes it ("go on then", "fine, deal", "wrap it up", "yes please", "sold!", "ok ok
     you win") - at least 2;
   - `decline`: does not take it ("I'll leave it", "maybe another day", "no thanks, just looking")
     - at least 1;
   - and the odd one of: `insult` (mild: "that's daylight robbery, you old goose"), `thanks`,
     `buy(Item, Q2)` (a different quantity: "make it three then"), `purse(N)` ("I've only got 9
     gold"), `ask_why` ("why so dear?"), `ask_credit`.

Make the reactions varied and natural - terse, chatty, rude-but-mild, with typos, numbers as
digits or words. A number in haggle(N) or purse(N) must be said in the line; write it in the
term as digits.

Write strict JSON to `bench/talk_characters_more.json`: a list with one entry per character,
`{"name": <the character's name as in the file>, "conversations": [[{"line": ..., "reading": ...},
{"line": ..., "reading": ...}], ...]}`. Check it parses, and that every Item is one of that
character's goods ids. Report only the path and the number of conversations.
