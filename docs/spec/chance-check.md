# Do Claude's ideas beat chance? (P7.12)

Status: **design finished, nothing has run yet.** §1 was written and committed on 2026-12-28, before the first backtest of ideas 4 to 30 and of any random text, and corrected after a review on the same day, also before any of them. The result goes into §2, whatever it is. The verdict rule ([verdict-rule.md](verdict-rule.md)) doesn't change with this check.

**Question.** Do ideas that Claude thought up earn money after real costs more often than rules that were drawn at random?

**Why.** If they don't, a loop in which Claude drafts ideas only uses up tries, and it stops for good (D-039, answer 5). If they do, that is no proof: see "What it can't tell".

## 1. Design

### What is compared

**30 ideas by Claude against 30 random texts, one backtest each.** All 60 have the same coins, days and money:

| Setting | Value |
|---|---|
| Snapshot | `e54bb92606af25c02d7115c5172adf8719054db153a54f94b01b2fb70ae51f06` |
| Coins | BTCUSDT, SOLUSDT, SXPUSDT |
| Days | 2021-01-01 to 2023-12-31, practice days only |
| Money | 1,000 USDT per trade, wallet 10,000 USDT, at most 3 open trades |
| Tunable values | Their default. The random texts have none |

- Ideas 1 to 3 are those of round 1. Their first backtest counts (jobs 1 to 3), and they don't run again.
- Ideas 4 to 30 were written down before any of them ran. Their texts are in `reports/rounds/`, which stays on the human's PC. The hashes below fix them.
- **What was known when this was written:** the results of ideas 1 to 3, and the practice verdict on idea 1. Two of the three count as "earned" by the measure below, 1 and 3. Ideas 4 to 30 and this design came after that. So Claude begins with 2 of 3, which makes a false "reached" a little likelier: between 3% and 5%, instead of 1% to 3%. To show whether that decided, §2 will also say how ideas 4 to 30 did against the random texts 4 to 30. That second number decides nothing.

### How a random text is drawn

Program: `tests/fixtures/random_rules.py`. Seed: `valain P7.12`, then the number of the text and of the attempt. It wrote [random_rules.txt](../../tests/fixtures/random_rules.txt), and the same seed always gives the same 30 texts. No real data was read for it.

**The frame is Claude's, the conditions are chance.** Random text number i takes from Claude's idea number i: long, short or both, how many conditions there are to enter and to exit, the stop, and the longest time a trade is held. All use 1h candles. So a difference can't come from the sides that are allowed, the stop or the longest time. How many trades are long still depends on the conditions. A program worked the 30 frames out from the texts whose hashes are below, and they are equal to those in `FRAMES`. No idea uses `take_profit` or `leverage`.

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
- **How often it trades** belongs to the frame as well. Each text is tried on one year of a made-up coin that has no pattern to earn from. One that opens less than half or more than twice as many trades there as Claude's idea with this number, or fewer than 5, is drawn again. So is one that enters by the same conditions as an earlier one. In that year the random texts open 43 trades in the middle and 1,903 in all, those of Claude 41 and 1,814.
- **The texts were drawn three times, always before any of them ran.** The first draft didn't look at how often they trade: it was 2.5 times as often as Claude's, so the costs would have decided, in Claude's favour. The second had a made-up funding rate that changed at random every 8 hours. Two of its texts would hardly ever have traded on real coins, again in Claude's favour. Now the rate follows Binance's formula and lasts for days.

### The runs

1. Ideas 4 to 30, in the order of the table below. Then the random texts 1 to 30. That is 57 tries (Rule I1).
2. Before each start `compile_strategy` has to give the hash of the table.
3. Each text runs once. What a run without a result means:

| What happened | Then |
|---|---|
| The bias gates block the text | Didn't earn. It isn't started again |
| It has 10 trades or fewer, too few for the gates | Didn't earn: it can't have 30. It isn't started again |
| Valain can't price a trade because of a hole in the data ("no trading in the 24 hours", "hours without a mark price") | Didn't earn: it would come back every time. It isn't started again |
| The message begins with "Freqtrade failed" or "Docker isn't running" | Docker, power and memory are checked first, and the same text is started **once** more when they are fine. If it fails like this again: didn't earn |
| Three runs in a row failed like in the row above | That is the PC and not the texts. All stops until it is repaired. Then these texts begin anew, also one that was already counted |
| The human stopped it, the PC went off, a limit refused it, or any other error | No result. All stops, and the same text runs again once the reason is gone |

4. All 57 are run, also if the answer is clear earlier. Nothing is counted up before that, and no text, seed or measure changes after the first run.
5. If Valain's own code has to be repaired in between, and the repair could change a result that is there already, old and new results are never mixed. Then the human decides whether all texts run again with the new code.

### The measure

A text **earned** if its backtest shows, in the row "After real costs", a result above 0 and in the same row **30 trades or more**. The numbers are those that `get_result` shows: 0.00 isn't above 0. Nothing else counts: not how much, no warning, and not whether holding the coins was better.

Claude's ideas beat chance if so many of the 30 earned:

| Random ones that earned | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude needs | 5 | 7 | 8 | 10 | 11 | 12 | 13 | 15 | 16 | 17 | 18 | 19 | 20 |

| Random ones that earned | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | 25 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude needs | 21 | 22 | 23 | 24 | 24 | 25 | 26 | 27 | 28 | 28 | 29 | 30 | 30 |

If 26 or more random texts earn, Claude can't reach it any more. The table is Fisher's exact test, one-sided, at 5%: `python tests/fixtures/random_rules.py table`.

- **Not reached:** the loop stops for good. The app, the records and the human's own ideas stay.
- **Reached:** the loop may go on with P10.17.

### What it can't tell

- **It is no proof of skill.** Claude was trained on texts about 2021 to 2023 and may know what worked then. So this check can stop the loop, and never confirm it.
- **Unless Claude's advantage is large, it most likely says "not reached".** The plan gave an example in which 10% of the random ideas earn. The review found that this is far too low, and we measured it: on 40 made-up worlds where nothing can be earned but by luck, **10.1 of the 30 random texts earned** on average, about a third, between 2 and 17. With so few trades of 1,000 USDT, luck is larger than the costs. At 10 lucky ones Claude needs 18 of 30. This is how often a real advantage is noticed:

| Random ones that earn, in truth | Claude 40% | 50% | 60% | 70% | 80% | 90% |
|---|---|---|---|---|---|---|
| 10% | 80% | 95% | 99% | 100% | 100% | 100% |
| 20% | 42% | 71% | 91% | 99% | 100% | 100% |
| 30% | 13% | 36% | 67% | 90% | 99% | 100% |
| 40% | 3% | 12% | 35% | 67% | 91% | 99% |
| 50% | 0% | 3% | 12% | 36% | 71% | 95% |

- **"Not reached" doesn't mean that Claude is no better than chance.** It means that 30 ideas couldn't show it. The loop stops then all the same, because that is what was decided.
- In the same worlds 9.6 of Claude's texts earned on average, and the check gave a false "reached" in 1 of 40. So the frames are about equally lucky. The worlds are a guess at real ones: 3 coins that move together, 3 years, 0.11% costs per trade, stops that fill a little late, funding payments left out. `python tests/fixtures/random_rules.py luck` repeats it for the random texts.
- **The 5% is a rough guide.** All 60 trade the same coins on the same days, so they rise and fall together.
- **Chance here means these twelve kinds of conditions.** Claude wrote the program that draws them, and it knew the first three results.
- **How often the random texts really trade isn't known.** The made-up funding rate is a guess, and texts 5 and 9 depend on it most: with a stronger link to the price they could stay below 30 trades. Some of Claude's ideas are as rare.
- It says nothing about whether Claude learns from round to round, because all ideas were written at once.

### The 60 texts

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

## 2. Result

Not run yet.
