# Volunteer computing

This repo is a backup of one Windows PC's volunteer computing setup: the graphics card monitor, the settings, the measurements and the [findings](FINDINGS.md). The running copy stays in Windows. Nothing syncs the two, so you compare and copy by hand. The [sources](#sources) for the facts here are at the end.

The PC has an Intel Arc A750 graphics card and runs three projects.

| Project | Runs on | Program | Purpose |
|---|---|---|---|
| Einstein@Home | Graphics card, first choice | BOINC 8.2.11 | Searches for pulsars |
| Amicable Numbers | Graphics card, when Einstein has no work | BOINC 8.2.11 | Searches for amicable number pairs |
| Folding@home | 4 processor threads | Folding@home 8.5.6 | Simulates proteins |

## Files

| Path | Purpose |
|---|---|
| [`monitor/Amicable cooldown.py`](<monitor/Amicable cooldown.py>) | The monitor. Every 5 seconds it reads both temperatures. It pauses Amicable at 85°C, resumes it once both are below 75°C, and refreshes a stuck memory reading. It limits the card to 125 W while BOINC may use it and restores 190 W when BOINC stops. |
| [`monitor/Amicable cooldown task.xml`](<monitor/Amicable cooldown task.xml>) | The Windows scheduled task that starts the monitor at sign-in with admin rights. `__USER_ID__` and `__LOCALAPPDATA__` stand in for the account and its folder. |
| [`settings/`](settings) | Two BOINC files: when it may run, and how the client behaves. |
| [`measurements/`](measurements) | Two read-only Windows scripts. `watch.py` samples power, temperature and fan speed. `arc_power.py` reports the allowed power range. |
| [`tests/test_monitor.py`](tests/test_monitor.py) | Offline tests. They use fake readings and never touch BOINC or the card. |
| [`evidence/`](evidence) | Log copies that the findings cite. |

Not in the repo: account keys, passwords, BOINC state files and the Folding@home database.

## Settings outside the files

**BOINC projects.** Set these in each project's website preferences.

| Preference | Einstein@Home | Amicable Numbers |
|---|---|---|
| Project URL | `https://einstein.phys.uwm.edu/` | `https://sech.me/boinc/Amicable/` |
| Resource share | 100 | 0, which makes it the backup |
| Use CPU | No | No |
| Use Intel GPU | Yes | Yes |
| Test applications | Yes | No |
| Job and CPU limits | Not set | 2 jobs, 2 CPUs |

**Folding@home.** The default resource group has these settings, and the client has no account.

| Setting | Value |
|---|---|
| CPU threads (`cpus`) | 4 |
| Graphics cards (`gpus`) | None enabled |
| Only when idle (`on_idle`) | On |
| While on battery (`on_battery`) | Off |
| Keep the PC awake (`keep_awake`) | Off |

**The two programs define idle differently.**

- BOINC waits for 3 minutes without input ([`global_prefs_override.xml`](settings/global_prefs_override.xml), `idle_time_to_run`).
- Folding@home 8.5.6 waits until the display is off or Windows is in away mode ([`WinOSImpl.h`](https://github.com/FoldingAtHome/fah-client-bastet/blob/93b96817a82ade9769fba3571ac697788f13357a/src/fah/client/win/WinOSImpl.h#L77), [`Group.cpp`](https://github.com/FoldingAtHome/fah-client-bastet/blob/93b96817a82ade9769fba3571ac697788f13357a/src/fah/client/Group.cpp#L83-L84)). An unused PC with its display on does not fold.

## Restore on a new Windows install

These steps are written from the live setup. Nobody has run them on a clean PC.

1. Install Python 3.13 for your account in its default folder, `%LOCALAPPDATA%\Programs\Python\Python313`. The monitor needs no packages.
2. Create `%LOCALAPPDATA%\EinsteinTrial` with `bin` and `data` folders. Put the BOINC 8.2.11 program files in `bin`.
3. Copy both files from `settings` into `data`. Copy `monitor\Amicable cooldown.py` into `EinsteinTrial`.
4. Add a shortcut to the Startup folder (`shell:startup`), then open it.
   - Target: `%LOCALAPPDATA%\EinsteinTrial\bin\boinc.exe --detach_console --redirectio --dir "%LOCALAPPDATA%\EinsteinTrial\data"`
   - Start in: `%LOCALAPPDATA%\EinsteinTrial\data`
5. Set the website preferences above. Then attach each project in PowerShell with your own account key from its website. `Read-Host` keeps the key out of the command history. BOINC stores it in `data\account_*.xml`, so never copy that file here.

   ```powershell
   cd "$env:LOCALAPPDATA\EinsteinTrial\data"
   $key = Read-Host 'Account key' -AsSecureString
   ..\bin\boinccmd.exe --project_attach '<project URL>' ([Net.NetworkCredential]::new('', $key).Password)
   Remove-Variable key
   ```

6. Open PowerShell as administrator in this repo, then register and start the monitor:

   ```powershell
   $xml = Get-Content -Raw 'monitor\Amicable cooldown task.xml'
   $xml = $xml.Replace('__USER_ID__', "$env:USERDOMAIN\$env:USERNAME").Replace('__LOCALAPPDATA__', $env:LOCALAPPDATA)
   Register-ScheduledTask -TaskName 'Amicable cooldown' -Xml $xml
   Start-ScheduledTask -TaskName 'Amicable cooldown'
   ```

7. Install Folding@home 8.5.6 in `%LOCALAPPDATA%\Programs\FoldingAtHome` and create `%LOCALAPPDATA%\FoldingAtHome`. Add a second Startup shortcut, then open it.
   - Target: `%LOCALAPPDATA%\Programs\FoldingAtHome\HideConsole.exe "%LOCALAPPDATA%\Programs\FoldingAtHome\FAHClient.exe" --cpus=4`
   - Start in: `%LOCALAPPDATA%\FoldingAtHome`

   A new client starts paused, with idle-only off. In its web control, set 4 CPU threads, disable every graphics card and turn on idle-only. Turn off running on battery and keeping the PC awake. Then start folding. Set idle-only there, because the client ignored `--on-idle=true` on the command line.

   When a job arrives, the client's `log.txt` shows `Added new work unit: cpus:4 gpus:` with nothing after `gpus:`.

8. Run the check below.

## Check that the monitor is running

```powershell
(Get-ScheduledTask -TaskName 'Amicable cooldown').State
Get-Content "$env:LOCALAPPDATA\EinsteinTrial\Amicable cooldown.log" -Tail 3
```

The state is `Running`, and the log gets a status line about every 5 minutes.

## Compare with the live copy

Run this from the repo root in WSL. No output means the files match.

```bash
live="$(wslpath "$(cd /mnt/c && /mnt/c/Windows/System32/cmd.exe /c 'echo %LOCALAPPDATA%' | tr -d '\r')")/EinsteinTrial"
cmp "$live/Amicable cooldown.py" 'monitor/Amicable cooldown.py'
cmp "$live/data/global_prefs_override.xml" settings/global_prefs_override.xml
cmp "$live/data/cc_config.xml" settings/cc_config.xml
```

To see the live task, run `Export-ScheduledTask -TaskName 'Amicable cooldown'` in PowerShell. Replace your account name, account ID and folder before saving it here.

## Change the monitor

1. Edit the repo copy and run the tests from the repo root in WSL:

   ```bash
   python3 -I tests/test_monitor.py
   ```

2. Save a dated backup of the live script beside it, then copy the new one over it.
3. Restart the task in an administrator PowerShell:

   ```powershell
   Stop-ScheduledTask -TaskName 'Amicable cooldown'
   Start-Sleep 3
   Start-ScheduledTask -TaskName 'Amicable cooldown'
   ```

4. Run the check above and look for a new log line. The monitor failed to come back after restarts on December 22 and 24, which left the card unguarded until someone started it again. If the state is `Ready`, start the task again.
5. Commit the repo copy.

After editing a BOINC settings file, run `..\bin\boinccmd.exe --read_global_prefs_override` or `--read_cc_config` from the `data` folder.

## Set your own power limit

The monitor keeps a limit you set in Intel Graphics Software only while BOINC is stopped.

| BOINC | What the monitor does |
|---|---|
| May use the card | Replaces any other limit with 125 W |
| Stopped, limit is 125 W | Changes it to 190 W, even if you chose 125 W yourself |
| Stopped, any other limit | Leaves it alone |

When BOINC starts again, your limit is replaced. It does not come back when BOINC stops. The card goes to 190 W.

## Stop BOINC and its monitor

Folding@home keeps running. Stop BOINC first, because the monitor restores 190 W only while it is running.

1. From the `data` folder, run `..\bin\boinccmd.exe --quit`.
2. Wait 30 seconds, then read the last power change:

   ```powershell
   Select-String 'Power limit' "$env:LOCALAPPDATA\EinsteinTrial\Amicable cooldown.log" |
     Select-Object -Last 1 -ExpandProperty Line
   ```

   - **It ends in `-> 190 W`.** The monitor has restored 190 W. The line can be old, because nothing new is logged when the card was already at 190 W or at a limit you set.
   - **It ends in `-> 125 W`, reports an error or is missing.** Check the limit in Intel Graphics Software under Performance, and set 190 W if it still shows 125 W.
3. In an administrator PowerShell, run `Stop-ScheduledTask -TaskName 'Amicable cooldown'`.

BOINC and the monitor both start again at the next sign-in. If the monitor dies and leaves the card at 125 W, start its task again or set 190 W in Intel Graphics Software.

## Sources

`thread:N` is position N in the private T3 Code thread `4c5cc869-911f-4223-b5de-583e7cc92254`. Live files and commands were read on December 26, 2026.

| Fact | Source |
|---|---|
| BOINC version | `bin\boinc.exe --version` |
| Folding@home version | `Version` line at the top of the client's log, thread:493 |
| BOINC project preferences | Preference fields in the live `data\account_*.xml` files, which stay out of the repo |
| Folding@home settings | Live client state, thread:499. No account, thread:201 |
| New Folding@home client defaults | [`group.json`](https://github.com/FoldingAtHome/fah-client-bastet/blob/93b96817a82ade9769fba3571ac697788f13357a/src/resources/group.json) |
| Ignored `--on-idle=true` | thread:186 |
| Startup shortcuts | Targets of the two live shortcuts, read with `WScript.Shell` |
| Python path, admin rights, start at sign-in | [Task XML](<monitor/Amicable cooldown task.xml>), exported with `Export-ScheduledTask` |
| Temperatures, power limits, 5-minute status line | [Monitor](<monitor/Amicable cooldown.py>), constants at the top, `match_power_limit` and `main` |
| Failed restarts | thread:905 for December 22, thread:1013 for December 24 |
| Power limit slider in Intel Graphics Software | thread:996 |
