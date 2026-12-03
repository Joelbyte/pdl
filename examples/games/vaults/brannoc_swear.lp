% brannoc_swear.lp - Brannoc's oaths: the dials of talk_swear.lp (included here) for him, the nouns
% he curses, and the lexicon - authentic oaths, exclamations and insults of the 17th to 19th
% centuries, each with its source or period. Hand-kept (no generator): add a row with the next id.
%
% An old delver who swears like the vaults taught him: glad, warm oaths and rough affection ("you
% old rogue", "by thunder"); cross, meaner and aimed at you ("you scurvy lickspittle", "rot you").
% His own hand-written oaths (insult_line/3 in brannoc.lp) are not doubled: swear_marker/1.
%
% Kinds: excl (leads a reply), oath (leads, or closes a statement), person (said to the player),
% person_adj (before a person), thing (before a noun). Level 0 warm .. 3 mean. Direct: yes, aimed
% at the one spoken to. G = Grose, A Dictionary of the Vulgar Tongue (1811): "(checked)" entries
% were looked up in the 1811 text.
:- include('talk_swear.lp').

% ---------------------------------------------------------------- the two dials
swear_density(30).   % per cent of his replies with an oath, at the neutral attitude (cross: up to twice)
swear_insult(1).     % the meanest level said at the neutral attitude (glad: 0, cross: 2-3)

% what he curses (lower case: never a name) - "the blasted kobolds"
swear_noun(kobolds). swear_noun(kobold). swear_noun(rats). swear_noun(spiders). swear_noun(spider).
swear_noun(skeletons). swear_noun(ghouls). swear_noun(ogres). swear_noun(ogre). swear_noun(wraiths).
swear_noun(warden). swear_noun(stairs). swear_noun(stair). swear_noun(vaults). swear_noun(dark).
swear_noun(ember). swear_noun(ceiling). swear_noun(lintel). swear_noun(doorframe). swear_noun(monsters).
swear_noun(creatures). swear_noun(things). swear_noun(levels). swear_noun(level). swear_noun(deep).
swear_noun(damp). swear_noun(cold). swear_noun(rope). swear_noun(lord). swear_noun(roof). swear_noun(packs).
% his own oaths, already in a line: no second one
swear_marker(bloody). swear_marker(damn). swear_marker(damned). swear_marker(hell). swear_marker(blast).
swear_marker(blasted). swear_marker(rot). swear_marker(devil). swear_marker(deuce). swear_marker(cinders).
swear_marker(mildew). swear_marker('corwin\'s bones'). swear_marker('corwin\'s lantern'). swear_marker(rust).
% sombre words: his brother, the dead - a reply with one gets no oath
swear_hush(corwin). swear_hush('corwin\'s'). swear_hush(brother). swear_hush('brother\'s'). swear_hush(buried).
swear_hush(bury). swear_hush(grave). swear_hush(mourn). swear_hush(died). swear_hush(death). swear_hush(body).

% ---------------------------------------------------------------- the lexicon
% swear(Id, Text, Kind, Level, Direct, Note).
swear(1, "zounds", excl, 0, no, "'God's wounds'; Fielding, Tom Jones (1749); Sheridan, The Rivals (1775)").
swear(2, "gadzooks", excl, 0, no, "'God's hooks'; late 17th-18th c.").
swear(3, "odds bodkins", excl, 0, no, "'God's body'; 17th-18th c. minced oath").
swear(4, "egad", excl, 0, no, "'ah God'; Congreve, Farquhar, 1690s-1700s").
swear(5, "odso", excl, 0, no, "'gadso'; 18th c. comedy").
swear(6, "'sbodikins", excl, 0, no, "'God's little body'; 17th c.").
swear(7, "'sdeath", excl, 1, no, "'God's death'; Congreve, Sheridan, 17th-18th c.").
swear(8, "'sblood", excl, 1, no, "'God's blood'; Jonson, Shakespeare, 17th c.").
swear(9, "'slid", excl, 0, no, "'God's eyelid'; Jonson, early 17th c.").
swear(10, "'snails", excl, 0, no, "'God's nails'; 17th c.").
swear(11, "'swounds", excl, 1, no, "variant of zounds; 17th c.").
swear(12, "oons", excl, 1, no, "'wounds'; 18th c., Fielding's Squire Western").
swear(13, "odzookers", excl, 0, no, "Fielding, Tom Jones (1749), Squire Western").
swear(14, "odds fish", excl, 0, no, "'God's flesh'; Charles II's oath, late 17th c.").
swear(15, "odds life", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres").
swear(16, "odds whips and wheels", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres' 'oaths referential'").
swear(17, "odds triggers and flints", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres").
swear(18, "odds hilts and blades", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres").
swear(19, "odds jigs and tabors", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres").
swear(20, "odds frogs and tambours", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres").
swear(21, "odds crowns and laurels", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres").
swear(22, "odds blushes and blooms", excl, 0, no, "Sheridan, The Rivals (1775), Bob Acres").
swear(23, "odds my life", excl, 0, no, "18th c. comedy").
swear(24, "good lack", excl, 0, no, "17th-18th c.").
swear(25, "lack-a-day", excl, 0, no, "'alack the day'; 1690s on").
swear(26, "alack", excl, 0, no, "17th-18th c.").
swear(27, "welladay", excl, 0, no, "old exclamation of sorrow, still in 18th-c. ballads").
swear(28, "heyday", excl, 0, no, "exclamation of surprise; 17th-18th c. plays").
swear(29, "lawks", excl, 0, no, "'Lord'; 1760s on").
swear(30, "lawk-a-mussy", excl, 0, no, "'Lord have mercy'; 19th c.").
swear(31, "lor' bless me", excl, 0, no, "19th c.; Dickens").
swear(32, "bless my soul", excl, 0, no, "18th-19th c.").
swear(33, "bless me", excl, 0, no, "18th-19th c.").
swear(34, "mercy on us", excl, 0, no, "18th-19th c.").
swear(35, "my stars", excl, 0, no, "18th c.").
swear(36, "my stars and garters", excl, 0, no, "late 18th c.").
swear(37, "my eye and Betty Martin", excl, 0, no, "disbelief: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(38, "my eye", excl, 0, no, "disbelief; 1820s").
swear(39, "ye gods", excl, 0, no, "17th c. on").
swear(40, "ye gods and little fishes", excl, 0, no, "1880s").
swear(41, "gemini", excl, 0, no, "1660s ('jiminy')").
swear(42, "jiminy", excl, 0, no, "1800s").
swear(43, "jumping Jehoshaphat", excl, 0, no, "1860s, American").
swear(44, "gee whillikins", excl, 0, no, "1850s, American").
swear(45, "holy smoke", excl, 0, no, "1880s").
swear(46, "well, I'm blessed", excl, 0, no, "19th c.").
swear(47, "well, I never", excl, 0, no, "19th c.").
swear(48, "I'll be jiggered", excl, 0, no, "1830s; Dickens").
swear(49, "I'll be blowed", excl, 0, no, "1780s on, sailors").
swear(50, "I'll be switched", excl, 0, no, "1830s, American").
swear(51, "I'll be danged", excl, 1, no, "19th c., American").
swear(52, "I'll be hanged", excl, 1, no, "17th c. on").
swear(53, "good heavens", excl, 0, no, "18th c.").
swear(54, "merciful heavens", excl, 0, no, "18th-19th c.").
swear(55, "goodness gracious", excl, 0, no, "18th c.").
swear(56, "gracious me", excl, 0, no, "19th c.").
swear(57, "heart alive", excl, 0, no, "19th c.").
swear(58, "sakes alive", excl, 0, no, "1840s, American").
swear(59, "land sakes", excl, 0, no, "1840s, American").
swear(60, "strewth", excl, 0, no, "'God's truth'; 1890s").
swear(61, "blimey", excl, 0, no, "'blind me'; 1880s").
swear(62, "gorblimey", excl, 0, no, "'God blind me'; 1870s-90s").
swear(63, "crikey", excl, 0, no, "1830s").
swear(64, "great Scott", excl, 0, no, "1850s").
swear(65, "great guns", excl, 0, no, "1890s").
swear(66, "hoity-toity", excl, 0, no, "at airs and graces; 1690s").
swear(67, "pshaw", excl, 0, no, "1650s on").
swear(68, "pish", excl, 0, no, "1590s on").
swear(69, "tush", excl, 0, no, "16th-19th c.").
swear(70, "fiddlesticks", excl, 0, no, "17th c. on").
swear(71, "fiddle-de-dee", excl, 0, no, "1780s").
swear(72, "fiddle-faddle", excl, 0, no, "16th c. on").
swear(73, "fudge", excl, 0, no, "nonsense; Goldsmith, The Vicar of Wakefield (1766)").
swear(74, "humbug", excl, 0, no, "1750s; Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(75, "gammon", excl, 0, no, "nonsense; 18th-19th c., Dickens ('gammon and spinach')").
swear(76, "balderdash", excl, 0, no, "nonsense; 17th c. on").
swear(77, "poppycock", excl, 0, no, "1850s, American").
swear(78, "stuff and nonsense", excl, 0, no, "18th-19th c.").
swear(79, "bosh", excl, 0, no, "1830s").
swear(80, "flapdoodle", excl, 0, no, "1830s").
swear(81, "twaddle", excl, 0, no, "1780s").
swear(82, "tommyrot", excl, 0, no, "1880s").
swear(83, "flummery", excl, 0, no, "empty compliment; Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(84, "botheration", excl, 0, no, "1790s").
swear(85, "drat", excl, 0, no, "'God rot'; 1810s").
swear(86, "strike me pink", excl, 0, no, "1890s").
swear(87, "strike me dead", excl, 1, no, "18th c.").
swear(88, "strike me blind", excl, 1, no, "18th-19th c.").
swear(89, "blow me down", excl, 0, no, "19th c., sailors").
swear(90, "what the dickens", excl, 0, no, "Shakespeare (1598); common in the 18th c.").
swear(91, "what the deuce", excl, 1, no, "1690s on").
swear(92, "what the devil", excl, 1, no, "17th c. on").
swear(93, "the deuce", excl, 1, no, "1690s on").
swear(94, "the devil and all", excl, 1, no, "17th-18th c.").
swear(95, "thunder and lightning", excl, 0, no, "18th-19th c.").
swear(96, "thunder and turf", excl, 0, no, "19th c.").
swear(97, "thunder and fury", excl, 1, no, "18th-19th c.").
swear(98, "blood and thunder", excl, 1, no, "Smollett, Roderick Random (1748)").
swear(99, "fire and fury", excl, 1, no, "19th c.").
swear(100, "fire and brimstone", excl, 1, no, "17th c. on").
swear(101, "blood and wounds", excl, 2, no, "18th c. sailors").
swear(102, "death and the devil", excl, 2, no, "18th c.").
swear(103, "death and damnation", excl, 2, no, "18th c.").
swear(104, "hell and damnation", excl, 2, no, "19th c.").
swear(105, "hell and fury", excl, 2, no, "18th-19th c.").
swear(106, "damnation", excl, 2, no, "18th c.").
swear(107, "by thunder", oath, 0, no, "18th-19th c.").
swear(108, "by George", oath, 0, no, "1730s on").
swear(109, "by gum", oath, 0, no, "1800s").
swear(110, "by golly", oath, 0, no, "1740s").
swear(111, "by gosh", oath, 0, no, "1750s").
swear(112, "by jingo", oath, 0, no, "1670s (conjurors' word); 18th c.").
swear(113, "by the living jingo", oath, 0, no, "Goldsmith, The Vicar of Wakefield (1766)").
swear(114, "by the powers", oath, 0, no, "18th-19th c.").
swear(115, "by the Lord Harry", oath, 0, no, "Congreve, 1690s").
swear(116, "by my halidom", oath, 0, no, "old ('holiness'); revived by Scott, 1820s").
swear(117, "by my troth", oath, 0, no, "17th c.").
swear(118, "by the mass", oath, 0, no, "16th-17th c.").
swear(119, "by cock and pie", oath, 0, no, "Shakespeare, Merry Wives (1597); 17th c.").
swear(120, "by the rood", oath, 0, no, "old ('by the cross'), in 18th-19th c. historical tales").
swear(121, "by heaven", oath, 1, no, "17th c. on").
swear(122, "by all that's holy", oath, 1, no, "19th c.").
swear(123, "by the great horn spoon", oath, 0, no, "1840s, American sailors").
swear(124, "as I live", oath, 0, no, "17th c. on").
swear(125, "I'll be bound", oath, 0, no, "16th c. on; 18th-19th c. common").
swear(126, "upon my soul", oath, 0, no, "18th c.").
swear(127, "'pon my word", oath, 0, no, "18th-19th c.").
swear(128, "'pon my honour", oath, 0, no, "18th c.").
swear(129, "stap my vitals", oath, 0, no, "Vanbrugh, The Relapse (1696), Lord Foppington").
swear(130, "split me", oath, 1, no, "fops' oath, late 17th-18th c. comedy").
swear(131, "sink me", oath, 1, no, "18th-19th c., sailors").
swear(132, "shiver my timbers", oath, 0, no, "Marryat, Jacob Faithful (1835)").
swear(133, "blow me", oath, 0, no, "1780s on, sailors").
swear(134, "dash my wig", oath, 0, no, "1790s; 19th c.").
swear(135, "dash my buttons", oath, 0, no, "19th c.").
swear(136, "rot me", oath, 1, no, "18th c.").
swear(137, "burn me", oath, 1, no, "18th c.").
swear(138, "hang me", oath, 1, no, "17th-18th c.").
swear(139, "drat it", oath, 0, no, "1810s").
swear(140, "dash it", oath, 0, no, "1800s").
swear(141, "dash it all", oath, 0, no, "1880s").
swear(142, "darn it", oath, 0, no, "1780s, American").
swear(143, "dang it", oath, 1, no, "1790s, American").
swear(144, "confound it", oath, 1, no, "18th c.").
swear(145, "confound it all", oath, 1, no, "18th-19th c.").
swear(146, "hang it", oath, 1, no, "17th-18th c.").
swear(147, "hang it all", oath, 1, no, "18th-19th c.").
swear(148, "rot it", oath, 1, no, "18th c.").
swear(149, "blast it", oath, 1, no, "19th c.").
swear(150, "burn it", oath, 1, no, "18th c.").
swear(151, "deuce take it", oath, 1, no, "1690s on").
swear(152, "devil take it", oath, 1, no, "17th c. on").
swear(153, "the devil fly away with it", oath, 1, no, "18th c.").
swear(154, "devil take the hindmost", oath, 1, no, "17th c. proverb").
swear(155, "plague take it", oath, 1, no, "17th c.").
swear(156, "a plague on it", oath, 1, no, "Shakespeare; 17th c.").
swear(157, "a murrain on it", oath, 1, no, "Shakespeare; 17th c.").
swear(158, "and be hanged to it", oath, 1, no, "18th c.").
swear(159, "a pox on it", oath, 2, no, "17th-18th c.").
swear(160, "pox take it", oath, 2, no, "17th-18th c.").
swear(161, "damn it", oath, 2, no, "18th c.").
swear(162, "damme", oath, 2, no, "'damn me'; 17th-18th c. (Grose, Dict. of the Vulgar Tongue 1811 (checked): DAMME BOY)").
swear(163, "damn and blast it", oath, 2, no, "19th c.").
swear(164, "and be damned to it", oath, 2, no, "18th c.").
swear(165, "drat you", oath, 1, yes, "19th c.").
swear(166, "go to Jericho", oath, 1, yes, "'go away'; 1630s on").
swear(167, "go to Bath", oath, 1, yes, "'go away'; 19th c.").
swear(168, "confound you", oath, 2, yes, "18th c.").
swear(169, "hang you", oath, 2, yes, "17th-18th c.").
swear(170, "rot you", oath, 2, yes, "18th c.").
swear(171, "plague take you", oath, 2, yes, "17th c.").
swear(172, "a plague on you", oath, 2, yes, "Shakespeare; 17th c.").
swear(173, "a murrain on you", oath, 2, yes, "Shakespeare; 17th c.").
swear(174, "devil take you", oath, 2, yes, "17th c. on").
swear(175, "deuce take you", oath, 2, yes, "18th c.").
swear(176, "the devil fly away with you", oath, 2, yes, "18th c.").
swear(177, "hang your impudence", oath, 2, yes, "18th c.").
swear(178, "confound your impudence", oath, 2, yes, "18th c.").
swear(179, "and be hanged to you", oath, 2, yes, "18th c.").
swear(180, "go hang", oath, 2, yes, "17th c. on").
swear(181, "go to the devil", oath, 2, yes, "17th-19th c.").
swear(182, "burn you", oath, 2, yes, "18th c.").
swear(183, "curse you", oath, 2, yes, "18th-19th c.").
swear(184, "a pox on you", oath, 3, yes, "17th-18th c.").
swear(185, "pox take you", oath, 3, yes, "17th-18th c.").
swear(186, "plague rot you", oath, 3, yes, "17th-18th c.").
swear(187, "rot your bones", oath, 3, yes, "18th-19th c.").
swear(188, "damn your eyes", oath, 3, yes, "18th c. sailors").
swear(189, "blast your eyes", oath, 3, yes, "19th c. sailors").
swear(190, "damn you", oath, 3, yes, "18th c.").
swear(191, "and be damned to you", oath, 3, yes, "18th c.").
swear(192, "rogue", person, 0, yes, "16th c. on; fond as often as not").
swear(193, "rascal", person, 0, yes, "16th c. on").
swear(194, "scamp", person, 0, yes, "1780s").
swear(195, "scapegrace", person, 0, yes, "1800s").
swear(196, "rapscallion", person, 0, yes, "1690s").
swear(197, "scallywag", person, 0, yes, "1840s, American").
swear(198, "varmint", person, 0, yes, "1770s ('vermin', said of a rascal)").
swear(199, "dog", person, 0, yes, "'you sly dog'; 18th c.").
swear(200, "jolly dog", person, 0, yes, "a merry fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(201, "codger", person, 0, yes, "an old fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(202, "wag", person, 0, yes, "a joker; 16th c. on").
swear(203, "madcap", person, 0, yes, "1580s on").
swear(204, "harum-scarum", person, 0, yes, "1670s on").
swear(205, "buck", person, 0, yes, "a dashing fellow; 18th c.").
swear(206, "spark", person, 0, yes, "a lively young fellow; 17th-18th c.").
swear(207, "chatterbox", person, 0, yes, "1770s").
swear(208, "imp", person, 0, yes, "17th c. on").
swear(209, "old salt", person, 0, yes, "a seasoned sailor; 1840s").
swear(210, "sea-dog", person, 0, yes, "an old sailor; 19th c.").
swear(211, "my hearty", person, 0, yes, "sailors' address; 1830s").
swear(212, "my bully rook", person, 0, yes, "Shakespeare, Merry Wives (1597); a fine fellow").
swear(213, "my bully", person, 0, yes, "a fine fellow; 17th c.").
swear(214, "jackanapes", person, 1, yes, "a pert little fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(215, "noddy", person, 1, yes, "a simpleton: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(216, "tomnoddy", person, 1, yes, "1820s").
swear(217, "nokes", person, 1, yes, "a ninny: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(218, "ninny", person, 1, yes, "a simpleton: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(219, "ninnyhammer", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked) (under NINNY)").
swear(220, "nincompoop", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked) (NICKUMPOOP, NINCUMPOOP)").
swear(221, "nigmenog", person, 1, yes, "a very silly fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(222, "nizey", person, 1, yes, "a soft simple fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked) (under NICKIN)").
swear(223, "simkin", person, 1, yes, "a foolish fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(224, "sapskull", person, 1, yes, "a simple fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked) (SAPSCULL)").
swear(225, "noodle", person, 1, yes, "1750s").
swear(226, "numskull", person, 1, yes, "1720s; Grose, Dict. of the Vulgar Tongue 1811 (checked) (NUMBSCULL)").
swear(227, "dunderhead", person, 1, yes, "1620s").
swear(228, "dunderpate", person, 1, yes, "17th c.").
swear(229, "blockhead", person, 1, yes, "16th c. on").
swear(230, "loggerhead", person, 1, yes, "a blockhead: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(231, "jolterhead", person, 1, yes, "a stupid fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked) (JOLTER HEAD)").
swear(232, "chucklehead", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked) (CHUCKLE-HEADED)").
swear(233, "beetle-head", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked) (BEETLE-HEADED)").
swear(234, "buffle-head", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked) (BUFFLE-HEADED)").
swear(235, "addle-pate", person, 1, yes, "a foolish fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(236, "rattle-pate", person, 1, yes, "17th c.").
swear(237, "shallow-pate", person, 1, yes, "17th c.").
swear(238, "clodpole", person, 1, yes, "Shakespeare, Twelfth Night (1601)").
swear(239, "clodpate", person, 1, yes, "1630s").
swear(240, "mooncalf", person, 1, yes, "Shakespeare, The Tempest (1611)").
swear(241, "lack-wit", person, 1, yes, "17th c.").
swear(242, "lackbrain", person, 1, yes, "Shakespeare, 1 Henry IV (1597)").
swear(243, "jingle-brains", person, 1, yes, "a wild thoughtless fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(244, "goosecap", person, 1, yes, "a silly fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(245, "gudgeon", person, 1, yes, "one easily imposed on: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(246, "gull", person, 1, yes, "a credulous fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(247, "pigeon", person, 1, yes, "a silly fellow easily fleeced: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(248, "greenhorn", person, 1, yes, "a novice: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(249, "booby", person, 1, yes, "an awkward lout: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(250, "looby", person, 1, yes, "an awkward ignorant fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(251, "lout", person, 1, yes, "a clumsy stupid fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(252, "clunch", person, 1, yes, "an awkward clownish fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(253, "lubber", person, 1, yes, "an awkward fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(254, "landlubber", person, 1, yes, "sailors' word, 1700 on").
swear(255, "swab", person, 1, yes, "sailors' insult; 18th c.").
swear(256, "gawk", person, 1, yes, "1830s; Grose, Dict. of the Vulgar Tongue 1811 (checked) (GAWKEY)").
swear(257, "gollumpus", person, 1, yes, "a large clumsy fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(258, "lollpoop", person, 1, yes, "a lazy idle drone: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(259, "lazybones", person, 1, yes, "1590s on").
swear(260, "slugabed", person, 1, yes, "Shakespeare, Romeo and Juliet (1597)").
swear(261, "lie-abed", person, 1, yes, "17th c. on").
swear(262, "slowcoach", person, 1, yes, "Dickens, Pickwick Papers (1837)").
swear(263, "sluggard", person, 1, yes, "16th c. on").
swear(264, "fopdoodle", person, 1, yes, "a fool; 17th c.").
swear(265, "fop", person, 1, yes, "17th c. on").
swear(266, "fopling", person, 1, yes, "17th c.").
swear(267, "coxcomb", person, 1, yes, "a vain fop: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(268, "popinjay", person, 1, yes, "16th c. on").
swear(269, "macaroni", person, 1, yes, "a dandy: Grose, Dict. of the Vulgar Tongue 1811 (checked) (MACCARONI)").
swear(270, "jack-a-dandy", person, 1, yes, "17th-18th c.").
swear(271, "dandiprat", person, 1, yes, "a trifling fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked) (DANDY PRAT)").
swear(272, "whippersnapper", person, 1, yes, "a diminutive fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(273, "puppy", person, 1, yes, "a conceited coxcomb: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(274, "wiseacre", person, 1, yes, "a conceited fool: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(275, "quidnunc", person, 1, yes, "a busybody after news; The Tatler (1709); Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(276, "rattle", person, 1, yes, "a chatterer; 18th c.").
swear(277, "windbag", person, 1, yes, "1820s").
swear(278, "blatherskite", person, 1, yes, "Scots 1650s; American 1840s").
swear(279, "gasbag", person, 1, yes, "1880s").
swear(280, "merry-andrew", person, 1, yes, "a buffoon: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(281, "jack-pudding", person, 1, yes, "a mountebank's jester: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(282, "tomfool", person, 1, yes, "17th-18th c.").
swear(283, "zany", person, 1, yes, "a clown's assistant; 17th c. on").
swear(284, "mumpsimus", person, 1, yes, "one stuck in his errors; Henry VIII's speech (1545)").
swear(285, "scobberlotcher", person, 1, yes, "an idler; 18th-c. slang in word-lore lists (not in Grose 1811: checked)").
swear(286, "smellfungus", person, 1, yes, "a grumbler; Sterne, A Sentimental Journey (1768)").
swear(287, "grumbletonian", person, 1, yes, "a grumbler; 1690s").
swear(288, "crosspatch", person, 1, yes, "a peevish person: Grose, Dict. of the Vulgar Tongue 1811 (checked) (CROSS PATCH)").
swear(289, "curmudgeon", person, 1, yes, "16th c. on").
swear(290, "killjoy", person, 1, yes, "1770s").
swear(291, "wet blanket", person, 1, yes, "1850s").
swear(292, "spoilsport", person, 1, yes, "1800s").
swear(293, "hobbledehoy", person, 1, yes, "half man, half boy: Grose, Dict. of the Vulgar Tongue 1811 (checked) (HOBBERDEHOY)").
swear(294, "lummox", person, 1, yes, "1820s, American").
swear(295, "galoot", person, 1, yes, "1810s, sailors").
swear(296, "dolt", person, 1, yes, "16th c. on").
swear(297, "oaf", person, 1, yes, "17th c. on").
swear(298, "dullard", person, 1, yes, "16th c. on").
swear(299, "dunce", person, 1, yes, "16th c. on").
swear(300, "simpleton", person, 1, yes, "17th c. on").
swear(301, "muttonhead", person, 1, yes, "1800s").
swear(302, "chowderhead", person, 1, yes, "1810s, American").
swear(303, "pudding-head", person, 1, yes, "1720s").
swear(304, "saphead", person, 1, yes, "1790s").
swear(305, "muggins", person, 1, yes, "1850s").
swear(306, "juggins", person, 1, yes, "1880s").
swear(307, "gaby", person, 1, yes, "a simpleton; 1790s").
swear(308, "gowk", person, 1, yes, "a fool; Scots, 18th c.").
swear(309, "gump", person, 1, yes, "1820s, American").
swear(310, "goose", person, 1, yes, "16th c. on").
swear(311, "tosspot", person, 1, yes, "a toper; 16th c. on").
swear(312, "malt-worm", person, 1, yes, "a toper; Shakespeare, 1 Henry IV (1597)").
swear(313, "guzzler", person, 1, yes, "1700s").
swear(314, "gormandizer", person, 1, yes, "16th c. on").
swear(315, "prig", person, 1, yes, "a conceited coxcomb: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(316, "humbug", person, 1, yes, "an impostor; 1750s").
swear(317, "bamboozler", person, 1, yes, "Swift's day, 1700s").
swear(318, "hornswoggler", person, 1, yes, "1820s, American").
swear(319, "braggart", person, 1, yes, "16th c. on").
swear(320, "braggadocio", person, 1, yes, "Spenser (1590)").
swear(321, "blusterer", person, 1, yes, "17th c. on").
swear(322, "scaramouch", person, 1, yes, "1660s").
swear(323, "cockalorum", person, 1, yes, "a self-important little man; 1710s").
swear(324, "jackstraw", person, 1, yes, "a man of no substance; 16th-17th c.").
swear(325, "wastrel", person, 1, yes, "1840s").
swear(326, "ne'er-do-well", person, 1, yes, "1730s").
swear(327, "good-for-nothing", person, 1, yes, "1710s").
swear(328, "pinchpenny", person, 1, yes, "15th c. on").
swear(329, "ragamuffin", person, 1, yes, "a ragged fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(330, "tatterdemalion", person, 1, yes, "17th c.").
swear(331, "scarecrow", person, 1, yes, "17th c. on").
swear(332, "rantipole", person, 1, yes, "a rude romping fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(333, "hellion", person, 1, yes, "1840s, American").
swear(334, "cully", person, 1, yes, "a dupe: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(335, "lickspittle", person, 2, yes, "a parasite or talebearer: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(336, "toady", person, 2, yes, "1820s").
swear(337, "bootlicker", person, 2, yes, "1840s, American").
swear(338, "sponger", person, 2, yes, "1670s; Grose, Dict. of the Vulgar Tongue 1811 (checked) (SPUNGE)").
swear(339, "smell-feast", person, 2, yes, "a parasite; 16th-17th c.").
swear(340, "pickthank", person, 2, yes, "a sycophant; Shakespeare, 1 Henry IV (1597)").
swear(341, "lick-trencher", person, 2, yes, "a parasite; 16th-17th c.").
swear(342, "turncoat", person, 2, yes, "16th c. on").
swear(343, "sharper", person, 2, yes, "a cheat: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(344, "rook", person, 2, yes, "a cheat at play: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(345, "cozener", person, 2, yes, "a cheat; 17th c.").
swear(346, "mountebank", person, 2, yes, "16th c. on").
swear(347, "snollygoster", person, 2, yes, "a shrewd unprincipled fellow; 1840s, American").
swear(348, "skinflint", person, 2, yes, "a miser: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(349, "muckworm", person, 2, yes, "a miser: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(350, "hunks", person, 2, yes, "a covetous miserable fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(351, "scrub", person, 2, yes, "a low mean fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(352, "shabbaroon", person, 2, yes, "a shabby mean-spirited fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(353, "sneaksby", person, 2, yes, "a mean-spirited fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(354, "sneak", person, 2, yes, "17th c. on").
swear(355, "hector", person, 2, yes, "a swaggering coward: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(356, "damme-boy", person, 2, yes, "a roaring blustering fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(357, "jack-in-office", person, 2, yes, "an insolent fellow in authority: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(358, "ruffian", person, 2, yes, "16th c. on").
swear(359, "rakehell", person, 2, yes, "16th c. on").
swear(360, "reprobate", person, 2, yes, "17th c. on").
swear(361, "skulker", person, 2, yes, "a shirker; 18th c. sailors and soldiers").
swear(362, "malingerer", person, 2, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked) (MALINGEROR)").
swear(363, "poltroon", person, 2, yes, "a coward; 16th c. on").
swear(364, "craven", person, 2, yes, "a coward; 16th c. on").
swear(365, "milksop", person, 2, yes, "a coward; 14th c. on").
swear(366, "dastard", person, 2, yes, "a coward; 15th c. on").
swear(367, "recreant", person, 2, yes, "a coward; 16th c. on").
swear(368, "caitiff", person, 2, yes, "a wretch; old, still in 18th-19th c. verse").
swear(369, "lily-liver", person, 2, yes, "Shakespeare, Macbeth ('lily-livered')").
swear(370, "chicken-heart", person, 2, yes, "1680s").
swear(371, "knave", person, 2, yes, "16th c. on").
swear(372, "varlet", person, 2, yes, "16th c. on").
swear(373, "villain", person, 2, yes, "16th c. on").
swear(374, "scoundrel", person, 2, yes, "1580s on").
swear(375, "blackguard", person, 2, yes, "a shabby mean fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked) (BLACK GUARD)").
swear(376, "gallows-bird", person, 2, yes, "a thief: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(377, "scape-gallows", person, 2, yes, "one who has cheated the gallows: Grose, Dict. of the Vulgar Tongue 1811 (checked) (SCAPEGALLOWS)").
swear(378, "Newgate-bird", person, 2, yes, "a thief often caged in Newgate: Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(379, "crack-halter", person, 2, yes, "one born to be hanged; 16th-17th c.").
swear(380, "hempseed", person, 2, yes, "Shakespeare, 2 Henry IV; Grose, Dict. of the Vulgar Tongue 1811 (checked) (HEMP: a graceless boy)").
swear(381, "jailbird", person, 2, yes, "17th c. on").
swear(382, "cutpurse", person, 2, yes, "16th-17th c.").
swear(383, "footpad", person, 2, yes, "18th c.").
swear(384, "pickpocket", person, 2, yes, "16th c. on").
swear(385, "pettifogger", person, 2, yes, "a petty rogue of a lawyer; 16th c. on").
swear(386, "bilge-rat", person, 2, yes, "sailors' insult, 19th c.").
swear(387, "whelp", person, 2, yes, "16th c. on").
swear(388, "worm", person, 2, yes, "16th c. on").
swear(389, "wretch", person, 2, yes, "16th c. on").
swear(390, "brute", person, 2, yes, "17th c. on").
swear(391, "beast", person, 2, yes, "16th c. on").
swear(392, "hog", person, 2, yes, "16th c. on").
swear(393, "cumberworld", person, 2, yes, "a useless person; Gower (c. 1390): older than the rest").
swear(394, "cur", person, 3, yes, "16th c. on").
swear(395, "viper", person, 3, yes, "16th c. on").
swear(396, "toad", person, 3, yes, "16th c. on").
swear(397, "snake in the grass", person, 3, yes, "after Virgil; English 1690s on").
swear(398, "slubberdegullion", person, 3, yes, "a dirty nasty fellow: Grose, Dict. of the Vulgar Tongue 1811 (checked) (SLUBBER DE GULLION); Butler, Hudibras (1663)").
swear(399, "dunghill", person, 3, yes, "a base coward; 17th-18th c. cockpit word").
swear(400, "swine", person, 3, yes, "16th c. on").
swear(401, "carrion", person, 3, yes, "Shakespeare; 17th c.").
swear(402, "plague-sore", person, 3, yes, "Shakespeare, King Lear (1606)").
swear(403, "old", person_adj, 0, yes, "'you old rogue'; 18th-19th c.").
swear(404, "young", person_adj, 0, yes, "'you young scamp'; 18th-19th c.").
swear(405, "sly", person_adj, 0, yes, "'you sly dog'; 18th c.").
swear(406, "saucy", person_adj, 0, yes, "impudent; 16th c. on").
swear(407, "artful", person_adj, 0, yes, "Dickens, Oliver Twist (1838)").
swear(408, "rare", person_adj, 0, yes, "'a rare rogue'; 17th-18th c.").
swear(409, "precious", person_adj, 0, yes, "ironic; 19th c.").
swear(410, "merry", person_adj, 0, yes, "16th c. on").
swear(411, "cheeky", person_adj, 0, yes, "1850s").
swear(412, "great", person_adj, 1, yes, "'you great lummox'; 18th-19th c.").
swear(413, "silly", person_adj, 1, yes, "16th c. on").
swear(414, "idle", person_adj, 1, yes, "16th c. on").
swear(415, "lumbering", person_adj, 1, yes, "17th c. on").
swear(416, "lubberly", person_adj, 1, yes, "16th c. on").
swear(417, "gawky", person_adj, 1, yes, "1720s").
swear(418, "addle-pated", person_adj, 1, yes, "17th c.").
swear(419, "muddle-headed", person_adj, 1, yes, "1750s").
swear(420, "hare-brained", person_adj, 1, yes, "16th c. on").
swear(421, "cork-brained", person_adj, 1, yes, "17th c.").
swear(422, "feather-headed", person_adj, 1, yes, "17th c.").
swear(423, "pudding-headed", person_adj, 1, yes, "1720s").
swear(424, "thick-skulled", person_adj, 1, yes, "1680s").
swear(425, "beef-witted", person_adj, 1, yes, "Shakespeare, Troilus and Cressida (1602)").
swear(426, "bird-witted", person_adj, 1, yes, "Bacon (1600s)").
swear(427, "shallow-pated", person_adj, 1, yes, "17th c.").
swear(428, "half-baked", person_adj, 1, yes, "1620s").
swear(429, "prating", person_adj, 1, yes, "16th-17th c.").
swear(430, "pragmatical", person_adj, 1, yes, "officious; 17th c.").
swear(431, "impudent", person_adj, 1, yes, "16th c. on").
swear(432, "pert", person_adj, 1, yes, "17th c. on").
swear(433, "mealy-mouthed", person_adj, 1, yes, "1570s on").
swear(434, "meddling", person_adj, 1, yes, "16th c. on").
swear(435, "scurvy", person_adj, 2, yes, "Shakespeare; 17th-18th c.").
swear(436, "mangy", person_adj, 2, yes, "16th c. on").
swear(437, "rascally", person_adj, 2, yes, "16th c. on").
swear(438, "knavish", person_adj, 2, yes, "16th c. on").
swear(439, "base", person_adj, 2, yes, "16th c. on").
swear(440, "sneaking", person_adj, 2, yes, "17th c. on").
swear(441, "snivelling", person_adj, 2, yes, "1640s").
swear(442, "lousy", person_adj, 2, yes, "14th c. on").
swear(443, "plaguy", person_adj, 2, yes, "16th-19th c.").
swear(444, "pestilent", person_adj, 2, yes, "16th c. on").
swear(445, "villainous", person_adj, 2, yes, "16th c. on").
swear(446, "lily-livered", person_adj, 2, yes, "Shakespeare, Macbeth (1606)").
swear(447, "milk-livered", person_adj, 2, yes, "Shakespeare, King Lear (1606)").
swear(448, "white-livered", person_adj, 2, yes, "16th c. on").
swear(449, "chicken-hearted", person_adj, 2, yes, "1680s").
swear(450, "whey-faced", person_adj, 2, yes, "Shakespeare, Macbeth (1606)").
swear(451, "two-faced", person_adj, 2, yes, "1610s").
swear(452, "insolent", person_adj, 2, yes, "16th c. on").
swear(453, "arrant", person_adj, 2, yes, "'an arrant knave'; 16th c. on").
swear(454, "toad-spotted", person_adj, 2, yes, "Shakespeare, King Lear (1606)").
swear(455, "rump-fed", person_adj, 2, yes, "Shakespeare, Macbeth (1606)").
swear(456, "beslubbering", person_adj, 3, yes, "after Shakespeare's 'beslubber', 1 Henry IV (1597)").
swear(457, "poxy", person_adj, 3, yes, "19th c.").
swear(458, "pestilential", person_adj, 3, yes, "17th c. on").
swear(459, "damnable", person_adj, 3, yes, "16th c. on").
swear(460, "black-hearted", person_adj, 3, yes, "17th c. on").
swear(461, "hell-born", person_adj, 3, yes, "Shakespeare, 1590s").
swear(462, "thrice-damned", person_adj, 3, yes, "17th c. on").
swear(463, "verminous", person_adj, 3, yes, "17th c. on").
swear(464, "loathsome", person_adj, 3, yes, "16th c. on").
swear(465, "abominable", person_adj, 3, yes, "16th c. on").
swear(466, "blessed", thing, 0, no, "ironic; 19th c.").
swear(467, "dratted", thing, 0, no, "1840s").
swear(468, "pesky", thing, 0, no, "1770s, American").
swear(469, "dashed", thing, 0, no, "minced 'damned'; 1880s").
swear(470, "darned", thing, 0, no, "1780s, American").
swear(471, "blamed", thing, 0, no, "1830s, American").
swear(472, "consarned", thing, 0, no, "1830s, American").
swear(473, "tarnal", thing, 0, no, "'eternal'; 1790s, American").
swear(474, "doggone", thing, 0, no, "1850s, American").
swear(475, "confounded", thing, 1, no, "18th c.").
swear(476, "blasted", thing, 1, no, "1750s").
swear(477, "deuced", thing, 1, no, "1780s").
swear(478, "danged", thing, 1, no, "19th c., American").
swear(479, "cussed", thing, 1, no, "1840s, American").
swear(480, "plaguy", thing, 1, no, "16th-19th c.").
swear(481, "beastly", thing, 1, no, "17th c. on").
swear(482, "mouldy", thing, 1, no, "Shakespeare, 2 Henry IV").
swear(483, "wretched", thing, 1, no, "16th c. on").
swear(484, "infernal", thing, 2, no, "1760s").
swear(485, "cursed", thing, 2, no, "17th c. on").
swear(486, "accursed", thing, 2, no, "16th c. on").
swear(487, "damned", thing, 2, no, "18th c.").
swear(488, "bloody", thing, 2, no, "intensifier from the 1670s; taboo in the 19th c.").
swear(489, "devilish", thing, 2, no, "1610s on").
swear(490, "hellish", thing, 2, no, "16th c. on").
swear(491, "pestilent", thing, 2, no, "16th c. on").
swear(492, "scurvy", thing, 2, no, "Shakespeare; 17th-18th c.").
swear(493, "God-forsaken", thing, 2, no, "1850s").
swear(494, "abominable", thing, 2, no, "16th c. on").
swear(495, "poxy", thing, 3, no, "19th c.").
swear(496, "pox-ridden", thing, 3, no, "17th-18th c.").
swear(497, "thrice-cursed", thing, 3, no, "17th c. on").
swear(498, "thrice-damned", thing, 3, no, "17th c. on").

% ---------------------------------------------------------------- authentic, and never said: they aim at a group
% (a nationality, a religion, a disability, the body, women, sexuality, country people, birth, the poor)
% or are obscene in their old sense. Kept here with the reason, so no one adds them back unknowing.
swear(499, "or I'm a Dutchman", oath, 1, no, "19th c.").
swear(500, "bog-trotter", person, 2, yes, "Grose (1785)").
swear(501, "welsher", person, 2, yes, "1850s").
swear(502, "Turk", person, 2, yes, "17th c.").
swear(503, "heathen", person, 2, yes, "17th c. on").
swear(504, "papist", person, 2, yes, "17th c. on").
swear(505, "infidel", person, 2, yes, "16th c. on").
swear(506, "Judas", person, 2, yes, "16th c. on").
swear(507, "bedlamite", person, 2, yes, "17th-18th c.").
swear(508, "lunatic", person, 2, yes, "16th c. on").
swear(509, "idiot", person, 1, yes, "16th c. on").
swear(510, "half-wit", person, 1, yes, "1750s").
swear(511, "gundiguts", person, 2, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked)").
swear(512, "hussy", person, 2, yes, "17th c. on").
swear(513, "trollop", person, 2, yes, "17th c. on").
swear(514, "baggage", person, 2, yes, "17th-18th c.").
swear(515, "slattern", person, 2, yes, "17th c. on").
swear(516, "harridan", person, 2, yes, "1700s").
swear(517, "fribble", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked): 'an effeminate fop'").
swear(518, "molly", person, 2, yes, "Grose (1785)").
swear(519, "bumpkin", person, 1, yes, "16th c. on").
swear(520, "clodhopper", person, 1, yes, "1690s").
swear(521, "chaw-bacon", person, 1, yes, "1810s").
swear(522, "joskin", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked): a countryman").
swear(523, "hick", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked): a countryman").
swear(524, "whoreson", person, 3, yes, "Shakespeare").
swear(525, "bastard", person, 3, yes, "16th c. on").
swear(526, "misbegotten", person_adj, 3, yes, "Shakespeare").
swear(527, "base-born", person_adj, 3, yes, "16th c. on").
swear(528, "beggarly", person_adj, 2, yes, "16th c. on").
swear(529, "mongrel", person, 3, yes, "16th c. on").
swear(530, "niggard", person, 2, yes, "14th c. on").
swear(531, "lobcock", person, 2, yes, "Grose (1785)").
swear(532, "muff", person, 1, yes, "Grose, Dict. of the Vulgar Tongue 1811 (checked)").
% swear_excluded(Id, Why).
swear_excluded(499, "aims at a nationality").
swear_excluded(500, "aims at the Irish").
swear_excluded(501, "from a nationality's name").
swear_excluded(502, "aims at a nationality and a religion").
swear_excluded(503, "religion as a group").
swear_excluded(504, "religion as a group").
swear_excluded(505, "religion as a group").
swear_excluded(506, "carries an old slur on Jews").
swear_excluded(507, "mocks the mentally ill").
swear_excluded(508, "mocks the mentally ill").
swear_excluded(509, "once a clinical term for a disability").
swear_excluded(510, "mocks a disability").
swear_excluded(511, "mocks a body (fat)").
swear_excluded(512, "aimed at women").
swear_excluded(513, "aimed at women").
swear_excluded(514, "aimed at women").
swear_excluded(515, "aimed at women").
swear_excluded(516, "aimed at women").
swear_excluded(517, "aims at men by their manner (sexuality)").
swear_excluded(518, "a slur on gay men").
swear_excluded(519, "aims at country people").
swear_excluded(520, "aims at ploughmen").
swear_excluded(521, "aims at country people").
swear_excluded(522, "aims at country people").
swear_excluded(523, "aims at country people").
swear_excluded(524, "an insult through the mother").
swear_excluded(525, "aims at birth").
swear_excluded(526, "aims at birth").
swear_excluded(527, "aims at birth and class").
swear_excluded(528, "aims at the poor").
swear_excluded(529, "racial overtones").
swear_excluded(530, "sounds like a slur today").
swear_excluded(531, "obscene in Grose's first sense").
swear_excluded(532, "obscene in Grose's sense").
