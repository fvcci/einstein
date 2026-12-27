# Volunteer computing

Windows Python can run the temperature monitor directly from this WSL checkout. The [scheduled task](<monitor/Amicable cooldown task.xml>) supplies the script path. Changing the repo alone does not change an installed task. Keep BOINC, its settings, account keys, job data, the monitor log and the pause marker in `%LOCALAPPDATA%\EinsteinTrial` on Windows.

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
4. Create a BOINC shortcut outside Startup and open it. Leave GPU work suspended while you install and verify the monitor. Before attaching projects, run `..\bin\boinccmd.exe --set_gpu_mode never` from the `data` folder. Confirm GPU suspension with `..\bin\boinccmd.exe --get_cc_status`.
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

The monitor pauses Amicable Numbers at 85°C. It cannot do that while it is down. Restarts failed on December 22 and 24. Keep BOINC GPU work suspended throughout the switch and rollback.

Opening [the WSL path requests an Ubuntu start](https://github.com/microsoft/WSL/blob/0629695b0169b6148a5c7213688db8305aadbc83/doc/docs/technical-documentation/plan9.md#L13-L17). The task starts at sign-in and [tries again every minute](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-repetitiontype-complextype) if no instance is running. The retry does not depend on Task Scheduler treating a missing script as a failure. It cannot fix a hung process, a wrong path or a permanent WSL outage. A successful launch in an open WSL session does not prove that an elevated task can open the path at sign-in.

### Before switching

1. From the trusted checkout in WSL, run `python3 -I tests/test_monitor.py` and `wslpath -w "$PWD"`. Use the resulting `\\wsl.localhost\...` path below. The task runs that checkout with administrator rights. Keep unreviewed edits in a separate worktree. After a checkout rename, register the task again with the new path.
2. Open Windows PowerShell as administrator under the same account. Run these blocks in one session. Stop on any error.

```powershell
$ErrorActionPreference = 'Stop'
$repo = Read-Host 'Windows path to the WSL repo root'
$name = 'Amicable cooldown'
$root = "$env:LOCALAPPDATA\EinsteinTrial"
$log = "$root\$name.log"
$script = "$repo\monitor\$name.py"
$backup = "$root\$name-$(Get-Date -Format yyyyMMdd-HHmmss).xml"
Set-Location -LiteralPath "$root\data"
$cmd = "$root\bin\boinccmd.exe"
& $cmd --get_cc_status
```

Record the current and permanent GPU modes. The restore command below assumes both are `according to prefs`. If a temporary override is active, wait until it expires. If the permanent mode differs, restore that mode instead.

```powershell
& $cmd --set_gpu_mode never
if ($LASTEXITCODE) { throw 'Cannot suspend GPU work' }
& $cmd --get_cc_status
& $cmd --get_tasks
```

Confirm the GPU is suspended indefinitely and no GPU task is executing. If the status is unclear, leave the old monitor running. Keep the live script and its `.paused` marker intact. On an existing installation, back up the current task before stopping it.

```powershell
if (!(Test-Path -LiteralPath $script -PathType Leaf)) { throw 'Monitor missing' }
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
    Disable-ScheduledTask -TaskName $name
    Stop-ScheduledTask -TaskName $name
    Start-Sleep 5
    if (Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
        Where-Object { $_.CommandLine -like '*Amicable cooldown.py*' }) { throw 'Monitor still running' }
}
Register-ScheduledTask -TaskName $name -Xml $xml -Force
$started = Get-Date
Start-ScheduledTask -TaskName $name
```

### Verify the restart

After 15 seconds, check the task, process and log together.

```powershell
Start-Sleep 15
(Get-ScheduledTask -TaskName $name).State
Get-ScheduledTaskInfo -TaskName $name | Select-Object LastRunTime, LastTaskResult
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like '*Amicable cooldown.py*' } |
    Select-Object CreationDate, CommandLine
$started
Get-Content -LiteralPath $log -Tail 6
```

Require `Running`, one new process with the intended script path, and a fresh `Core/memory C` line after the start with two numeric temperatures. Reject sensor, power or BOINC errors. If the task returned to `Ready`, check the path and try starting it once more. If any check fails, leave GPU work suspended and roll back.

Keep GPU work suspended through the first real sign-in test. Repeat the checks using that sign-in time. The BOINC Startup shortcut runs independently. Do not enable unattended GPU work if the monitor can be unavailable at startup. Once verified, restore the recorded mode with `& $cmd --set_gpu_mode auto` and confirm it with `& $cmd --get_cc_status`. Check for a new temperature line within five minutes.

### Roll back

With GPU work still suspended, use the saved XML from before the switch. If PowerShell has closed, rerun the first block, set `$backup` to the saved file and confirm GPU suspension again. Skip the two task stop commands if registration failed and the task no longer exists.

```powershell
$original = Get-Content -Raw -LiteralPath $backup
Disable-ScheduledTask -TaskName $name
Stop-ScheduledTask -TaskName $name
Start-Sleep 5
Register-ScheduledTask -TaskName $name -Xml $original -Force
$started = Get-Date
Start-ScheduledTask -TaskName $name
```

Repeat the restart checks with the original Windows path before restoring GPU work. Without a working backup, keep the GPU suspended.

### Update the monitor or settings

The running process loads the script at startup. To pick up a reviewed change, suspend GPU work, restart the task and verify it as above. Keep the last working version available for rollback.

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
