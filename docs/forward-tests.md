# Forward tests

A forward test fixes everything about a trading idea before the days of the test exist: the rules with all their numbers, the coins, the money, the days, and what a PASS needs. When the days are over, the idea trades them once. Nobody can have fitted the rules to days that weren't there yet.

The table below is the public part of it. It gets one row for each test, stopped ones too, and no row is changed or removed. The numbers have no gaps, so a missing one would show.

**The fingerprint** is a SHA-256 hash of one line of text that holds all of the above. It says nothing about the rules, and nobody can find them by trying, because the line also has 32 random digits. But if one letter of the line changes, the fingerprint is another one.

**The version** is the commit with the code that gives the answer. A later version may run the test too, but its answer doesn't decide.

**The date** is proved by the time at which GitHub got the row, which its owner can't choose. The date inside a commit is no proof, because anybody can set that one.

**To check a test,** you need its line, which its owner can show when the test is over. Save it as `line.json` and run this. It must print the fingerprint of the table, and the line must say what the owner says about the test.

```python
import hashlib, json

line = json.load(open("line.json", encoding="utf-8"))
del line["hash"]
text = json.dumps(line, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
print(hashlib.sha256(text.encode("utf-8")).hexdigest())
```

A rehearsal tests the program and not the idea, so it never has a PASS. No row here says that an idea earns money. What is in the line, and every rule: [spec/forward.md](spec/forward.md) §2. How to run a test: [forward-steps.md](forward-steps.md).

| Number | Kind | First day | Last day | Fingerprint | Version of Valain |
|---|---|---|---|---|---|
