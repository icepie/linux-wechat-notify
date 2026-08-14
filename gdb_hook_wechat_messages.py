"""GDB breakpoint hook for incoming Linux WeChat messages."""

import datetime
import gdb
import json
import os
import pwd
import re
import shutil
import subprocess
import sys


SCRIPT_DIR = os.environ.get("WECHAT_NOTIFY_ROOT", os.getcwd())
if SCRIPT_DIR and SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from wechat_notify import format_notification


WECHAT_PATH_HINT = os.environ.get("WECHAT_PATH_HINT", "/opt/wechat/wechat")
BP_RVA = int(os.environ.get("WECHAT_BP_RVA", "0x4a696ab"), 0)
NOTIFY_ICON = os.environ.get("WECHAT_NOTIFY_ICON", "wechat")
_seen = set()


def target_session():
    pid = gdb.selected_inferior().pid
    uid = os.stat("/proc/%d" % pid).st_uid
    account = pwd.getpwuid(uid)
    environ = {}
    try:
        with open("/proc/%d/environ" % pid, "rb") as handle:
            for item in handle.read().split(b"\0"):
                if b"=" in item:
                    key, value = item.split(b"=", 1)
                    environ[key.decode("utf-8", "replace")] = value.decode(
                        "utf-8", "replace"
                    )
    except OSError:
        pass

    runtime_dir = environ.get("XDG_RUNTIME_DIR", "/run/user/%d" % uid)
    session_env = {
        "DISPLAY": environ.get("DISPLAY", ":0"),
        "XDG_RUNTIME_DIR": runtime_dir,
        "DBUS_SESSION_BUS_ADDRESS": environ.get(
            "DBUS_SESSION_BUS_ADDRESS", "unix:path=%s/bus" % runtime_dir
        ),
    }
    if environ.get("WAYLAND_DISPLAY"):
        session_env["WAYLAND_DISPLAY"] = environ["WAYLAND_DISPLAY"]
    return pid, uid, account, environ, session_env


TARGET_PID, TARGET_UID, TARGET_ACCOUNT, TARGET_ENVIRON, SESSION_ENV = target_session()


def default_log_path():
    state_home = TARGET_ENVIRON.get(
        "XDG_STATE_HOME", os.path.join(TARGET_ACCOUNT.pw_dir, ".local", "state")
    )
    return os.path.join(state_home, "linux-wechat-notify", "messages.jsonl")


LOG_PATH = os.environ.get("WECHAT_MESSAGE_LOG", default_log_path())
if LOG_PATH.lower() in ("off", "none", "-"):
    LOG_PATH = None


def emit(record):
    record["timestamp"] = datetime.datetime.now().astimezone().isoformat()
    line = json.dumps(record, ensure_ascii=False)
    if LOG_PATH:
        os.makedirs(os.path.dirname(os.path.abspath(LOG_PATH)), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()
        if os.geteuid() == 0:
            os.chown(LOG_PATH, TARGET_UID, TARGET_ACCOUNT.pw_gid)
    print("===WECHAT_MSG=== " + line, flush=True)


def detect_wechat_base():
    out = gdb.execute("info proc mappings", to_string=True)
    for line in out.splitlines():
        match = re.match(
            r"\s*(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s+"
            r"(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s+"
            r"([rwxps-]+)\s+(.+)",
            line,
        )
        if not match:
            continue
        path = match.group(6).strip()
        if WECHAT_PATH_HINT in path or path.endswith("/wechat"):
            return int(match.group(1), 16)
    raise gdb.GdbError("failed to find the WeChat executable mapping")


def read_memory(address, length):
    return gdb.selected_inferior().read_memory(address, length).tobytes()


def read_u8(address):
    return int.from_bytes(read_memory(address, 1), "little")


def read_u32(address):
    return int.from_bytes(read_memory(address, 4), "little")


def read_u64(address):
    return int.from_bytes(read_memory(address, 8), "little")


def read_ptr(address):
    return read_u64(address)


def read_cstr(address, max_len=4096):
    if not address:
        return None
    output = bytearray()
    for offset in range(0, max_len, 128):
        data = read_memory(address + offset, min(128, max_len - offset))
        end = data.find(b"\x00")
        if end >= 0:
            output.extend(data[:end])
            return output.decode("utf-8", "replace")
        output.extend(data)
    return output.decode("utf-8", "replace")


def decode_wx_string(obj):
    if not obj:
        return None
    tag = read_u8(obj)
    if tag & 1:
        return read_cstr(read_ptr(obj + 0x10))
    return read_cstr(obj + 1)


def decode_indirect_string(wrapper_offset, msg):
    wrapper = read_ptr(msg + wrapper_offset)
    obj = read_ptr(wrapper + 0x08) if wrapper else 0
    return wrapper, obj, decode_wx_string(obj) if obj else None


def parse_message(msg):
    src_wrap_a, src_obj_a, sender = decode_indirect_string(0x08, msg)
    src_wrap_b, src_obj_b, talker = decode_indirect_string(0x18, msg)
    holder = read_ptr(msg + 0x20)
    inner = read_ptr(holder + 0x08) if holder else 0
    content = decode_wx_string(inner) if inner else None
    return {
        "msg": "0x%x" % msg,
        "type": read_u32(msg + 0x14),
        "svrid": "0x%x" % read_u64(msg + 0x50),
        "sender": sender,
        "talker": talker,
        "content": content,
        "src_wrap_a": "0x%x" % src_wrap_a,
        "src_wrap_b": "0x%x" % src_wrap_b,
        "src_obj_a": "0x%x" % src_obj_a,
        "src_obj_b": "0x%x" % src_obj_b,
        "holder": "0x%x" % holder,
        "inner": "0x%x" % inner,
    }


def desktop_notify(title, body):
    if not body:
        return
    notify_send = shutil.which("notify-send") or "/usr/bin/notify-send"
    notify_command = [
        notify_send,
        "--app-name=WeChat",
        "--icon=%s" % NOTIFY_ICON,
        "--",
        title,
        body,
    ]
    if os.geteuid() == TARGET_UID:
        env = os.environ.copy()
        env.update(SESSION_ENV)
        command = notify_command
    else:
        runuser = shutil.which("runuser") or "/usr/sbin/runuser"
        env_command = shutil.which("env") or "/usr/bin/env"
        assignments = ["%s=%s" % item for item in SESSION_ENV.items()]
        command = [
            runuser,
            "-u",
            TARGET_ACCOUNT.pw_name,
            "--",
            env_command,
        ] + assignments + notify_command
        env = None
    subprocess.Popen(
        command,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


class WechatMessageBreakpoint(gdb.Breakpoint):
    def stop(self):
        try:
            msg = int(gdb.parse_and_eval("$rsi"))
            record = parse_message(msg)
            key = record["svrid"]
            if key not in _seen:
                _seen.add(key)
                notify_title, notify_body = format_notification(record)
                record["notify_title"] = notify_title
                record["notify_body"] = notify_body
                emit(record)
                desktop_notify(notify_title, notify_body)
        except Exception as error:
            emit({"error": str(error)})
        return False


base = detect_wechat_base()
address = base + BP_RVA
WechatMessageBreakpoint("*0x%x" % address, internal=False)
print("[wechat-msg] pid=%d" % TARGET_PID, flush=True)
print("[wechat-msg] base=0x%x" % base, flush=True)
print("[wechat-msg] breakpoint_rva=0x%x" % BP_RVA, flush=True)
print("[wechat-msg] breakpoint=0x%x" % address, flush=True)
print("[wechat-msg] log=" + (LOG_PATH or "disabled"), flush=True)
