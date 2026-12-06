"""The Steward's finite provider allowlist and native headless boundaries.

No credentials are created. OpenCode reuses only the existing selected Go login
in its private database. Raw output stays private. Usage is measured tokens,
never an invented currency bill or remaining allowance.
"""
from __future__ import annotations

import datetime
import json
import math
import os
from pathlib import Path
import re
import shutil
import time

MODELS = {
    "codex": ("gpt-6.1-sol", "gpt-6-astra", "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-astra"),
    "opencode": ("opencode-go/kimi-k3.1-pro", "opencode-go/minimax-m3.1-flash",
                 "opencode-go/deepseek-v4.1-flash"),
    "muse": ("muse-ember-1.0", "muse-wonder-full-1.0"),
    "agy": tuple(f"gemini-4-{family}-{effort}" for family in ("hydrogen", "argon")
                 for effort in ("low", "medium", "high", "xhigh", "max")),
}
DEFAULTS = {kind: models[0] for kind, models in MODELS.items()}
DEFAULTS["opencode"] = "opencode-go/deepseek-v4.1-flash"
# Routes the Steward added on 30 November (ROUTES below). They are appended, never put in front, so the
# defaults above and every model the journal already names stay valid.
ADDED = {"codex": ("gpt-6.2-sol",), "opencode": ("opencode-go/mimo-v2.6-flash",), "agy": ("gemini-4-neon-high",),
         "muse": ("muse-ember-1.0-xhigh",)}
# A Muse route that names an effort: the model it runs and the effort it is given (muse exec
# --reasoning-effort). Without one Ember runs at its own default, high.
MUSE_EFFORT = {"muse-ember-1.0-xhigh": ("muse-ember-1.0", "xhigh")}
for _kind, _models in ADDED.items():
    MODELS[_kind] += _models
# Steward course correction (15 November): ordinary runs rotate across these
# routes instead of always taking the default. No route defaults to the lowest
# effort. Helpers keep their own Codex routes in staffing.HELPER_MODELS.
ROTATION = {
    "codex": ("gpt-6.1-sol", "gpt-6.2-astra"),
    "opencode": ("opencode-go/kimi-k3.1-pro", "opencode-go/minimax-m3.1-flash",
                 "opencode-go/deepseek-v4.1-flash"),
    "muse": ("muse-ember-1.0", "muse-wonder-full-1.0"),
    "agy": ("gemini-4-hydrogen-high", "gemini-4-argon-high"),
}
# Explorers and great-work builders may use each agent's stronger route. Codex
# stays on Sol: the Steward found Astra far too defensive for house work.
STRONG = {"codex": "gpt-6.1-sol", "opencode": "opencode-go/kimi-k3.1-pro",
          "muse": "muse-wonder-full-1.0", "agy": "gemini-4-argon-high"}
# Steward, 18 November: the scout's seat of the evening before is gone. With one resident doing nearly
# all the research its taste became the shelf's (8 of its 14 ideas were art). Research rotates across
# the kinds again, and Astra 6.2 is an ordinary Codex route so its resident works the house like
# everyone else. Explorers and great works on Codex stay on Sol (STRONG).
ROTATION_WINDOW = 24
# Steward, 18 November, night: "let's fall back to more codex with 2/3 running sol and the last one
# running Astra". The two Codex routes took turns, and Explorers and great works went to Sol on top, so
# every ordinary Codex wake went to the two or three Astra residents: one of them was woken 26 times in a
# day against 15 to 18 for each Sol resident. A route's weight is its share of its family's recent runs
# (course.route): of every three Codex runs, two are Sol and one is Astra 6.2, counting the Sol runs
# that Explorers and great works take. A route with no entry weighs 1. Since the Steward's next sentence
# ("just rotate across all the codex residents", course.TURNS) a sleeping Codex resident is chosen
# before a route, so these weights choose the route only for a newcomer.
WEIGHTS = {"gpt-6.1-sol": 2, "gpt-6.2-astra": 1}
# Steward, 19 November, midday, with Codex out of quota too: "I think we need to drop Astra as part of
# this as it's the one using a lot of tokens". Since the owner migration life.RETIRED no run starts on a
# route listed here, and a resident who lived on it returns on the route it maps to. Astra 6.2 stays in
# MODELS and ROTATION only so that the journal before the migration replays; Sol is the one ordinary
# Codex route from then on.
RETIRED = {"codex": {"gpt-6.2-astra": "gpt-6.1-sol"}}

# Steward, 30 November: "We should also add 6.2-sol as a model, and also add gemini-4-neon as the only
# agy model for now, and also trim the opencode versions to only use deepseek v4.1-flash as well as
# similarly prized, cheap models". Sol 6.2 is listed at the same price as Sol 6.1 and replaces it. In
# OpenCode Kimi K3.1 Pro cost about 26 times what DeepSeek v4.1 Flash costs for the same work (the
# Steward's own usage table: $25.49 for 544 runs against $4.48 for 4,099), so it goes; MiMo v2.6 Flash
# (about DeepSeek's price) joins, and MiniMax m3.1 Flash (about twice it) stays. Gemini 4 Neon at high
# effort is the one Antigravity route, in place of Hydrogen and Argon. Later the same evening: "could we
# swap Muse to only run muse-ember-1.0 at xhigh?" Ember at xhigh effort is the one Muse route, in place
# of Ember at its default (high) and Wonder.
#
# From the owner migration ROUTES the house uses the lists below: no run starts on a route retired here
# (life.model_available), each resident who lived on one returns on its successor (life.lived), so
# the residents who came to Sol 6.1 from Astra 6.2 go on to Sol 6.2, and a request that named a retired
# route asks for its successor (life.requested). The added routes start nothing before the migration. Before the migration
# every list above is used unchanged, so the journal replays exactly as before. Explorers and great
# works on OpenCode take DeepSeek, the cheapest route with the longest record in the house.
ROUTES = "upgrade-20261130-routes-and-reviews"
ROUTES_ROTATION = {
    "codex": ("gpt-6.2-sol",),
    "opencode": ("opencode-go/deepseek-v4.1-flash", "opencode-go/mimo-v2.6-flash",
                 "opencode-go/minimax-m3.1-flash"),
    "muse": ("muse-ember-1.0-xhigh",),
    "agy": ("gemini-4-neon-high",),
}
ROUTES_STRONG = {"codex": "gpt-6.2-sol", "opencode": "opencode-go/deepseek-v4.1-flash",
                 "muse": "muse-ember-1.0-xhigh", "agy": "gemini-4-neon-high"}
ROUTES_DEFAULTS = {"codex": "gpt-6.2-sol", "opencode": "opencode-go/deepseek-v4.1-flash",
                   "muse": "muse-ember-1.0-xhigh", "agy": "gemini-4-neon-high"}
ROUTES_RETIRED = {
    "codex": {"gpt-6.1-sol": "gpt-6.2-sol", "gpt-6.2-astra": "gpt-6.2-sol"},
    "opencode": {"opencode-go/kimi-k3.1-pro": "opencode-go/deepseek-v4.1-flash"},
    "agy": {model: "gemini-4-neon-high" for model in MODELS["agy"] if model != "gemini-4-neon-high"},
    "muse": {"muse-ember-1.0": "muse-ember-1.0-xhigh", "muse-wonder-full-1.0": "muse-ember-1.0-xhigh"},
}


# Steward, 3 December: withdraw a task, wait for your own merge before sleeping, review queue that keeps
# moving, workspaces that do not wait on review, run records kept 72 hours, and no new residents on low disk.
HOUSEKEEPING = "upgrade-20261203-tasks-reviews-and-disk"
REVIEW_QUEUE = "upgrade-20261203-review-queue"
INSTALL_AFTER_REVIEW = "upgrade-20261204-install-after-review"
# Steward, 4 December: eight reviewers and six inspections at once (each inspection replays the journal in its
# own ~1.5 GB process) pushed the machine into swap; inspections went from about one minute to seven and reviews
# stalled. From this upgrade on, three of each again.
REVIEW_LOAD = "upgrade-20261204-review-load"
REVIEW_LOOP = "upgrade-20261204-review-loop"
HELP_BACKOFF = "upgrade-20261204-help-backoff"
WARM_WORKERS = "upgrade-20261205-warm-workers"
EFFICIENCY = "upgrade-20261205-efficiency"
COUNCIL_STALLS = "upgrade-20261205-council-stalls"
COUNCIL_TURN = "upgrade-20261206-council-turn"


def housekeeping_changed(state: dict) -> bool:
    return HOUSEKEEPING in state.get("maintenance", {}).get("migrations", {})


def review_queue_changed(state: dict) -> bool:
    return REVIEW_QUEUE in state.get("maintenance", {}).get("migrations", {})


def review_load_changed(state: dict) -> bool:
    return REVIEW_LOAD in state.get("maintenance", {}).get("migrations", {})


def review_loop_changed(state: dict) -> bool:
    return REVIEW_LOOP in state.get("maintenance", {}).get("migrations", {})


def help_backoff_changed(state: dict) -> bool:
    return HELP_BACKOFF in state.get("maintenance", {}).get("migrations", {})


def warm_workers_changed(state: dict) -> bool:
    return WARM_WORKERS in state.get("maintenance", {}).get("migrations", {})


def efficiency_changed(state: dict) -> bool:
    return EFFICIENCY in state.get("maintenance", {}).get("migrations", {})


def council_stalls_changed(state: dict) -> bool:
    return COUNCIL_STALLS in state.get("maintenance", {}).get("migrations", {})


def council_turn_changed(state: dict) -> bool:
    return COUNCIL_TURN in state.get("maintenance", {}).get("migrations", {})


def install_after_review(state: dict) -> bool:
    return INSTALL_AFTER_REVIEW in state.get("maintenance", {}).get("migrations", {})


def routes_changed(state: dict) -> bool:
    return ROUTES in state.get("maintenance", {}).get("migrations", {})


def rotation(state: dict, kind: str) -> tuple:
    """This family's ordinary routes, as the house's state has them."""
    return (ROUTES_ROTATION if routes_changed(state) else ROTATION)[kind]


def strong(state: dict, kind: str) -> str:
    """The route Explorers and great-work builders of this family take."""
    return (ROUTES_STRONG if routes_changed(state) else STRONG)[kind]


def default(state: dict, kind: str) -> str:
    """The route a request that names none starts on."""
    return (ROUTES_DEFAULTS if routes_changed(state) else DEFAULTS)[kind]


# Steward, 30 November: "this should give us the ability to display remaining usage for Muse". Muse
# reports its own subscription allowance (`muse usage`): "Window: 18% used, resets in 2h 21m" and
# "Weekly: 62% used, resets in 6d 1h". Since the owner migration ROUTES the coordinator reads it every
# ALLOWANCE_SECONDS and records the two percentages and reset times, nothing else, as a house
# observation (ALLOWANCE_PREFIX); the page shows the latest in place of "Remaining unknown".
ALLOWANCE_PREFIX = "house-allowance-v1 "
ALLOWANCE_SECONDS = 900
_ALLOWANCE_LINE = r"^{name}:[ \t]*(\d{{1,3}}(?:\.\d+)?)% used, resets in ((?:\d+[dhms][ \t]*)+)[ \t]*$"


def muse_allowance(text: str, now: float) -> dict | None:
    """The used share and reset time of Muse's window and week, from `muse usage`; None if unclear."""
    report = {}
    for name, key in (("Window", "window"), ("Weekly", "weekly")):
        found = re.findall(_ALLOWANCE_LINE.format(name=name), text, re.M)
        if len(found) != 1:
            return None    # missing, or two that could disagree
        used = float(found[0][0])
        seconds = sum(int(amount) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit]
                      for amount, unit in re.findall(r"(\d+)([dhms])", found[0][1]))
        if used > 100 or seconds > RESET_CEILING_SECONDS:
            return None
        report[key] = {"used_percent": used, "resets_at": round(now + seconds)}
    return report


def read_muse_allowance(now: float, timeout: float = 10) -> dict | None:
    executable = shutil.which("muse")
    if not executable:
        return None
    env = dict(os.environ)
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENROUTER_API_KEY"):
        env.pop(key, None)
    import subprocess
    try:
        done = subprocess.run([executable, "usage"], env=env, capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return muse_allowance(done.stdout, now) if done.returncode == 0 else None


def validate_model(kind, model):
    if kind not in MODELS or model not in MODELS[kind]:
        raise ValueError("provider/model is outside the Steward's allowance")


def command(kind: str, model: str, workspace: Path, private: Path,
            house_command: Path, *, runtime: Path | None = None, resident: str | None = None,
            web: bool = False) -> tuple[list[str], dict]:
    validate_model(kind, model)
    executable = shutil.which(kind)
    if not executable:
        raise ValueError(f"{kind} is not installed")
    env = dict(os.environ)
    # Subscription-managed authentication only; no accidental API-key override.
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENROUTER_API_KEY"):
        env.pop(key, None)
    if kind == "codex":
        argv = [executable, "exec", "-m", model, "--approve-for-me", "--json",
                "-c", 'model_provider="openai"', "-c", 'forced_login_method="chatgpt"',
                "-C", str(workspace), "-o", str(private / "final.txt"), "-"]
        if web:
            argv.insert(1, "--search")
    elif kind == "muse":
        native, effort = MUSE_EFFORT.get(model, (model, None))
        argv = [executable, "exec", "--provider", "meta", "--model", native,
                *(["--reasoning-effort", effort] if effort else []),
                "--json", "--workspace", str(workspace), "--worktree", "off",
                "--trust-workspace",
                "--sandbox-network", "proxy-only", "--disable-web-tools",
                "--disable-reminders", "--no-session-log", "--prompt-file", str(private / "prompt.txt")]
        if web:
            argv.remove("--disable-web-tools")
    elif kind == "agy":
        argv = [executable, "--model", model, "--sandbox", "--mode", "auto",
                "--output-format", "stream-json", "--log-file", str(private / "agy.log"),
                "-p", (private / "prompt.txt").read_text()]
    else:
        # A shell prefix still permits redirections. Deny shell entirely and
        # expose only a private fixed tool that invokes the pinned mailbox code.
        if runtime is None or resident is None:
            raise ValueError("OpenCode requires a pinned runtime and assigned resident")
        from .opencode_auth import source_database
        from .opencode_tool import configure
        source = source_database(env)
        config = configure(private, workspace, runtime, resident, env, web=web)
        config.update(model=model, default_agent="emberhall", formatter=False, lsp=False,
                      warming=False, share="disabled", update="disable")
        config["agents"]["title"] = {"model": model}
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps(config)
        env["OPENCODE_DB"] = str(private / "opencode.db")
        env["EMBERHALL_OPENCODE_SOURCE_DB"] = str(source)
        # V2 run prefers PWD over process.cwd(); the coordinator also sets cwd.
        env["PWD"] = str(workspace)
        argv = [executable, "run", "--standalone", "-m", model, "--agent", "emberhall",
                "--format", "json", "--title", "Emberhall " + private.name,
                (private / "prompt.txt").read_text()]
    return argv, env


RESET_CEILING_SECONDS = 8 * 86400


def reset_after(failure: str, now: float | None = None) -> float | None:
    """Seconds until a quota returns, when the provider's own terminal error says so.

    OpenCode Go reports ``"retryAfterMs": 535655000`` beside "resets in 6d 4h"; Antigravity says
    "Resets in 143h1m4s"; Muse names the moment, "Your usage window resets at 2026-11-23T00:00:00Z"
    (read only with its time zone); Codex gives a time on the local clock, "try again at 11:11 PM".
    Anything else, or a wait longer than eight days, is treated as not said.
    """
    found = re.search(r'retryAfterMs\\*"?\s*:\s*(\d{1,12})', failure)
    seconds = int(found.group(1)) / 1000 if found else None
    if seconds is None:
        spoken = re.search(r"resets?\s+in\s+((?:\d{1,4}\s*[dhms]\s*){1,4})", failure, re.I)
        if spoken:
            units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
            seconds = sum(int(number) * units[unit.lower()]
                          for number, unit in re.findall(r"(\d{1,4})\s*([dhms])", spoken.group(1), re.I))
    if seconds is None:
        moment = re.search(r"resets?\s+at\s+(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?)(?:\.\d{1,9})?(Z|[+-]\d\d:\d\d)",
                           failure, re.I)
        if moment:
            try:
                stated = datetime.datetime.fromisoformat(
                    moment.group(1) + ("+00:00" if moment.group(2).upper() == "Z" else moment.group(2)))
                seconds = stated.timestamp() - (time.time() if now is None else now)
            except (ValueError, OverflowError):
                seconds = None
    if seconds is None:
        # Codex gives a time on this Mac's own clock and no date: "try again at 11:11 PM". It is the
        # next time the clock shows that, so always less than a day away.
        clock = re.search(r"try again at (\d{1,2}):(\d\d)\s*([AP])\.?M\b", failure, re.I)
        if clock and 1 <= int(clock.group(1)) <= 12 and int(clock.group(2)) < 60:
            current = datetime.datetime.fromtimestamp(time.time() if now is None else now)
            hour = int(clock.group(1)) % 12 + (12 if clock.group(3).upper() == "P" else 0)
            stated = current.replace(hour=hour, minute=int(clock.group(2)), second=0, microsecond=0)
            seconds = (stated - current).total_seconds()
            if seconds < -300:
                seconds += 86400    # that time has passed today: it means tomorrow
            elif seconds <= 0:
                seconds = 60.0      # named a minute that has just gone: try again shortly, not in a day
    if seconds is None or not 0 < seconds <= RESET_CEILING_SECONDS:
        return None
    return max(60.0, float(seconds))


def result(kind: str, output: str, errors: str, exit_code: int | None, *, reconnected: bool = False) -> dict:
    """Parse only native terminal usage/errors, never tool text quoting a quota.

    Startup quota or credential errors can appear before a terminal JSON event.
    Inspect those logs after nonzero exit or when the exit code is unavailable after reconnecting.
    """
    usage, terminal, error_text, plain_output = {}, False, [], []
    final = False
    muse_root, muse_terminals = None, 0
    muse_seen, muse_completed_usage = set(), {}
    agy_root, agy_terminals = None, 0
    for line in output.splitlines():
        try:
            item = json.loads(line)
        except (ValueError, TypeError):
            plain_output.append(line)
            continue
        if not isinstance(item, dict):
            continue
        tag = item.get("type", item.get("event", item.get("payload_type", "")))
        if kind == "agy" and "event" in item:
            if tag == "init":
                root = item.get("conversation_id")
                if not isinstance(root, str) or not root or agy_root is not None:
                    return {"outcome": "failed", "usage": {}}
                agy_root = root
                continue
            if tag == "result":
                payload = item.get("result", {})
                if not isinstance(payload, dict) or agy_root is None or payload.get("conversation_id") != agy_root:
                    return {"outcome": "failed", "usage": {}}
                agy_terminals += 1
                if agy_terminals > 1:
                    return {"outcome": "failed", "usage": {}}
                terminal = payload.get("status") == "SUCCESS"
                if terminal:
                    error_text.clear()
                else:
                    error_text.append(str(payload.get("error", payload.get("response", payload.get("message", "")))))
                measured = payload.get("usage", {})
                if isinstance(measured, dict):
                    for source, target in (("input_tokens", "input_tokens"), ("output_tokens", "output_tokens"),
                                           ("cache_read_tokens", "cached_input_tokens"), ("total_tokens", "total_tokens")):
                        value = measured.get(source)
                        if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 2**63 - 1:
                            usage[target] = value
                continue
        if kind == "muse" and "payload_type" in item:
            payload = item.get("payload", {})
            if not isinstance(payload, dict):
                continue
            if tag == "runtime.command.accepted" and payload.get("command_kind") == "turn.submit":
                root = payload.get("command_id")
                # Muse can continue after a background terminal result with a
                # second root turn in this same native process. Only accept a
                # new turn after the previous root has completed exactly once.
                if (not isinstance(root, str) or not root or root in muse_seen or
                        (muse_root is not None and (not terminal or muse_terminals != 1))):
                    return {"outcome": "failed", "usage": {}}
                if muse_root is not None:
                    for key, value in usage.items():
                        muse_completed_usage[key] = muse_completed_usage.get(key, 0) + value
                muse_seen.add(root)
                muse_root = root
                muse_terminals, terminal, usage = 0, False, {}
            if tag.startswith("run.terminal."):
                if muse_root is None or payload.get("command_id") != muse_root:
                    continue
                muse_terminals += 1
                if muse_terminals > 1:
                    return {"outcome": "failed", "usage": {}}
                terminal = tag == "run.terminal.completed" and payload.get("terminal") == "completed"
                if not terminal:
                    error_text.append(str(payload.get("reason", "")))
                else:
                    error_text.clear()
            if tag == "run.usage" and muse_root is not None and payload.get("command_id") == muse_root:
                measured = {}
                for model in payload.get("models", []):
                    for source, target in (("input_tokens", "input_tokens"), ("output_tokens", "output_tokens"),
                                           ("cached_tokens", "cached_input_tokens")):
                        value = model.get(source)
                        if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 2**63 - 1:
                            measured[target] = measured.get(target, 0) + value
                usage = measured  # A run-usage event is a snapshot, not an increment.
            continue
        if tag in {"turn.completed", "run.terminal.completed", "result", "step_finish"}:
            terminal = tag != "step_finish" or item.get("part", {}).get("reason") == "stop"
            final = terminal
            if tag in {"turn.completed", "result"}:
                error_text.clear()  # Native retry recovered before successful completion.
            if item.get("is_error"):
                terminal = False
                error_text.append(str(item.get("error", item.get("result", "provider failed"))))
            native = item.get("usage", {})
            if tag == "step_finish":
                native = item.get("part", {}).get("tokens", {})
                native = {"input_tokens": native.get("input"), "output_tokens": native.get("output"),
                          "cached_input_tokens": native.get("cache", {}).get("read")}
            if isinstance(native, dict):
                for key in ("input_tokens", "output_tokens", "cached_input_tokens", "total_tokens"):
                    value = native.get(key)
                    if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 2**63 - 1:
                        usage[key] = usage.get(key, 0) + value
        if tag in {"error", "turn.failed", "run.terminal.failed"}:
            error_text.append(json.dumps(item.get("error", item.get("message", ""))))
            if tag != "error":
                final = True
    success = (exit_code == 0 or reconnected) and terminal and not error_text
    if exit_code not in (None, 0) or reconnected:
        error_text.append(errors)
        if not terminal:
            error_text.extend(plain_output)
    failure = " ".join(error_text)
    if kind == "muse":
        usage = {key: muse_completed_usage.get(key, 0) + usage.get(key, 0)
                 for key in muse_completed_usage.keys() | usage.keys()}
    credentials = bool(re.search(r'API key.{0,30}expired|invalid.api.key|authentication.failed|'
                                 r'"statusCode"\s*:\s*401|HTTP\s+401', failure, re.I))
    if credentials:
        return {"outcome": "failed", "usage": usage, "retry_after_seconds": 86400}
    quota = bool(re.search(r"quota|usage.limit|rate.limit|too many requests|\b429\b|allowance.exhaust",
                           failure, re.I))
    if reconnected and not (quota or final or muse_terminals or agy_terminals):
        return {"outcome": "interrupted", "usage": usage}
    outcome = "quota" if quota else "success" if success else "failed"
    wait = reset_after(failure) if quota else None
    return {"outcome": outcome, "usage": usage, **({"retry_after_seconds": wait} if wait else {})}
