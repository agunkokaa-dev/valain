# Do Claude's ideas beat chance? (P7.12)

Status: **finished on 2026-12-28. Claude's ideas did not beat chance: the answer is "not reached", and the loop stops for good (§2).** §1 was written and committed on 2026-12-28, before the first backtest of ideas 4 to 30 and of any random text, and corrected after a review on the same day, also before any of them. Still on that day, and still before any of them, it was extended from 30 to 90 random texts (D-040). §1 hasn't changed since the first run. The verdict rule ([verdict-rule.md](verdict-rule.md)) doesn't change with this check.

**Question.** Do ideas that Claude thought up earn money after real costs more often than rules that were drawn at random?

**Why.** If they don't, a loop in which Claude drafts ideas only uses up tries, and it stops for good (D-039, answer 5). If they do, that is no proof: see "What it can't tell".

## 1. Design

### What is compared

**30 ideas by Claude against 90 random texts, one backtest each.** All 120 have the same coins, days and money:

| Setting | Value |
|---|---|
| Snapshot | `e54bb92606af25c02d7115c5172adf8719054db153a54f94b01b2fb70ae51f06` |
| Coins | BTCUSDT, SOLUSDT, SXPUSDT |
| Days | 2021-01-01 to 2023-12-31, practice days only |
| Money | 1,000 USDT per trade, wallet 10,000 USDT, at most 3 open trades |
| Tunable values | Their default. The random texts have none |

- Ideas 1 to 3 are those of round 1. Their first backtest counts (jobs 1 to 3), and they don't run again.
- Ideas 4 to 30 were written down before any of them ran. Their texts are in `reports/rounds/`, which stays on the human's PC. The hashes below fix them.
- **What was known when this was written:** the results of ideas 1 to 3, and the practice verdict on idea 1. Two of the three count as "earned" by the measure below, 1 and 3. Ideas 4 to 30, this design and its extension came after that. So Claude begins with 2 of 3, which makes a false "reached" likelier: between 4% and 8% if 20% to 50% of the random texts earn, 11% if only 10% do, and still more below that, instead of 3%. To show whether that decided, §2 will also say, as two counts, how ideas 4 to 30 did against the 81 random texts with the same frames (4 to 30, 34 to 60 and 64 to 90). That second comparison decides nothing.

### How a random text is drawn

Program: `tests/fixtures/random_rules.py`. Seed: `valain P7.12`, then the number of the text and of the attempt. It wrote [random_rules.txt](../../tests/fixtures/random_rules.txt), and the same seed always gives the same 90 texts. Texts 1 to 30 are those of the first design, letter for letter. No real data was read for it.

**The frame is Claude's, the conditions are chance.** Random text number i takes from Claude's idea number i: long, short or both, how many conditions there are to enter and to exit, the stop, and the longest time a trade is held. All use 1h candles. So a difference can't come from the sides that are allowed, the stop or the longest time. After 30 the frames begin anew: texts 31 and 61 take that of idea 1 again, so three random texts share each frame. How many trades are long still depends on the conditions. A program worked the 30 frames out from the texts whose hashes are below, and they are equal to those in `FRAMES`. No idea uses `take_profit` or `leverage`.

The conditions are drawn from twelve kinds, each at most once per text. The first one always says which way:

| Says which way | Says only when |
|---|---|
| Price above or below its average | Volume above or below its average |
| Quick average above or below the slow one | Wilder or quieter than usual |
| New high or low of the last hours | Only some hours of the day |
| Higher or lower than some hours ago | Only weekdays, or only weekends |
| Far from its average | |
| RSI high or low | |
| Large candle up or down | |
| Funding rate high or low | |

- Which way is drawn too, with the same chance: "buy after a rise" is as likely as "buy after a fall". The short side is the mirror image of the long side.
- The numbers in a condition come from short lists of usual values, such as 12, 24, 48, 72, 120, 168 or 240 hours.
- **How often it trades** belongs to the frame as well. Each text is tried on one year of a made-up coin that has no pattern to earn from. One that opens less than half or more than twice as many trades there as the idea whose frame it has, or fewer than 5, is drawn again. So is one that enters by the same conditions as an earlier one. In that year the 90 random texts open 45 trades in the middle and 2,043 for every 30 of them, those of Claude 41 and 1,814.
- **Texts 1 to 30 were drawn three times, always before any of them ran.** The first draft didn't look at how often they trade: it was 2.5 times as often as Claude's, so the costs would have decided, in Claude's favour. The second had a made-up funding rate that changed at random every 8 hours. Two of its texts would hardly ever have traded on real coins, again in Claude's favour. Now the rate follows Binance's formula and lasts for days. Texts 31 to 90 were drawn once, with this last version.

### The runs

1. Ideas 4 to 30, in the order of the table below. Then the random texts 1 to 90. That is 117 tries (Rule I1).
2. Before each start `compile_strategy` has to give the hash of the tables below.
3. Each text runs once. What a run without a result means:

| What happened | Then |
|---|---|
| The bias gates block the text | Didn't earn. It isn't started again |
| It has 10 trades or fewer, too few for the gates | Didn't earn: it can't have 30. It isn't started again |
| Valain can't price a trade because of a hole in the data ("no trading in the 24 hours", "hours without a mark price") | Didn't earn: it would come back every time. It isn't started again |
| The message begins with "Freqtrade failed" or "Docker isn't running" | Docker, power and memory are checked first, and the same text is started **once** more when they are fine. If it fails like this again: didn't earn |
| Three runs in a row failed like in the row above | That is the PC and not the texts. All stops until it is repaired. Then these texts begin anew, also one that was already counted |
| The human stopped it, the PC went off, a limit refused it, or any other error | No result. All stops, and the same text runs again once the reason is gone |

4. All 117 are run, also if the answer is clear earlier. Nothing is counted up before that, and no text, seed or measure changes after the first run.
5. If Valain's own code has to be repaired in between, and the repair could change a result that is there already, old and new results are never mixed. Then the human decides whether all texts run again with the new code.

### The measure

A text **earned** if its backtest shows, in the row "After real costs", a result above 0 and in the same row **30 trades or more**. The numbers are those that `get_result` shows: 0.00 isn't above 0. Nothing else counts: not how much, no warning, and not whether holding the coins was better.

Claude's ideas beat chance if so many of the 30 earned:

| Random ones that earned, of 90 | Claude needs, of 30 |
|---|---|
| 0 to 1 | 3 |
| 2 | 4 |
| 3 to 4 | 5 |
| 5 to 6 | 6 |
| 7 to 8 | 7 |
| 9 to 10 | 8 |
| 11 to 12 | 9 |
| 13 to 15 | 10 |
| 16 to 17 | 11 |
| 18 to 19 | 12 |
| 20 to 22 | 13 |
| 23 to 25 | 14 |
| 26 to 27 | 15 |
| 28 to 30 | 16 |
| 31 to 33 | 17 |
| 34 to 36 | 18 |
| 37 to 39 | 19 |
| 40 to 42 | 20 |
| 43 to 45 | 21 |
| 46 to 48 | 22 |
| 49 to 52 | 23 |
| 53 to 55 | 24 |
| 56 to 58 | 25 |
| 59 to 62 | 26 |
| 63 to 66 | 27 |
| 67 to 70 | 28 |
| 71 to 74 | 29 |
| 75 to 80 | 30 |

If 81 or more random texts earn, Claude can't reach it any more. The table is Fisher's exact test, one-sided, at 5%, for 30 against 90: `python tests/fixtures/random_rules.py table`.

- **Not reached:** the loop stops for good. The app, the records and the human's own ideas stay.
- **Reached:** the loop may go on with P10.17.

### What it can't tell

- **It is no proof of skill.** Claude was trained on texts about 2021 to 2023 and may know what worked then. So this check can stop the loop, and never confirm it.
- **Unless Claude's advantage is large, it most likely says "not reached".** The plan gave an example in which 10% of the random ideas earn. The review found that this is far too low, and we measured it: on 40 made-up worlds where nothing can be earned but by luck, **29.6 of the 90 random texts earned** on average, about a third, between 17 and 45. With so few trades of 1,000 USDT, luck is larger than the costs. At 30 lucky ones Claude needs 16 of 30. This is how often a real advantage is noticed:

| Random ones that earn, in truth | Claude 40% | 50% | 60% | 70% | 80% | 90% |
|---|---|---|---|---|---|---|
| 10% | 94% | 99% | 100% | 100% | 100% | 100% |
| 20% | 60% | 89% | 99% | 100% | 100% | 100% |
| 30% | 20% | 54% | 86% | 98% | 100% | 100% |
| 33% (a third) | 12% | 40% | 76% | 96% | 100% | 100% |
| 40% | 3% | 19% | 53% | 86% | 99% | 100% |
| 50% | 0% | 3% | 18% | 53% | 88% | 100% |

- **"Not reached" doesn't mean that Claude is no better than chance.** It means that 30 ideas couldn't show it. The loop stops then all the same, because that is what was decided.
- In the same worlds 9.6 of Claude's texts earned on average, and the check gave a false "reached" in none of the 40. So the frames are about equally lucky. The worlds are a guess at real ones: 3 coins that move together, 3 years, 0.11% costs per trade, stops that fill a little late, funding payments left out. `python tests/fixtures/random_rules.py luck` repeats it for the random texts.
- **The 5% is a rough guide.** All 120 trade the same coins on the same days, so they rise and fall together. And three random texts share each frame, so 90 of them tell a little less than 90 separate ones would. The table above is a rough guide for the same reason: in the made-up worlds the number of lucky ones differs more from world to world (by 7.5) than it would among separate texts (by 4.5).
- **Chance here means these twelve kinds of conditions.** Claude wrote the program that draws them, and it knew the first three results.
- **How often the random texts really trade isn't known.** The made-up funding rate is a guess, and texts 5, 9 and 74 depend on it most: with a stronger link to the price they could stay below 30 trades. Text 44, without funding, is close to 30 too. Some of Claude's ideas are as rare.
- It says nothing about whether Claude learns from round to round, because all ideas were written at once.

### The 120 texts

| No. | Idea by Claude | Its hash | Hash of the random text |
|---|---|---|---|
| 1 | slow_breakout | `9e124173ec7734aa3dba62462ae2dbf0bb443d3f0d4fe3b13c3a759a918577d9` | `a7499be05f0b2e9a252e0a3966d78b7931e9c3f4394df7d2b07f76e415610b0d` |
| 2 | crowded_side | `f452fd770dde44a7655989bf74791cf466d3919a996f103e9fa894a346d0b61a` | `68f4b10dccb8f2db02c12766057d9b290fbfb8e1060b7292ea5c2575f0b3beaa` |
| 3 | forced_selling | `91627b4582d6e8b9a07ffb2f59f45e467341318ae88b0667d1a8b4d5bbcaaf0c` | `a2377a6aee9ff63ca2c9e0c60b00949fd1cf721ca339967efa4ed20fc5a22f74` |
| 4 | calm_before_move | `fa9a28db3ec8365678477e3078e4a994018eff43b65db2402237869d645840eb` | `2742e7bc7dbea2d240042dcfc312edbbae4675f558fb2c3183c2fcefee305df1` |
| 5 | dip_in_trend | `fda79c38830349acbd2bc6475e9bbbaccf487f36103ac678afd1b2d398e01d10` | `1435cce064dc77232d83fd1ab56af42b3165323a9f3d548765ba03f620bb0b5f` |
| 6 | weekend_back | `c6328e050cf084b6caa5dbbf47c1dda9b6f1c9f6a707c9386847e283a8528cc0` | `87335bc5dfaad52290563e9f3316df19724f94b4811a2bee34e68381f829ecc0` |
| 7 | paid_to_wait | `82d953692d9894f851bc5cdb2a81f0ec8b1ea77940f476d4d860cee8ab50db22` | `49d17e708232bec56be3468acefcb0513b87d24e7ca45474f4c23fa7cfd19e3f` |
| 8 | failed_breakout | `3c7568e6b106156bb10263abc6744063d4e18e23d84d187279eccbc8ad05d114` | `644bc2337d15fc8cbe5811ec426af1881233cfeed6d13d3835eda9beb90eac1f` |
| 9 | loud_candle | `dd649f2b3b59aae587b7c76b0e34f9e5798fe05ee13430239cd509bd9feaab1d` | `7be500e425a2f2cba89c037d33459dddfd421d357fe116d88dd0dac4ea178aa3` |
| 10 | tired_rise | `9e2559d0cd35dc973cb50e6b81fe2c6e8b567c070ee6c553032091c7285bd5e3` | `c95fc9a5b57c2b04b5cb65ad15e2249786425cfccea69d8df851b2234f469810` |
| 11 | half_day_follow | `fd68b69b2ab0088f238ac95f744d75f9d451fc64ebbb533f313dfb449e130012` | `bc7b3423319113239a28ee48a0d244e6039163a5047fe992204edd7a85499cf3` |
| 12 | flat_range | `f7cd6490a9b70d6e4056660d4846839615b47a08c201db63a2cbe6021431e178` | `32910a33f05074f338fb6e34657466ad6e8b63674abcb0b7b538163e51d5b527` |
| 13 | smooth_path | `12940252018d31eb429e57c6d751bd34020f895d5d679f8a0fa8406a21644900` | `0707b577965c7effe905241647bbec538e1619c0f38544dfd157218140805853` |
| 14 | after_the_storm | `f9d3e1faaba62a4a8dcd83c505ebecf94e84f7c5503e47bdbaf9b567e172bd83` | `941130a615c444dd3e735e8d217e69132c1ed33e9adf31bb0c4bffb2b9c894db` |
| 15 | morning_return | `50e6a1ffe31c9573d2f0cd6c54e847f12078352c77959f00f517101101bf20b4` | `ac538c8c992f8180ea40ba61e46c5d203261f3faea8db36efdc667c6a5610c12` |
| 16 | funding_flip | `16bb4d9f06da457eaf7f9975d778ce020bab59e3eddaea03e47ac27c80bceeb1` | `5de6011fbd61d1b56770b65b0042013044833182785c6c9a07218aaa1537deae` |
| 17 | sold_bounces | `54b1a7e2dfb79f06b9ed6e9b0ef998d3a8b8ed5d081850c1fb375cff69e95bf8` | `59c458b6b5460433c3d6afbf1ad44e9db8c315cb2a10ca9f9f6b306a3ccbb373` |
| 18 | after_payment | `f0f3167d1956bf7babc0b6dae008b1385d12bb81aedc1af1cac288bcb9c5fbd2` | `b5094bc6b90c5a716801914047297a97963ea6f1a88f0d8b9f5845f8e0fa5677` |
| 19 | long_wick | `9b53c9623e04164957ce5ce1df2c6ded337940c2c6ea5fd08087001c9d0f2205` | `4b4c006fbc212cfd966c84630dc85c7eeecef6d9145ea7daef8ca25b16799813` |
| 20 | weaker_lows | `2e98e7643f72e4457ed42733f4a3ce9a93bf7fbee10e21d0d66d2fa677d184d2` | `b0470f57c267a118fa019624691a96ef545b9ec3e69529d92701ffd26faf809b` |
| 21 | week_start | `4c2d8a94384d4b9d04a78180c6299f089313f4dff5b598c36e7e9b550df35123` | `e8900936202962be19adfa5d0af67d9d440ad9f902b3f2c9512bbaa924c6f77d` |
| 22 | profit_takers | `25f96df2c41504ea2354fe6b59fb6cf93f714f9387d23f781ad2bfbae9dea217` | `4361f9c715b2b7568f3bcd354d09b5ff3cbf9c03bfefd3ea8a4612965857f448` |
| 23 | no_sellers_left | `80e9426913d25c36e18695e97f493196eb7c1677930ddd7031419b8f5e8a3b08` | `c1007cf3b2a63cd0c11ca392005398b799911eb6d3b66a7321963f1fa6160929` |
| 24 | impatient_hour | `7e30a55acceafcb14fffbe18f70c78efbd84427af4866f015a101ac6fea6f3b3` | `8198325d46e28581432c51923a66f02da689c067807b80adc8e06d1cfbb92d06` |
| 25 | averages_cross | `ae863488e8913f1c588fda4ff86ca11a98ef5384e5aa53ad3c60083ce245fda3` | `c6b707dacf835e0c48fd42106c64e23b911b43986c9032dd77cb99f1bc9a23c6` |
| 26 | rising_floor | `ef1c21572a34b180c245f222f672e048c5a4103ef119aa4f02cb95a1d3045645` | `5c81a3db2c635b756591de6df4e483a07b050709bbd5d59327b2006727884cdd` |
| 27 | friday_exit | `b56b6ba13fbd6fb37b0f53d29931db4f6fab3560ddae05afce3ed5b7bf1a8c06` | `8b18fd14186f5933520d9583e2ee045e7da62a9f6ad023d7229b78a8ee2c2633` |
| 28 | unloved_rise | `23737dd6e96496da82d1ef2534e24266232aee3b4c0c79c1ae8827a3bfba36ca` | `1b53f6bbb53f273f037696c0c5435b7a8b14a67f71b602da0f0549c9cc6f047c` |
| 29 | old_ceiling | `8bd834b774d21b91f15e84b8106d38cc0eb913fe7d88147d66efb8ccf98c1711` | `50a8ae01e0555bf635bd83428c5ef7860839b876dbf2a542203eb8a061facb04` |
| 30 | strong_finish | `9e6e535f2a80103adfea23e08fd08e57d51c00d0e718df4ff35b798c68a22669` | `78afa3bd2bf5e0fc754fdde7a784632d068e2bf68e9f3209c8140b62b9bec37e` |

The random texts that D-040 added. The frame is the number of Claude's idea from which it comes:

| No. | Frame | Hash of the random text |
|---|---|---|
| 31 | 1 | `d928347ccd7902a26f1d8684df38a4e718f0295e9f31ee570bf9a185e1949604` |
| 32 | 2 | `452018d8b4f1e9dd05126366dda4e56532ad784fbba28b1452efde37919aa7bc` |
| 33 | 3 | `73df61523c7f462e3d5dfa26c2a16f6ddb272459bbf12169e4e915dd1dba434a` |
| 34 | 4 | `4948f1ee74d474cf2ef542cc93b4501019daf92f5c452179a53451038125b8f3` |
| 35 | 5 | `3db9320e5edf6180df5187c0b01e5e4aa101f4f9c6d993d9f40ccdacdc37d281` |
| 36 | 6 | `d8d1df6652d104dc76662a3fc5577931c15850df153cf42a497a7c47f921cc49` |
| 37 | 7 | `80f714f1f2a8fbe91dea625ae7f93af7075fff0ae3959e7f1bf6a763813dc9f5` |
| 38 | 8 | `fc05a5d023cad05a6b24f956ba649e2bba43869201f0246096f3a2354ee518b3` |
| 39 | 9 | `8d4447396605a641807fc4735e91707de64eefe56bd07cc94b4d00f4820d39ad` |
| 40 | 10 | `74ae7096c4a96476269427627d3e9f159a8af27219dc1ce2cf4b0025c422e435` |
| 41 | 11 | `ac14c001ec0aa7bc99c9085abbda61005041b27748286174a1e7fe6f1ee91adf` |
| 42 | 12 | `e730859e67d443547fcfc767370babb7bf41467e6c14bfbc04bb9e7996cfcd71` |
| 43 | 13 | `c43c9cfdc321336c29ebd48e3e49dfbdc6e305fa994dd722993e829e2cb4da74` |
| 44 | 14 | `b4ec7c58bc8579655cb369883dc9470d7af7f957c0265422c42048c79ea5601d` |
| 45 | 15 | `113ebfbe668f3c7ead5edbed4e4c7189bc781668cd3363ed1785c74ce861bcc7` |
| 46 | 16 | `b9e4a53dbc1bd0617157ed7dc3e19363eb9e0279c828f1ea28709be4aea8d104` |
| 47 | 17 | `6db7f465e0f34fa43f8d5f7d144aa86f9356ae85e20898b3b7fd1a46129f8bb8` |
| 48 | 18 | `6926268d3e321036d2b89174353a10c05b30e22d85284720b4e88f19d56714e3` |
| 49 | 19 | `1abec4aef74489b090368d339edcd24fdec1f9636059c54c948f165c872704d4` |
| 50 | 20 | `f97ee431836e8793d9ee55f2ea6f3335188bfd646f6ad4aaae329c13b1334011` |
| 51 | 21 | `9d08fb7b215c03db1b712fa46ef47a45a7ca62caf7be9bfd63c00ec9fab32237` |
| 52 | 22 | `9154f0bb201ee6c354b4880ab791ab51e916acb5cb84b6eb09f8f41d1be20de4` |
| 53 | 23 | `a5037683898c1d9be67b7b7806ed998f60391b1c3c312f893d82db2913adc3d2` |
| 54 | 24 | `2876af68d6d7be0659a70b60c8fc021a85dd14ef3e0fde8783a05216d6e7054f` |
| 55 | 25 | `c5240386bafa0795dbcb5abd7e6981bb860b39f956b0402e9bb92961fa8edf93` |
| 56 | 26 | `7bb8e4ba827e7045140e924edffa62125cc2222b789547fb7c85f837cc6d39d0` |
| 57 | 27 | `40e1ee262c645aa6850297919f0db759976dbed96ec717513c83d51c4939c818` |
| 58 | 28 | `ad09bf707278c5b188598f51988b2c43eaa9fbfb5b7d1a51b74b9caa496aea28` |
| 59 | 29 | `d91317f2440d51f2480f1c76a9f7e72ff92c19a6c0075270dbc592eb5eed408a` |
| 60 | 30 | `a200055e03928828c689a5046ec8b5b215f65aa4baae69e71acb1e2162349a45` |
| 61 | 1 | `4880bcd988c67aad84dddd55477786d178409fbab01e427766353f011d0cb9d3` |
| 62 | 2 | `6c1908f6ffdd125cdfc41ac2ec7c9d05980b48d69c7c38a6c6704943f0940587` |
| 63 | 3 | `207eed9c300d2d4f1bca8059975cf3f9c02e1f36f2fa2470fb8c52a02788d39d` |
| 64 | 4 | `a1e83019084ad831e60fbdea317c7da9ebf78568358019b41cc180bda4e88aae` |
| 65 | 5 | `ddd1dfbc6d34d3969e472d3d28d171cb46292a4fa8668f1d3332d7916295876b` |
| 66 | 6 | `292d2b792b70cbe351a6bc0e9431717d60f548286d94d2933ea7b6bbe0a4be9e` |
| 67 | 7 | `9ba77af20e608be8c2895539ee8b2a64321e14e7ba7bd32a642f9639c8083df1` |
| 68 | 8 | `a7fbd2c7ff22b01c00c3968b17f9d17d3a2d44042e78ecfdf0ec9a0710558c83` |
| 69 | 9 | `d6df0b042139ce54fce26b7f3c136a9d5efd9ce86eaa5cf2d5c02b4bb68297a4` |
| 70 | 10 | `958095106d1c4e44e1e7d2c51b1c9adea57119ccf18ebd5c1acf1a5b949ae8bf` |
| 71 | 11 | `5ba1a458cce3706b91c64ae457a32b35d6bd2ecbbd22e829e3ef49c16b2fc682` |
| 72 | 12 | `6db1132c67f70667b1fa5b8ead1b66022114f09fb928a4dbf8e9c4e5ea42f859` |
| 73 | 13 | `dd473096e35beea95081ac309a33c784e6984d513c7a80103cf8150934912235` |
| 74 | 14 | `ad38bbec46a4d04bfe9761449bd7216664fc81aa9811ae5339787fc1373e4248` |
| 75 | 15 | `d0ee57ea1ae1b73556af5755fc1ddfc1a450da0aa94c3b931a1c432b5618b0f6` |
| 76 | 16 | `1e8644f5734a9b0ed95efad41de99a8a1c235b32649f665cff3f048cbade4c11` |
| 77 | 17 | `629c5964edd416fd331d27918b6216ba3ac487b729f5efae7724ab9633cbc520` |
| 78 | 18 | `475f0cd88cf95fdb64876f744d7730b0377ccfa789e7dd0049ea63c2b57ef83a` |
| 79 | 19 | `d0af09f3e2be5b9d288c0cbebeb68f66588b7232f2b68fd2af007cd8ca3034f4` |
| 80 | 20 | `1f2ea78f1795d54d19dda5b872994e5a14257f3c37a64ec0cc766256b5314706` |
| 81 | 21 | `bde77160a25c2bf824883e244200d23668a3b517eb60062171bf08b624298a4c` |
| 82 | 22 | `b393b014354be3cc106f0e6c405e1a5a84d6af9c9533b31414efc6ee3a7399fe` |
| 83 | 23 | `6ec59dd5bc67669037f5669702ccbc49093526b6539d6ce6bd82bbfca369f4ff` |
| 84 | 24 | `b59351bd74e4dc7bebfc2837e76ec81dc51ff5ac2567fff311252af47e5cb07b` |
| 85 | 25 | `cdc422de57cb5f92c06fedcda0378dacb18cb0bad7c3bd4c3246997e5e97cfc9` |
| 86 | 26 | `62868eb62e9602379928dc70221d8897d5c223f3798e6da680426fb893550630` |
| 87 | 27 | `f0ce03237b368445d1d099d141ccc3c15ce77a912056f20bd3227f4d7dc8a298` |
| 88 | 28 | `e1745b8f11e61b0636bf7cabc15d967a3121e6f87267238741629b4963b5d232` |
| 89 | 29 | `0053ec6bbf2b57c1397c5453fabc75e250b11dd6483986402c00021b94b8e966` |
| 90 | 30 | `59886053493356824d43afa61f2d75ac90acc989d9d460937ca96618f94e52b0` |

## 2. Result

**Not reached. The loop stops for good** (D-039, answer 5).

| | Earned | Of |
|---|---|---|
| Ideas by Claude | **9** | 30 |
| Random texts | **34** | 90 |

The row of the table is "34 to 36": there Claude needs **18**, twice as many as it had. Fisher's test gives 0.84, and it needed 0.05 or less.

- **Without ideas 1 to 3**, whose results were known before: 7 of 27, against 28 of the 81 random texts with the same frames. That comparison decides nothing, and it points the same way.
- **What it means:** 30 ideas couldn't show that Claude's ideas earn more often than random rules. It doesn't show that Claude is worse than chance either. The check wasn't made for that question.
- 34 lucky ones of 90 are about what the made-up worlds gave (29.6 on average, between 17 and 45). So earning money on these days says little about a rule: more than a third of the random ones did.
- **All 118 runs with a result did worse than simply holding the three coins**, which made 53,336.63 USDT.

**The runs.** Jobs 5 to 121 on 2026-12-28, in the order of the design, each text once. All had the same engine, market list and margin table. No run failed because of the PC, and no code changed in between.

- Texts 65 and 88 have 10 trades or fewer, too few for the bias gates. By the rule they didn't earn, and they weren't started again. They never got to their backtest, so they aren't tries: the registry went from 2,840 to 2,955, not to 2,957.
- Texts 44 and 74 were above 0 with 17 and 28 trades. By the rule they didn't earn. With them it would be 36 of 90, which is the same row.

**Every result**, so that anyone can count again: trades · USDT after real costs · earned. The three random texts of a row share the frame of its idea.

| No. | Idea by Claude | Its result | Random text, same number | Number + 30 | Number + 60 |
|---|---|---|---|---|---|
| 1 | slow_breakout | 237 · 6,696.98 · yes | 99 · 6,003.77 · yes | 335 · 3,144.42 · yes | 104 · 5,257.03 · yes |
| 2 | crowded_side | 268 · -1,326.42 · no | 778 · -1,197.93 · no | 210 · 415.28 · yes | 555 · -842.07 · no |
| 3 | forced_selling | 211 · 333.75 · yes | 127 · 388.29 · yes | 272 · -1,323.85 · no | 178 · 3,368.17 · yes |
| 4 | calm_before_move | 544 · 1,534.81 · yes | 614 · 13.54 · yes | 684 · 2,730.57 · yes | 247 · -740.34 · no |
| 5 | dip_in_trend | 48 · -420.12 · no | 121 · 1,032.39 · yes | 80 · 160.95 · yes | 10 or fewer · none · no |
| 6 | weekend_back | 138 · -2,036.19 · no | 522 · 1,575.55 · yes | 393 · -3,949.64 · no | 310 · -3,886.25 · no |
| 7 | paid_to_wait | 213 · 1,780.42 · yes | 387 · -3,636.75 · no | 352 · -1,545.73 · no | 163 · 1,360.44 · yes |
| 8 | failed_breakout | 888 · -4,372.85 · no | 432 · -3,037.77 · no | 928 · -1,160.67 · no | 1,257 · -8,182.17 · no |
| 9 | loud_candle | 702 · -247.18 · no | 131 · -1,039.39 · no | 301 · -1,055.83 · no | 473 · -1,053.80 · no |
| 10 | tired_rise | 189 · -74.72 · no | 333 · -4,441.49 · no | 86 · -586.58 · no | 311 · -5,057.39 · no |
| 11 | half_day_follow | 880 · -4,359.24 · no | 970 · -2,681.36 · no | 1,547 · -8,384.37 · no | 2,756 · -6,290.40 · no |
| 12 | flat_range | 653 · -3,710.54 · no | 437 · -56.50 · no | 392 · 4,333.96 · yes | 1,198 · -150.46 · no |
| 13 | smooth_path | 367 · 3,593.18 · yes | 270 · 5,667.35 · yes | 377 · 13,694.64 · yes | 469 · 3,532.76 · yes |
| 14 | after_the_storm | 83 · -481.84 · no | 84 · 62.60 · yes | 17 · 56.67 · no | 28 · 2,331.64 · no |
| 15 | morning_return | 208 · -383.05 · no | 75 · -412.77 · no | 374 · -1,661.57 · no | 443 · -662.22 · no |
| 16 | funding_flip | 335 · -1,093.40 · no | 475 · 5,825.45 · yes | 443 · -299.22 · no | 645 · -4,878.85 · no |
| 17 | sold_bounces | 477 · -99.73 · no | 265 · 9.76 · yes | 382 · -33.34 · no | 328 · -682.11 · no |
| 18 | after_payment | 778 · -1,190.40 · no | 692 · -2,474.91 · no | 1,328 · -2,594.12 · no | 658 · -3,089.34 · no |
| 19 | long_wick | 448 · -1,283.28 · no | 44 · -336.38 · no | 42 · 466.13 · yes | 61 · 192.36 · yes |
| 20 | weaker_lows | 994 · -3,315.71 · no | 747 · -3,943.38 · no | 779 · -1,027.94 · no | 725 · 2,640.53 · yes |
| 21 | week_start | 251 · 173.19 · yes | 301 · 1,140.21 · yes | 253 · -857.60 · no | 285 · -4,661.67 · no |
| 22 | profit_takers | 187 · -1,445.87 · no | 361 · -1,445.30 · no | 133 · 167.41 · yes | 133 · 2,163.55 · yes |
| 23 | no_sellers_left | 152 · -446.81 · no | 194 · -670.11 · no | 112 · 1,384.21 · yes | 183 · -512.90 · no |
| 24 | impatient_hour | 328 · -799.45 · no | 3,468 · -4,231.01 · no | 2,309 · -4,071.55 · no | 2,578 · -1,973.55 · no |
| 25 | averages_cross | 409 · 9,621.85 · yes | 253 · 9,469.86 · yes | 200 · 2,147.59 · yes | 530 · -1,564.08 · no |
| 26 | rising_floor | 1,398 · -1,125.28 · no | 692 · -697.75 · no | 1,017 · -1,666.17 · no | 1,379 · 6,245.54 · yes |
| 27 | friday_exit | 299 · -2,595.56 · no | 320 · -843.01 · no | 489 · -2,014.96 · no | 359 · -705.34 · no |
| 28 | unloved_rise | 225 · 1,768.90 · yes | 248 · -1,295.17 · no | 361 · 2,286.55 · yes | 10 or fewer · none · no |
| 29 | old_ceiling | 510 · 2,470.61 · yes | 1,190 · 2,121.47 · yes | 1,128 · 1,868.18 · yes | 501 · -4,942.26 · no |
| 30 | strong_finish | 280 · -1,577.03 · no | 337 · 723.76 · yes | 301 · -719.14 · no | 119 · 317.19 · yes |
