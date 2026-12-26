# Findings, December 18 to 26, 2026

Limiting the Arc A750 to 125 W stopped the repeated heating and cooling. The 85°C pause rule stays on as a backup.

Times are Eastern. Sources in brackets:

- `log:N` is line N of [`evidence/Amicable cooldown.log`](<evidence/Amicable cooldown.log>), a copy taken on December 26 at 11:29 AM.
- `watch:N` is line N of [`evidence/watch125.txt`](evidence/watch125.txt), sampled every 10 seconds.
- `boinc:N` is line N of [`evidence/boinc-idle-stops.txt`](evidence/boinc-idle-stops.txt), an excerpt of BOINC's own log.
- `thread:N` is message position N in the private T3 Code thread `4c5cc869-911f-4223-b5de-583e7cc92254`, where the work happened.

## The pause rule caused temperature swings

The monitor can only turn Amicable fully on or off, so at the stock 190 W limit the card kept heating to 85°C and cooling again.

- In the 24 hours to 9:34 PM on December 23, Amicable paused 123 times. The core typically fell from about 85°C to 58°C, and memory from about 84°C to 70°C [thread:949].
- Pauses took 31% of a 24-hour period that ended about two and a half hours earlier [thread:930].
- One unusually hot task ran from 12:45 to 7:35 AM on December 23 and caused 77 of those pauses. The cause is unknown [thread:930, thread:949].

Repeated swings wear out solder ([solder fatigue](https://en.wikipedia.org/wiki/Solder_fatigue)). We found no damage and could not estimate any lost lifespan [thread:949].

## The debate kept 85°C and 75°C

Two agents argued over the thresholds and a third judged [thread:467].

| Setting | Lower heat | More research | Verdict |
|---|---|---|---|
| Pause Amicable at | 82°C | 85°C | 85°C |
| Resume below | 70°C | 75°C | 75°C |
| Fixed cooldown time | None | None | None |

- The card had run at 83 to 84°C without slowing itself, so an 82°C pause would interrupt useful work [thread:363, thread:467].
- 85°C leaves a 5°C margin. Asked about A750 memory temperatures, [Intel support said](https://community.intel.com/t/arc-a750-vram-temps/118026) "the Intel Arc card threshold is 90°C" and anything lower is expected. This card slowed itself at 89 to 90°C [thread:379].
- A pause can repeat work. One paused task was about 23 seconds past its last checkpoint [thread:451].

The verdict called these a reasonable start, not a proven optimum [thread:467]. The owner kept them [thread:469].

## The memory sensor sticks while the card is idle

After a pause, the memory reading can stay at its last hot value while the core cools. Amicable then stays paused for no reason.

- On December 20, memory read 84°C for 42 minutes while the core cooled to 49°C, then read 56°C [log:311-320].
- Copying a small block of data to the card's memory dropped a stuck 82°C reading to 56°C in about two seconds [thread:542].
- Updating the driver to 32.0.101.9261 did not fix it. On December 22, memory read 86°C for 65 minutes, then 56°C [thread:816, log:481-495].

The monitor now copies 32 MB to the card and back 4 times when a pause passes 6 minutes, the core is under 60°C and memory still reads 75°C or more [thread:905]. The 6-minute wait comes from 55 earlier pauses, 54 of which ended within 5 minutes 25 seconds [thread:565].

It has worked on all five real cases. Readings of 78 to 84°C fell to 60 to 64°C [log:925, log:994, log:1013, log:1039, log:1105]. Whether the driver or the card causes the fault is unknown [thread:548].

## The 125 W limit ended the swings

The driver allows 95 to 228 W, with 190 W as the default ([`evidence/arc_power-190W.txt`](evidence/arc_power-190W.txt), line 6). The trial started on December 23 at about 9:46 PM [thread:972].

| | 190 W limit | 125 W limit |
|---|---|---|
| Power while running Amicable | About 147 W [thread:949] | 125 W average [watch:12-150] |
| Core | 83 to 85°C, then a pause [thread:983] | 69 to 78°C [watch:12-150] |
| Memory | 84 to 86°C, then a pause [thread:983] | 76 to 78°C [watch:12-150] |
| Pauses | 123 in 24 hours [thread:949] | 0 in 61 hours [log:1316-2064] |

- The highest logged readings in those 61 hours are 78°C core and 82°C memory [log:1561, log:1981]. The log records a reading about every 5 minutes, so short peaks can be missing.
- Output stayed at about 7 Amicable tasks per hour, the same as the day before without the hot task [thread:1020]. This was not a controlled comparison.
- No task as hot as the December 23 one is known to have run at 125 W.

## December 25: the limit stayed on while the PC was in use

The monitor should restore 190 W when someone uses the PC. On December 25, BOINC stopped for that reason from 1:36 to 1:41 AM [boinc:1-2], but the card stayed at 125 W. The log has no power change between lines 1482 and 1777.

**Cause.** When the PC is in use, BOINC reports the stop only under "CPU status". "GPU status" still says "not suspended", and the monitor read only that line [thread:1068].

**Fix.** The monitor now requires both lines to say "not suspended" (`boinc_may_use_gpu` in the [monitor](<monitor/Amicable cooldown.py>)). A manual stop confirmed it [log:1777-1778].

**Confirmed in real use.** Later that day the PC was used twice. The limit rose to 190 W and returned to 125 W within 2 seconds of BOINC stopping and starting each time [boinc:3-6, log:1807, log:1809, log:1840, log:1842].

## The PC co-discovered an amicable pair

In an amicable pair, each number equals the sum of the other's proper divisors. On December 18, within 43 minutes of joining Amicable Numbers, the PC found this one [thread:232]:

- 1,589,359,064,441,918,826,735 = 3² × 5 × 7² × 19 × 12671 × 728869 × 4107707
- 1,784,246,134,642,660,603,665 = 3² × 5 × 19 × 43 × 79 × 19013 × 41381 × 780803

The project credits two volunteers. The other PC found the pair about seven minutes earlier, and both results were validated [thread:217, thread:232]. [`tests/test_monitor.py`](tests/test_monitor.py) recomputes both sums.

Such finds are common here. The search reported 3 million new pairs in its first 11.5 days ([project forum](https://sech.me/boinc/Amicable/forum_thread.php?id=363#2493), thread:232).
