"""Temperature guard and BOINC power limit for the Intel Arc A750."""

from concurrent.futures import Future
import ctypes as ct
from ctypes import byref, c_uint32, c_void_p
import inspect
from logging.handlers import RotatingFileHandler
import logging
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import time

PROJECT = "https://sech.me/boinc/Amicable/"
REPO_TIMEOUT = 10
POLL_SECONDS = 5
STOP_C = 85
RESTART_C = 75
# The A750's memory sensor can freeze at its last load reading while the card
# idles. Touching GPU memory makes it report a fresh value.
REFRESH_AFTER_SECONDS = 360
REFRESH_RETRY_SECONDS = 300
REFRESH_CORE_C = 60
# Lower power limit while BOINC may use the GPU, stock limit the rest of the
# time. Changing the limit needs administrator rights.
BOINC_LIMIT_MW = 125_000
STOCK_LIMIT_MW = 190_000


def check(result):
    if result:
        raise OSError(f"Intel Level Zero error {result & 0xffffffff:#x}")


def handles(enumerate_fn, *args):
    count = c_uint32()
    check(enumerate_fn(*args, byref(count), None))
    if not count.value:
        return []
    values = (c_void_p * count.value)()
    check(enumerate_fn(*args, byref(count), values))
    return [c_void_p(value) for value in values if value]


def properties(getter, handle, kind):
    # Zero pNext and reserve space for the entire native properties structure.
    buf = ct.create_string_buffer(2048)
    c_uint32.from_buffer(buf).value = kind
    check(getter(handle, buf))
    return buf


class Arc:
    def __init__(self):
        os.environ["ZES_ENABLE_SYSMAN"] = "1"
        self.api = api = ct.WinDLL(r"C:\Windows\System32\ze_loader.dll")
        check(api.zeInit(1))
        cards = []
        for driver in handles(api.zeDriverGet):
            for device in handles(api.zeDeviceGet, driver):
                info = properties(api.zeDeviceGetProperties, device, 3)
                if struct.unpack_from("II", info, 20) == (0x8086, 0x56A1):
                    cards.append(device)
        if len(cards) != 1:
            raise OSError("Expected exactly one Intel Arc A750")
        self.sensors = {}
        for sensor in handles(api.zesDeviceEnumTemperatureSensors, cards[0]):
            info = properties(api.zesTemperatureGetProperties, sensor, 0x14)
            kind = c_uint32.from_buffer(info, 16).value
            self.sensors[kind] = sensor
        self.power = handles(api.zesDeviceEnumPowerDomains, cards[0])

    def read(self):
        readings = []
        for kind in (1, 2):  # Level Zero GPU and local memory sensors
            value = ct.c_double()
            if kind not in self.sensors:
                raise OSError(f"Missing temperature sensor {kind}")
            check(self.api.zesTemperatureGetState(self.sensors[kind], byref(value)))
            if not math.isfinite(value.value) or not 0 < value.value <= 150:
                raise OSError(f"Invalid temperature sensor {kind}")
            readings.append(value.value)
        return tuple(readings)

    def power_limit(self, milliwatts=None):
        """Return the sustained power limit, after changing it if asked."""
        if len(self.power) != 1:
            raise OSError("Expected exactly one Intel Arc A750 power domain")
        # zes_power_sustained_limit_t: enabled, power (offset 4), interval
        limit = ct.create_string_buffer(64)
        check(self.api.zesPowerGetLimits(self.power[0], limit, None, None))
        if milliwatts is not None:
            struct.pack_into("i", limit, 4, milliwatts)
            check(self.api.zesPowerSetLimits(self.power[0], limit, None, None))
            check(self.api.zesPowerGetLimits(self.power[0], limit, None, None))
        return struct.unpack_from("i", limit, 4)[0]


def refresh_memory_reading(rounds=4, size=32 * 1024 * 1024):
    """Copy a small buffer to and from the A750's memory through OpenCL."""
    cl = ct.WinDLL(r"C:\Windows\System32\OpenCL.dll")

    def ok(result):
        if result:
            raise OSError(f"OpenCL error {result}")

    def members(fn, *args):
        count = c_uint32()
        if fn(*args, 0, None, byref(count)) or not count.value:
            return []
        values = (c_void_p * count.value)()
        ok(fn(*args, count, values, None))
        return [c_void_p(value) for value in values if value]

    def name(device):
        buf = ct.create_string_buffer(1024)
        ok(cl.clGetDeviceInfo(device, 0x102B, ct.c_size_t(len(buf)), buf, None))
        return buf.value.decode(errors="replace")

    def make(fn, *args):
        fn.restype = c_void_p
        error = ct.c_int()
        handle = fn(*args, byref(error))
        ok(error.value)
        return c_void_p(handle)

    gpu = ct.c_uint64(4)  # CL_DEVICE_TYPE_GPU
    devices = [device for platform in members(cl.clGetPlatformIDs)
               for device in members(cl.clGetDeviceIDs, platform, gpu)
               if "A750" in name(device)]
    if len(devices) != 1:
        raise OSError("Expected exactly one Intel Arc A750 OpenCL device")
    device = devices[0]
    context = make(cl.clCreateContext, None, 1, byref(device), None, None)
    queue = buffer = None
    try:
        queue = make(cl.clCreateCommandQueue, context, device, ct.c_uint64(0))
        length = ct.c_size_t(size)
        buffer = make(cl.clCreateBuffer, context, ct.c_uint64(1), length, None)
        data = ct.create_string_buffer(b"\xa5" * size)
        for _ in range(rounds):
            ok(cl.clEnqueueWriteBuffer(queue, buffer, 1, ct.c_size_t(0), length,
                                       data, 0, None, None))
            ok(cl.clEnqueueReadBuffer(queue, buffer, 1, ct.c_size_t(0), length,
                                      data, 0, None, None))
        ok(cl.clFinish(queue))
    finally:
        if buffer:
            cl.clReleaseMemObject(buffer)
        if queue:
            cl.clReleaseCommandQueue(queue)
        cl.clReleaseContext(context)


def trial_root():
    local = Path(os.environ["LOCALAPPDATA"])
    if not local.is_absolute():
        raise ValueError("LOCALAPPDATA must be an absolute path")
    return local / "EinsteinTrial"


def boinc(*args):
    root = trial_root()
    return subprocess.run(
        [root / "bin" / "boinccmd.exe", *args],
        cwd=root / "data", creationflags=subprocess.CREATE_NO_WINDOW,
        capture_output=True, timeout=5, check=True,
    ).stdout.decode("utf-8", errors="replace")


def suspended():
    target = False
    for line in boinc("--get_project_status").splitlines():
        label, _, value = line.strip().partition(": ")
        if label == "master URL":
            target = value == PROJECT
        if target and label == "suspended via GUI" and value in ("yes", "no"):
            return value == "yes"
    raise RuntimeError("Could not confirm Amicable project status")


def boinc_may_use_gpu():
    """Return None when BOINC cannot confirm both CPU and GPU status."""
    # A full stop, such as "computer is in use", shows only under CPU status.
    # GPU status then still says "not suspended".
    try:
        lines = [line.strip() for line in boinc("--get_cc_status").splitlines()]
        states = [lines[lines.index(name) + 1] for name in ("CPU status", "GPU status")]
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None
    if any(s != "not suspended" and not s.startswith("suspended: ") for s in states):
        return None
    return all(s == "not suspended" for s in states)


def match_power_limit(arc):
    current = arc.power_limit()
    allowed = boinc_may_use_gpu()
    if allowed:
        target = BOINC_LIMIT_MW
    elif current == BOINC_LIMIT_MW:
        target = STOCK_LIMIT_MW
    else:
        return allowed is not None  # Leave any user-set limit alone.
    if current != target:
        confirmed = arc.power_limit(target)
        if confirmed != target:
            raise OSError(f"Power limit stayed at {confirmed} mW")
        logging.info("Power limit %d W -> %d W", current // 1000, target // 1000)
    return allowed is not None


def action(temps, paused, owned):
    if not paused and (temps is None or max(temps) >= STOP_C):
        return "suspend"
    if paused and owned and temps is not None and max(temps) < RESTART_C:
        return "resume"
    return None


def reconcile(temps):
    paused = suspended()
    marker = trial_root() / "Amicable cooldown.paused"
    owned = marker.exists()
    if owned and not paused:
        marker.unlink(missing_ok=True)
        owned = False
    operation = action(temps, paused, owned)
    if operation:
        boinc("--project", PROJECT, operation)
        owned = operation == "suspend"
        if owned:
            marker.touch()
        else:
            marker.unlink(missing_ok=True)
        paused = suspended()
        if paused != owned:
            raise RuntimeError(f"Amicable did not confirm {operation}")
        logging.info("Amicable %s confirmed, core/memory C %s", operation, temps)
    return paused, owned


def save_fallback(path, source):
    """Keep the previous local monitor until the new copy is durable."""
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            temp = Path(file.name)
            if file.write(source) != len(source):
                raise OSError("Incomplete fallback write")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
        temp = None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def start(repo, fallback):
    # Only the caller can activate the WSL copy. A late read has no effect.
    result = Future()

    def read_repo():
        try:
            result.set_result(repo.read_bytes())
        except Exception as exc:
            result.set_exception(exc)

    try:
        threading.Thread(target=read_repo, daemon=True).start()
        source = result.result(timeout=REPO_TIMEOUT)
        # A partial save can still define main but omit the Windows entry point.
        if not source.rstrip().endswith(b"\n# End of monitor"):
            raise ValueError("Incomplete monitor script")
        # Execute the trusted snapshot without running its command-line entry
        # point or letting traceback formatting reopen the network path.
        namespace = {"__name__": "amicable_cooldown", "__file__": str(repo)}
        exec(compile(source, "<WSL monitor>", "exec"), namespace)
        run = namespace["main"]
        inspect.signature(run).bind(on_ready=None)
    except (Exception, SystemExit):
        return main()

    def refresh_fallback():
        try:
            save_fallback(fallback, source)
            logging.info("Updated Windows fallback")
        except OSError as exc:
            logging.error("Could not update local fallback: %s", exc)

    return run(on_ready=refresh_fallback)


def main(once=False, on_ready=None):
    # Do not race an already running scheduled instance.
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = c_void_p
    lock = kernel.CreateMutexW(None, False, r"Local\Amicable cooldown")
    if not lock:
        raise ct.WinError(ct.get_last_error())
    if ct.get_last_error() == 183:
        return 2

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s",
        handlers=[RotatingFileHandler(
            trial_root() / "Amicable cooldown.log", maxBytes=262144,
            backupCount=1, encoding="utf-8")],
    )
    if on_ready is not None:
        logging.info("Using WSL monitor")
    elif "--repo" in sys.argv:
        logging.info("Using local fallback")
    arc = None
    paused = owned = False
    previous_error = previous_power_error = None
    next_check = next_log = next_refresh = 0
    paused_since = None
    while True:
        now = time.monotonic()
        try:
            if arc is None:
                arc = Arc()
            temps = arc.read()
        except Exception as exc:
            arc = temps = None
            if previous_error != str(exc):
                logging.error("Sensor unavailable, requesting suspension: %s", exc)
            previous_error = str(exc)
        else:
            if previous_error is not None:
                logging.info("Sensors recovered")
                previous_error = None

        power_verified = False
        if arc is not None:
            try:
                power_verified = match_power_limit(arc)
                previous_power_error = None
            except Exception as exc:
                if previous_power_error != str(exc):
                    logging.error("Power limit not changed: %s", exc)
                previous_power_error = str(exc)

        # Read sensors every poll. Query BOINC on transitions and periodically
        # to catch manual changes and client restarts.
        if now >= next_check or action(temps, paused, owned):
            try:
                paused, owned = reconcile(temps)
            except Exception as exc:
                if now >= next_log or next_check:
                    logging.error("Retrying BOINC: %s", exc)
                    next_log = now + 60
                next_check = 0
                if once:
                    return 1
            else:
                if not next_check or now >= next_log:
                    logging.info("Core/memory C %s, Amicable paused=%s owned=%s",
                                 temps, paused, owned)
                    next_log = now + 300
                next_check = now + 30
                if power_verified and on_ready is not None:
                    on_ready()
                    on_ready = None

        # Refresh a memory reading that stays hot after the core has cooled.
        if not owned:
            paused_since = None
        elif paused_since is None:
            paused_since = now
        if (owned and temps is not None and now >= next_refresh
                and now - paused_since >= REFRESH_AFTER_SECONDS
                and temps[0] < REFRESH_CORE_C and temps[1] >= RESTART_C):
            next_refresh = now + REFRESH_RETRY_SECONDS
            try:
                refresh_memory_reading()
                logging.info("Memory reading refreshed, core/memory C %s -> %s",
                             temps, arc.read())
            except Exception as exc:
                logging.error("Memory reading refresh failed: %s", exc)
        if once:
            return int(temps is None)
        time.sleep(max(0.1, POLL_SECONDS - (time.monotonic() - now)))


if __name__ == "__main__":
    if "--once" in sys.argv:
        sys.exit(main(once=True))
    if len(sys.argv) == 3 and sys.argv[1] == "--repo":
        sys.exit(start(Path(sys.argv[2]), Path(__file__)))
    sys.exit(main())

# End of monitor
