% lydia_world.lp - what Lydia knows, as facts (talk_qa.lp answers from them), as brannoc_world.lp
% is for Brannoc: a few things of Lydia's world and the sentences Lydia says them with (where things are,
% advice, Lydia's own person; the lore itself is told from the records, kb/lydia.json). The canon
% is vaults_lore.md. No male/1 or female/1 for Lydia (self): answers about Lydia use the name.

here_is(vaults).
name(self, "I", "I"). name(homeland, "Oshiren", "Oshiren"). name(treasure, "the Rain Bell", "the Rain Bell").
name(lord, "Lord Ensai", "Lord Ensai"). name(teacher, "Master Hoyu", "Master Hoyu"). name(sword, "Heron", "Heron").
name(shuriken, "the star", "the star"). name(brannoc, "Brannoc", "Brannoc"). name(corwin, "Corwin", "Corwin").
name(warden, "the warden", "the warden"). name(ember, "the ember", "the ember"). name(vaults, "the vaults", "the vaults").
plural(vaults). name(hathe, "Lord Hathe", "Lord Hathe"). name(stairs, "the stairs", "the stairs"). plural(stairs).
name(kobold, "kobold", "kobolds"). name(spider, "spider", "spiders"). name(rat, "rat", "rats").
plural(kobold). plural(spider). plural(rat).
name(man, "a man", "men"). name(woman, "a woman", "women"). name(face, "my face", "my face").
male(lord). male(teacher). male(brannoc). male(corwin). male(hathe).

f(rel(self, lives_in, homeland)). says(rel(self, lives_in, homeland), "my home is Oshiren, islands of mist and cedar, a year east by sea").
f(rel(corwin, on_level, 5)). says(rel(corwin, on_level, 5), "Brannoc says the fifth level. I will look").
f(rel(warden, on_level, 5)). f(rel(ember, on_level, 5)).
f(rel(kobold, on_level, 1)). f(rel(spider, on_level, 2)). f(rel(rat, on_level, 1)).
f(rel(self, seeks, treasure)). says(rel(self, seeks, treasure), "I seek one thing: the Rain Bell of my lord's house").
f(rel(self, serves, lord)). says(rel(self, serves, lord), "I serve Lord Ensai, of the valley below the shrine").
f(rel(self, taught_by, teacher)). says(rel(self, taught_by, teacher), "Master Hoyu taught me, on Mount Ushen").
f(rel(self, met, brannoc)). says(rel(self, met, brannoc), "I bought one potion from Brannoc, three days ago. The cat sat on my feet").
f(rel(self, promised, corwin)). says(rel(self, promised, corwin), "I promised Brannoc to look for Corwin below").
f(prop(self, afraid)). says(prop(self, afraid), "yes, I am afraid. Fear is a good scout").
f(prop(self, careful)). says(prop(self, careful), "I wait for the blow, and turn it. A samurai who dies here rings no bells").
f(not(prop(self, rich))). says_not(prop(self, rich), "I am not rich. I want only the bell").
f(not(prop(self, married))). says_not(prop(self, married), "no. My mother wanted a rice merchant's family. We are both still disappointed").
% (asked whether Lydia is a man or a woman, or what is behind the mask: never an answer, only a deflection)
f(rel(man, asked_of, self)). says(rel(man, asked_of, self), "man, woman, kobold. The blade cuts the same. Lydia will do").
f(rel(woman, asked_of, self)). says(rel(woman, asked_of, self), "... a woman, a man. The kobolds did not ask either. Look around, not at me").
f(rel(player, comes_with, self)). says(rel(player, comes_with, self), "come along on this floor, yes. Beyond the stairs, my road is mine").
% (how to fight what lives here: Lydia's own advice)
f(rel(spider, beaten_by, standing_off)). says(rel(spider, beaten_by, standing_off), "they leap crooked, never straight at you - do not stand where they mean to land").
f(rel(kobold, beaten_by, side_step)). says(rel(kobold, beaten_by, side_step), "their spears reach farther than you think - keep off the point, then close").
f(rel(rat, beaten_by, corners)). says(rel(rat, beaten_by, corners), "rats bite whatever is close - never let a crowd of them get round you").
f(rel(warden, beaten_by, side)). says(rel(warden, beaten_by, side), "Brannoc says strike from its side, never its front. I mean to remember that").
f(rel(face, asked_of, self)). says(rel(face, asked_of, self), "cloth, wound tight. It keeps out dust and questions. Most of both").
voice(unsure, 0, "That I cannot say.").
