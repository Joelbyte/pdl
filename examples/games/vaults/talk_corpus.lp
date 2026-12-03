% talk_corpus.lp - what players say, and what they mean: ex(Id, Text, Intent), the examples
% talk_core.lp learns its intents from (counted, as naive Bayes). A seed, written by hand;
% bench/talk_distill.py grows it from conversations played by language models (players of
% many kinds, an oracle that labels them), and checks the result on others held out.
%
% Intents: greet bye thanks ask_name ask_how ask_self ask_wares ask_price buy haggle accept
% decline ask_about ask_help ask_why insult praise small_talk
ex(g1, "hello", greet). ex(g2, "hi there", greet). ex(g3, "hey", greet). ex(g4, "greetings, shopkeeper", greet).
ex(g5, "good morning", greet). ex(g6, "hail, friend", greet). ex(g7, "howdy", greet). ex(g8, "hello again", greet).
ex(g9, "hi, anyone here?", greet). ex(g10, "evening", greet).
ex(b1, "bye", bye). ex(b2, "goodbye", bye). ex(b3, "farewell", bye). ex(b4, "i have to go", bye).
ex(b5, "see you later", bye). ex(b6, "i'm leaving now", bye). ex(b7, "i'll be off then", bye). ex(b8, "later", bye).
ex(t1, "thanks", thanks). ex(t2, "thank you", thanks). ex(t3, "thanks a lot", thanks). ex(t4, "cheers", thanks).
ex(t5, "much appreciated", thanks). ex(t6, "thank you kindly", thanks). ex(t7, "i'm grateful", thanks).
ex(n1, "what is your name?", ask_name). ex(n2, "who are you?", ask_name). ex(n3, "what are you called?", ask_name).
ex(n4, "your name?", ask_name). ex(n5, "and you are?", ask_name). ex(n6, "who am i talking to", ask_name).
ex(h1, "how are you?", ask_how). ex(h2, "how are you doing", ask_how). ex(h3, "how is business", ask_how).
ex(h4, "are you well?", ask_how). ex(h5, "how do you feel", ask_how). ex(h6, "hows it going", ask_how).
ex(s1, "tell me about yourself", ask_self). ex(s2, "what is your story?", ask_self). ex(s3, "where are you from", ask_self).
ex(s4, "how did you lose your eye?", ask_self). ex(s5, "what did you do before", ask_self). ex(s6, "tell me your story", ask_self).
ex(w1, "what do you sell?", ask_wares). ex(w2, "what have you got?", ask_wares). ex(w3, "show me your wares", ask_wares).
ex(w4, "what's for sale", ask_wares). ex(w5, "what do you have", ask_wares). ex(w6, "what can i buy", ask_wares).
ex(w7, "let me see your goods", ask_wares). ex(w8, "anything for sale?", ask_wares). ex(w9, "what are you selling", ask_wares).
ex(p1, "how much is a potion?", ask_price). ex(p2, "what does the sword cost?", ask_price). ex(p3, "how much?", ask_price).
ex(p4, "price?", ask_price). ex(p5, "what's the price of that", ask_price). ex(p6, "how much for the blade", ask_price).
ex(p7, "how much does it cost", ask_price). ex(p8, "what are your prices", ask_price). ex(p9, "how much are potions", ask_price).
ex(p10, "what would that cost me", ask_price). ex(p11, "how many coins for a flask", ask_price).
ex(u1, "i want to buy a potion", buy). ex(u2, "i'll take it", buy). ex(u3, "give me two potions", buy).
ex(u4, "i'd like a healing potion", buy). ex(u5, "i need a better sword", buy). ex(u6, "sell me a potion", buy).
ex(u7, "i'll buy the blade", buy). ex(u8, "can i get three potions", buy). ex(u9, "one potion please", buy).
ex(u10, "i want that", buy). ex(u11, "i'll take two", buy). ex(u12, "let me buy a flask", buy).
ex(k1, "that's too expensive", haggle). ex(k2, "how about 10 gold", haggle). ex(k3, "can you go lower?", haggle).
ex(k4, "i'll give you 12", haggle). ex(k5, "too much", haggle). ex(k6, "any discount?", haggle).
ex(k7, "that's robbery", haggle). ex(k8, "make it cheaper", haggle). ex(k9, "i can pay 40", haggle).
ex(k10, "would you take 30 gold", haggle). ex(k11, "it's too steep", haggle). ex(k12, "lower the price", haggle).
ex(a1, "yes", accept). ex(a2, "deal", accept). ex(a3, "ok", accept). ex(a4, "sure", accept). ex(a5, "agreed", accept).
ex(a6, "yes please", accept). ex(a7, "alright, i'll pay", accept). ex(a8, "fine, done", accept). ex(a9, "yeah ok", accept).
ex(d1, "no", decline). ex(d2, "no thanks", decline). ex(d3, "not now", decline). ex(d4, "nope", decline).
ex(d5, "maybe later", decline). ex(d6, "i don't want it", decline). ex(d7, "never mind", decline). ex(d8, "nah", decline).
ex(o1, "tell me about the ember", ask_about). ex(o2, "what is the warden?", ask_about). ex(o3, "what do you know about the vaults", ask_about).
ex(o4, "who is the warden", ask_about). ex(o5, "any rumours?", ask_about). ex(o6, "what's down there", ask_about).
ex(o7, "tell me about kobolds", ask_about). ex(o8, "what's the ember", ask_about). ex(o9, "have you heard any news", ask_about).
ex(e1, "any advice?", ask_help). ex(e2, "can you help me", ask_help). ex(e3, "how do i survive down there", ask_help).
ex(e4, "what should i do", ask_help). ex(e5, "got any tips", ask_help). ex(e6, "what do you recommend", ask_help).
ex(y1, "why so expensive?", ask_why). ex(y2, "why does it cost so much", ask_why). ex(y3, "why that price", ask_why).
ex(y4, "why?", ask_why). ex(y5, "explain the price", ask_why).
ex(i1, "you're a thief", insult). ex(i2, "you idiot", insult). ex(i3, "shut up", insult). ex(i4, "you old crook", insult).
ex(i5, "what a scam", insult). ex(i6, "you're ugly", insult). ex(i7, "i hate you", insult). ex(i8, "liar", insult).
ex(r1, "you're very kind", praise). ex(r2, "nice shop", praise). ex(r3, "you are a good man", praise).
ex(r4, "i like you", praise). ex(r5, "great stuff", praise). ex(r6, "you're the best", praise). ex(r7, "you seem honest", praise).
ex(m1, "nice weather", small_talk). ex(m2, "it's cold down here", small_talk). ex(m3, "quiet day?", small_talk).
ex(m4, "lonely place", small_talk). ex(m5, "is it always this dark", small_talk). ex(m6, "busy day", small_talk).
ex(u13, "i'm hurt", buy). ex(u14, "i'm wounded, help me", buy). ex(u15, "i need healing", buy). ex(u16, "i'm bleeding", buy).
ex(p12, "what about the potion", ask_price). ex(p13, "and the blade?", ask_price). ex(p14, "what about a sword", ask_price).
ex(b9, "bye then", bye). ex(b10, "goodbye, brannoc", bye). ex(b11, "i'm off", bye).
