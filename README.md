# Einstein

Windows Python loads the temperature monitor from the Einstein checkout in WSL. The [scheduled task](<monitor/Amicable cooldown task.xml>) supplies the script path. Changing the repo alone does not change an installed task. Keep BOINC, its settings, account keys, job data, the monitor log and the pause marker in `%LOCALAPPDATA%\EinsteinTrial` on Windows.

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
| [`monitor/Amicable cooldown task.xml`](<monitor/Amicable cooldown task.xml>) | Template for the elevated Windows sign-in task. Fill in the Windows account, local application folder and WSL checkout path when registering it. |
| [`settings/`](settings) | Reference copies of the two Windows BOINC settings files. |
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

These steps have not been tested on a clean PC. Use a trusted checkout. The scheduled task runs the code in it with administrator rights. Do development in a separate worktree so the task cannot start unreviewed changes.

1. Install Python 3.13 for your account in its default folder, `%LOCALAPPDATA%\Programs\Python\Python313`. The monitor needs no packages.
2. Create `%LOCALAPPDATA%\EinsteinTrial` with `bin` and `data` folders. Put the BOINC 8.2.11 program files in `bin`.
3. Copy both files from `settings` into `data` as regular files. Keep the monitor in WSL. In the repo root, run `wslpath -w "$PWD"` to get its Windows path.
4. Create a BOINC shortcut in the Startup folder (`shell:startup`) and open it. Leave GPU work suspended while you install and verify the monitor. Before attaching projects, run `..\bin\boinccmd.exe --set_gpu_mode never` from the `data` folder. Confirm GPU suspension with `..\bin\boinccmd.exe --get_cc_status`.
   - Target: `%LOCALAPPDATA%\EinsteinTrial\bin\boinc.exe --detach_console --redirectio --dir "%LOCALAPPDATA%\EinsteinTrial\data"`
   - Start in: `%LOCALAPPDATA%\EinsteinTrial\data`
5. Set the website preferences above. Then attach each project in PowerShell with your own account key from its website. `Read-Host` keeps the key out of the command history. BOINC stores it in `data\account_*.xml`, so never copy that file here.

   ```powershell
   cd "$env:LOCALAPPDATA\EinsteinTrial\data"
   $key = Read-Host 'Account key' -AsSecureString
   ..\bin\boinccmd.exe --project_attach '<project URL>' ([Net.NetworkCredential]::new('', $key).Password)
   Remove-Variable key
   ```

6. Follow [the task setup](#run-the-monitor-from-wsl) below. Skip the backup on a new install. Verify the monitor before enabling GPU work.

7. Install Folding@home 8.5.6 in `%LOCALAPPDATA%\Programs\FoldingAtHome` and create `%LOCALAPPDATA%\FoldingAtHome`. Add a Startup shortcut for Folding@home, then open it.
   - Target: `%LOCALAPPDATA%\Programs\FoldingAtHome\HideConsole.exe "%LOCALAPPDATA%\Programs\FoldingAtHome\FAHClient.exe" --cpus=4`
   - Start in: `%LOCALAPPDATA%\FoldingAtHome`

   A new client starts paused, with idle-only off. In its web control, set 4 CPU threads, disable every graphics card and turn on idle-only. Turn off running on battery and keeping the PC awake. Then start folding. Set idle-only there, because the client ignored `--on-idle=true` on the command line.

   When a job arrives, the client's `log.txt` shows `Added new work unit: cpus:4 gpus:` with nothing after `gpus:`.

8. Check both programs after the next sign-in.

## Run the monitor from WSL

The Windows task starts `Amicable cooldown fallback.py` from `EinsteinTrial`. That file is the monitor itself. It gives [Ubuntu](https://github.com/microsoft/WSL/blob/e7ef9a88db1e5e5745ed93bdce3eb9d8ee5f8aee/doc/docs/technical-documentation/plan9.md#L13-L17) 10 seconds to return the repo script. If the read fails or stalls, the local monitor runs until the next restart. After the repo version reads both temperatures and checks power and BOINC, it saves the bytes it ran to a temporary file and replaces the fallback. A failed save leaves the previous file intact.

The [sign-in trigger repeats every minute](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-repetitiontype-complextype). Windows skips duplicate starts. It cannot detect a hung process. Check the log after a restart and the next real sign-in. Cold sign-in with an elevated task has not been tested.

### Prepare the switch

Run `python3 -I tests/test_monitor.py` and `wslpath -w "$PWD"` in the trusted WSL checkout of `einstein`. The task runs code from that path as administrator. Keep other branches in separate worktrees. After a folder rename, register the task again with the new path.

Use administrator PowerShell under the same Windows account. Run these blocks in one session. Stop on any error. Have the rollback commands ready before stopping the monitor. It cannot pause Amicable at 85°C while it is down.

```powershell
$ErrorActionPreference = 'Stop'
$repo = Read-Host 'Windows path to the WSL repo root'
$name = 'Amicable cooldown'
$root = "$env:LOCALAPPDATA\EinsteinTrial"
$cmd = "$root\bin\boinccmd.exe"
$log = "$root\$name.log"
$script = "$repo\monitor\$name.py"
$fallback = "$root\$name fallback.py"
$backup = "$root\$name-$(Get-Date -Format yyyyMMdd-HHmmss).xml"
Set-Location -LiteralPath "$root\data"
& $cmd --get_cc_status
```

Record the current and permanent GPU modes. On this PC both normally say `according to prefs`. If an override is active, wait for it to expire. On a new installation, start BOINC with GPU work suspended before checking the monitor. For a new install, keep the permanent GPU mode at `never` through the first sign-in. Verify BOINC started and repeat the process, temperature and power checks below before enabling automatic GPU work.

```powershell
$xml = Get-Content -Raw -LiteralPath "$repo\monitor\$name task.xml"
$xml = $xml.Replace('__USER_ID__', [Security.SecurityElement]::Escape([Security.Principal.WindowsIdentity]::GetCurrent().Name))
$xml = $xml.Replace('__LOCALAPPDATA__', [Security.SecurityElement]::Escape($env:LOCALAPPDATA))
$xml = $xml.Replace('__WSL_REPO_UNC__', [Security.SecurityElement]::Escape($repo))
$old = Get-ScheduledTask -TaskPath '\' | Where-Object TaskName -eq $name
if ($old) {
    $saved = Export-ScheduledTask -TaskName $name -TaskPath '\'
    Set-Content -LiteralPath $backup -Value $saved -Encoding Unicode
    if ((Get-Content -Raw -LiteralPath $backup).Trim() -ne $saved.Trim()) { throw 'Bad backup' }
    $backup
}
if (!(Test-Path -LiteralPath $fallback)) {
    [IO.File]::Copy($script, $fallback)
    if ((Get-FileHash -LiteralPath $script).Hash -ne (Get-FileHash -LiteralPath $fallback).Hash) {
        throw 'Check the fallback before continuing'
    }
}
```

Keep the original Windows script and pause marker intact. For an existing fallback, verify that it is a trusted version that supports `--repo`. The following commands pause GPU work for ten minutes. The pause expires automatically. If recovery takes longer, renew it before it expires.

```powershell
function Get-CooldownProcess {
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
        Where-Object { $_.CommandLine -like '*Amicable cooldown*.py*' }
}
function Stop-CooldownTask {
    Disable-ScheduledTask -TaskName $name
    Stop-ScheduledTask -TaskName $name
    Start-Sleep 5
    if (Get-CooldownProcess) { throw 'Monitor still running' }
}
& $cmd --set_gpu_mode never 600
if ($LASTEXITCODE) { throw 'Cannot suspend GPU work' }
& $cmd --get_cc_status
& $cmd --get_tasks
```

Confirm the GPU is suspended and no GPU job is executing. If unsure, leave the old monitor running.

### Switch and check

```powershell
$started = Get-Date
if ($old) { Stop-CooldownTask }
Register-ScheduledTask -TaskName $name -Xml $xml -Force
Start-ScheduledTask -TaskName $name
```

Run this check after every start, including rollback. Restarts failed on December 22 and 24.

```powershell
Start-Sleep 20
(Get-ScheduledTask -TaskName $name).State
Get-CooldownProcess | Select-Object CreationDate, CommandLine
$started
Get-Content -LiteralPath $log -Tail 8
```

Require `Running`, exactly one new process with the expected command line, and a fresh `Core/memory C` line with two numeric temperatures. Check the log for the source used and for sensor, power or BOINC errors. For the new task, expect `Using WSL monitor` followed by `Updated Windows fallback`. A line saying `Using local fallback` means the Windows copy is protecting the card. The command line alone cannot distinguish the two. If the repo version is not healthy within two minutes of stopping the old task, roll back.

### Roll back

Confirm the GPU is still suspended. Use the saved task XML. If registration failed and the task is absent, skip the stop command.

```powershell
$original = Get-Content -Raw -LiteralPath $backup
Stop-CooldownTask
Register-ScheduledTask -TaskName $name -Xml $original -Force
$started = Get-Date
Start-ScheduledTask -TaskName $name
```

Repeat the checks with the original Windows script path. If neither monitor works, keep GPU work suspended and investigate before the pause expires. On a fresh installation with no previous task, keep the permanent GPU mode set to `never` until the monitor passes the checks.

### Resume after either successful start

For an existing installation that used automatic mode, run `& $cmd --set_gpu_mode auto 0`. For a different mode, restore that mode instead. Confirm with `& $cmd --get_cc_status`. Check the power limit in Intel Graphics Software, or run `& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -I -S -B -c "import runpy, sys; print(runpy.run_path(sys.argv[1])['Arc']().power_limit())" $fallback` to read it in milliwatts. Expect 125 W when both CPU and GPU work are allowed, or 190 W when suspended after running at 125 W. Confirm the log continues to update about every five minutes.

### Update the monitor or settings

1. Before updating, confirm the running monitor passed the checks above. Require an empty `git status --porcelain` in WSL and matching hashes from `Get-FileHash -LiteralPath $script, $fallback` in PowerShell. Only then record `git rev-parse HEAD` as the working commit. Save a dated backup of the fallback in `EinsteinTrial`.
2. Pause GPU work, confirm it stopped and run `Stop-CooldownTask`. Update the checkout to the reviewed version. Run `Enable-ScheduledTask -TaskName $name`, set `$started = Get-Date` and run `Start-ScheduledTask -TaskName $name`. Repeat the restart checks.
3. If the update fails, keep GPU work paused and run `Stop-CooldownTask`. With a clean checkout, run `git switch --detach <working-commit>` in WSL. Restore the dated fallback in Windows. Restoring task XML alone still loads the changed script.
4. After a rollback, run `Enable-ScheduledTask -TaskName $name`, set `$started = Get-Date` and run `Start-ScheduledTask -TaskName $name`. Verify the process, temperatures and power before resuming GPU work. The checkout stays at the working commit until you switch to a reviewed fix.

Keep both settings files on Windows. BOINC 8.2.11 [uses defaults when it cannot open the client configuration](https://github.com/BOINC/boinc/blob/5511380b8980935c25c3ea41df3980445419e59e/client/log_flags.cpp#L590-L600) and [skips an unreadable preferences override](https://github.com/BOINC/boinc/blob/5511380b8980935c25c3ea41df3980445419e59e/client/cs_prefs.cpp#L668-L683). Without a base preferences file, [defaults permit CPU work during user activity and pause GPU work](https://github.com/BOINC/boinc/blob/5511380b8980935c25c3ea41df3980445419e59e/lib/prefs.cpp#L247-L254). A link would make those settings depend on WSL at startup.

Compare the two files from the repo root in WSL. No output means both match.

```bash
live="$(wslpath "$(cd /mnt/c && /mnt/c/Windows/System32/cmd.exe /c 'echo %LOCALAPPDATA%' | tr -d '\r')")/EinsteinTrial"
cmp "$live/data/global_prefs_override.xml" settings/global_prefs_override.xml
cmp "$live/data/cc_config.xml" settings/cc_config.xml
```

For an intentional change, back up the Windows file and copy the reviewed file into `data`. From that folder run `..\bin\boinccmd.exe --read_global_prefs_override` or `..\bin\boinccmd.exe --read_cc_config` respectively. Check BOINC's log and compare again.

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
3. In administrator PowerShell, run `Disable-ScheduledTask -TaskName 'Amicable cooldown'` and then `Stop-ScheduledTask -TaskName 'Amicable cooldown'`.

The WSL task retries every minute after sign-in. Use `Enable-ScheduledTask -TaskName 'Amicable cooldown'` and `Start-ScheduledTask -TaskName 'Amicable cooldown'` before resuming BOINC. If the monitor dies and leaves the card at 125 W, start its task again or set 190 W in Intel Graphics Software.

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
| Python path, admin rights, start at sign-in | [Task XML](<monitor/Amicable cooldown task.xml>), adapted from the Windows task exported with `Export-ScheduledTask` |
| Temperatures, power limits, 5-minute status line | [Monitor](<monitor/Amicable cooldown.py>), constants at the top, `match_power_limit` and `main` |
| Failed restarts | thread:905 for December 22, thread:1013 for December 24 |
| Power limit slider in Intel Graphics Software | thread:996 |
