# Do Claude's ideas beat chance? (P7.12)

Status: **design finished, nothing has run yet.** §1 was written and committed on 2026-12-28, before the first backtest of ideas 4 to 30 and of any random text. The result goes into §2, whatever it is. The verdict rule ([verdict-rule.md](verdict-rule.md)) doesn't change with this check.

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
- **What was known when this was written:** the results of ideas 1 to 3. Two of them count as "earned" by the measure below, 1 and 3. Ideas 4 to 30 and this design came after that.

### How a random text is drawn

Program: `tests/fixtures/random_rules.py`. Seed: `valain P7.12`, then the number of the text and of the attempt. It wrote [random_rules.txt](../../tests/fixtures/random_rules.txt), and the same seed always gives the same 30 texts. No real data was read for it.

**The frame is Claude's, the conditions are chance.** Random text number i takes from Claude's idea number i: long, short or both, how many conditions there are to enter and to exit, the stop, and the longest time a trade is held. All use 1h candles. So a difference can't come from, say, more long trades in a rising market.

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
- **How often it trades** belongs to the frame as well. Each text is tried on one year of a made-up coin that has no pattern to earn from. One that opens less than half or more than twice as many trades there as Claude's idea with this number, or fewer than 5, is drawn again. The first draft didn't have this rule: its texts traded 2.5 times as often as Claude's (in the middle 102 to 40 trades in that year), so the costs would have decided, and in Claude's favour. Now it is 43 to 40. Both versions were made before any random text ran.

### The runs

1. Ideas 4 to 30, in the order of the table below. Then the random texts 1 to 30. That is 57 tries (Rule I1).
2. Before each start `compile_strategy` has to give the hash of the table.
3. Each text runs once. If a run fails because of Docker or the engine, the same one is started **once** more.
4. All 57 are run, also if the answer is clear earlier. Nothing is counted up before that, and no text, seed or measure changes after the first run.

### The measure

A text **earned** if its backtest shows, in the row "After real costs", a result above 0, with **30 trades or more**. Nothing else counts: not how much, no warning, and not whether holding the coins was better. A text that the bias gates block, or whose run fails twice, counts as **didn't earn**, on both sides.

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
- **A small advantage stays hidden.** If in truth 40% of Claude's ideas earn and 10% of the random ones, it is noticed in 80% of the cases. With 20% against 10% it is only 16%.
- **The 5% is a rough guide.** All 60 trade the same coins on the same days, so they rise and fall together.
- **Chance here means these twelve kinds of conditions.** Claude wrote the program that draws them, and it knew the first three results.
- It says nothing about whether Claude learns from round to round, because all ideas were written at once.

### The 60 texts

| No. | Idea by Claude | Its hash | Hash of the random text |
|---|---|---|---|
| 1 | slow_breakout | `9e124173ec7734aa3dba62462ae2dbf0bb443d3f0d4fe3b13c3a759a918577d9` | `a4284764b8da2909d6bd11c8ea48fc96677a412899b9df39d41e420262924353` |
| 2 | crowded_side | `f452fd770dde44a7655989bf74791cf466d3919a996f103e9fa894a346d0b61a` | `d5b100427faafdc6f5337025869e50f719178758ba6aeb814d2b3981b7371c34` |
| 3 | forced_selling | `91627b4582d6e8b9a07ffb2f59f45e467341318ae88b0667d1a8b4d5bbcaaf0c` | `a2377a6aee9ff63ca2c9e0c60b00949fd1cf721ca339967efa4ed20fc5a22f74` |
| 4 | calm_before_move | `fa9a28db3ec8365678477e3078e4a994018eff43b65db2402237869d645840eb` | `2742e7bc7dbea2d240042dcfc312edbbae4675f558fb2c3183c2fcefee305df1` |
| 5 | dip_in_trend | `fda79c38830349acbd2bc6475e9bbbaccf487f36103ac678afd1b2d398e01d10` | `050fc5baca9b8240e85dac5f67b685135313eba5306b2214a38f35e48de2707c` |
| 6 | weekend_back | `c6328e050cf084b6caa5dbbf47c1dda9b6f1c9f6a707c9386847e283a8528cc0` | `0663332729e81773c5916495d9a4e7132b794f11b18ef4c2f47c67c85f76753f` |
| 7 | paid_to_wait | `82d953692d9894f851bc5cdb2a81f0ec8b1ea77940f476d4d860cee8ab50db22` | `46abe5a089493722f699c23048a54404be7d1cbba9e1f26e2551acb1b845b151` |
| 8 | failed_breakout | `3c7568e6b106156bb10263abc6744063d4e18e23d84d187279eccbc8ad05d114` | `1cb51e489e8c4cd4946936f51a069f597c49c11800aabf847e01a657555a3cbd` |
| 9 | loud_candle | `dd649f2b3b59aae587b7c76b0e34f9e5798fe05ee13430239cd509bd9feaab1d` | `681f1529efa26a164b91280336583b873d8487d5876ca429f0e726c03e2c68e4` |
| 10 | tired_rise | `9e2559d0cd35dc973cb50e6b81fe2c6e8b567c070ee6c553032091c7285bd5e3` | `5fa72434d8f5464e0aed79e14e75c83f8fab45109b3813e16d08ff4712d8aa98` |
| 11 | half_day_follow | `fd68b69b2ab0088f238ac95f744d75f9d451fc64ebbb533f313dfb449e130012` | `bc7b3423319113239a28ee48a0d244e6039163a5047fe992204edd7a85499cf3` |
| 12 | flat_range | `f7cd6490a9b70d6e4056660d4846839615b47a08c201db63a2cbe6021431e178` | `32910a33f05074f338fb6e34657466ad6e8b63674abcb0b7b538163e51d5b527` |
| 13 | smooth_path | `12940252018d31eb429e57c6d751bd34020f895d5d679f8a0fa8406a21644900` | `0707b577965c7effe905241647bbec538e1619c0f38544dfd157218140805853` |
| 14 | after_the_storm | `f9d3e1faaba62a4a8dcd83c505ebecf94e84f7c5503e47bdbaf9b567e172bd83` | `941130a615c444dd3e735e8d217e69132c1ed33e9adf31bb0c4bffb2b9c894db` |
| 15 | morning_return | `50e6a1ffe31c9573d2f0cd6c54e847f12078352c77959f00f517101101bf20b4` | `ac538c8c992f8180ea40ba61e46c5d203261f3faea8db36efdc667c6a5610c12` |
| 16 | funding_flip | `16bb4d9f06da457eaf7f9975d778ce020bab59e3eddaea03e47ac27c80bceeb1` | `64d450506f42f363fceddf02708a4f8f14b1f10c8947c59c74cbaa09a9500f2d` |
| 17 | sold_bounces | `54b1a7e2dfb79f06b9ed6e9b0ef998d3a8b8ed5d081850c1fb375cff69e95bf8` | `59c458b6b5460433c3d6afbf1ad44e9db8c315cb2a10ca9f9f6b306a3ccbb373` |
| 18 | after_payment | `f0f3167d1956bf7babc0b6dae008b1385d12bb81aedc1af1cac288bcb9c5fbd2` | `5b6131cf45ed7d7eafceb5f4d07f840ae972bfa54000ca2282885bf7591ab0e3` |
| 19 | long_wick | `9b53c9623e04164957ce5ce1df2c6ded337940c2c6ea5fd08087001c9d0f2205` | `a2674f29734f92c4dcda6ab15161256c45aeb621205ec9c9045938df286b80e2` |
| 20 | weaker_lows | `2e98e7643f72e4457ed42733f4a3ce9a93bf7fbee10e21d0d66d2fa677d184d2` | `b0470f57c267a118fa019624691a96ef545b9ec3e69529d92701ffd26faf809b` |
| 21 | week_start | `4c2d8a94384d4b9d04a78180c6299f089313f4dff5b598c36e7e9b550df35123` | `dbf51f97255ebcba1bd43c57041d2bf35f09614d683a3b2dc54e969e2ea4294c` |
| 22 | profit_takers | `25f96df2c41504ea2354fe6b59fb6cf93f714f9387d23f781ad2bfbae9dea217` | `4361f9c715b2b7568f3bcd354d09b5ff3cbf9c03bfefd3ea8a4612965857f448` |
| 23 | no_sellers_left | `80e9426913d25c36e18695e97f493196eb7c1677930ddd7031419b8f5e8a3b08` | `ad37ee9c091858febf0cb7b83d18f7c8d686fdbe5d44b4b12b0137e1a4e44228` |
| 24 | impatient_hour | `7e30a55acceafcb14fffbe18f70c78efbd84427af4866f015a101ac6fea6f3b3` | `8198325d46e28581432c51923a66f02da689c067807b80adc8e06d1cfbb92d06` |
| 25 | averages_cross | `ae863488e8913f1c588fda4ff86ca11a98ef5384e5aa53ad3c60083ce245fda3` | `c6b707dacf835e0c48fd42106c64e23b911b43986c9032dd77cb99f1bc9a23c6` |
| 26 | rising_floor | `ef1c21572a34b180c245f222f672e048c5a4103ef119aa4f02cb95a1d3045645` | `5c81a3db2c635b756591de6df4e483a07b050709bbd5d59327b2006727884cdd` |
| 27 | friday_exit | `b56b6ba13fbd6fb37b0f53d29931db4f6fab3560ddae05afce3ed5b7bf1a8c06` | `3b8702c6d67030cb6d8d493eb67ec3daaae2c13080d02ceeafc3f4849edb59e5` |
| 28 | unloved_rise | `23737dd6e96496da82d1ef2534e24266232aee3b4c0c79c1ae8827a3bfba36ca` | `435a332d01bc0b276828b33c48f9f2adfcf197f12af6f4d735efad24057526b7` |
| 29 | old_ceiling | `8bd834b774d21b91f15e84b8106d38cc0eb913fe7d88147d66efb8ccf98c1711` | `50a8ae01e0555bf635bd83428c5ef7860839b876dbf2a542203eb8a061facb04` |
| 30 | strong_finish | `9e6e535f2a80103adfea23e08fd08e57d51c00d0e718df4ff35b798c68a22669` | `78afa3bd2bf5e0fc754fdde7a784632d068e2bf68e9f3209c8140b62b9bec37e` |

## 2. Result

Not run yet.
