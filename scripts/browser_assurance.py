#!/usr/bin/env python3
"""Repeatable real-browser assurance (CRM-BROWSER-001).

  browser_assurance.py run --out DIR [--journey ID]... [--fault NAME]
  browser_assurance.py verify DIR --commit SHA

`run` builds a disposable Compose project (prefix crm-browser-) from this checkout, runs the
journeys inside a runner container on the project's own internal network, writes evidence to
DIR and removes everything it created. It accepts no target address. Host needs Docker with
Compose and the Python standard library only.

HOST SAFETY (WO 3.2 item 5): every Docker command goes through Policy.check() below; it only
admits resources named or labelled with this run's project. Nothing is pruned or removed by
pattern or image; no Docker socket, privileged container, host network, PID or IPC namespace;
the only host paths mounted are the repository (read-only), the run directory and DIR."""

import argparse
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import browser_assurance_core as core  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PREFIX = "crm-browser-"
LABEL = "com.docker.compose.project"
MARKER = ".crm-browser-run"
RUNNER_IMAGE = ("mcr.microsoft.com/playwright/python:v1.65.1-noble@sha256:"
                "ce84a3d75a47e81657d2ec2c0a949e6e0ef790abdc32ce6819220a3df987ff9a")
J1_FAULTS = ("broken-screen", "killed-app")  # these act on a J1 step, so J1 must be selected
FAULTS = ("broken-screen", "wrong-expectation", "killed-app")
APP_URL = "http://crm-app"
PROOF_PATH = "/var/www/html/client/custom/crm-browser-proof.txt"
PROOF_URL = "/client/custom/crm-browser-proof.txt"
RUN_TIMEOUT = 38 * 60
# The names, in the run's secrets, of every value a failure output must not show (CRM-ACC-001B item 17b).
SECRET_KEYS = ("db", "db_root", "admin", "proof")
# Environment of the runner containers: the only -e values admitted.
RUN_ENV_OK = ("HOME=/tmp", "PYTHONDONTWRITEBYTECODE=1", "PYTHONPATH=/tmp/pydeps")
RUN_TMPFS_OK = ("/tmp", "/tmp:exec,size=1g")
# Run subnets: one /24 per run, second octet 200 to 255 of the 10.x private range (see docs/BUILD.md).
SUBNET_TRIES = 64
BRIDGE_ISOLATED = {"com.docker.network.bridge.gateway_mode_ipv4": "isolated"}


class RunError(RuntimeError):
    pass


# --- Docker policy -------------------------------------------------------------------

class Policy:
    """Admits only the Docker commands this runner may issue, for one project."""

    def __init__(self, project, repo, run_dir, out_dir, images):
        self.project, self.repo, self.run_dir, self.out_dir = project, repo, run_dir, out_dir
        self.images = set(images)
        self.mounts_ok = {os.path.realpath(p) for p in (repo, run_dir, out_dir)}

    def own(self, name, sep):
        return isinstance(name, str) and name.startswith(self.project + sep) and re.fullmatch(r"[A-Za-z0-9_.-]+", name)

    def check(self, args):
        args = list(args)
        if not args or any(not isinstance(a, str) for a in args):
            raise RunError("empty or non-text docker command")
        if any("docker.sock" in a for a in args):
            raise RunError("a Docker socket is never mounted")
        verb = args[0]
        label = f"label={LABEL}={self.project}"
        if verb == "compose":
            return self._compose(args)
        if verb == "run":
            return self._run(args)
        if verb == "network" and len(args) == 4 and args[1] == "create" and \
                args[2] == "--label" + "=" + f"{LABEL}={self.project}" and self.own(args[3], "_"):
            return

        if verb == "network" and len(args) == 3 and args[1] == "rm" and self.own(args[2], "_"):
            return
        if verb == "volume" and len(args) == 3 and args[1] == "rm" and self.own(args[2], "_"):
            return
        if verb == "rm" and len(args) == 3 and args[1] == "-f" and self.own(args[2], "-"):
            return
        if verb in ("ps", "network", "volume") and ("--filter", label) == tuple(args[-2:]) and \
                args[1:-2] in (["-a", "-q"], ["ls", "-q"]):
            return
        if verb == "image" and len(args) == 5 and args[1:3] == ["inspect", "--format"] and args[4] in self.images:
            return
        raise RunError(f"docker command refused by policy: {' '.join(args[:3])}")

    def _compose(self, args):
        if len(args) < 6:
            raise RunError("compose command is incomplete: it needs -p, the project, -f, the file and a subcommand")
        if args[1:3] != ["-p", self.project] or args[3] != "-f" or \
                os.path.realpath(args[4]) != os.path.realpath(os.path.join(self.run_dir, "compose.json")):
            raise RunError("compose is only used with this run's project and file")
        sub, rest = args[5], args[6:]
        ok = {"up": ["-d", "--wait"], "down": ["-v", "--remove-orphans", "-t", "5"], "stop": []}
        if sub in ok and all(a in ok[sub] or a in ("crm-app", "crm-db", "5") for a in rest):
            return
        if sub == "logs" and rest[:3] == ["--no-color", "--tail", "60"] and rest[3:] in (["crm-app"], ["crm-db"]):
            return
        # `exec` takes only the flag this command issues (-T), then the application service, then the command to run
        # inside it: nothing that changes the user, the environment, the privileges or the working directory.
        if sub == "exec" and rest[:2] == ["-T", "crm-app"] and len(rest) > 2 and not rest[2].startswith("-"):
            return
        raise RunError(f"compose {sub} not allowed")

    def _run(self, args):
        """`docker run` is admitted only from this allow-list; every other flag is refused."""
        uid = f"{os.getuid()}:{os.getgid()}"
        nets = {self.project + "_egress", self.project + "_crm-net"}
        seen = {}
        i, n = 1, len(args)

        def value():
            nonlocal i
            if i + 1 >= n:
                raise RunError("docker run flag without a value")
            i += 1
            return args[i]

        while i < n:
            a = args[i]
            if a == "--rm":
                seen["rm"] = True
            elif a == f"--label={LABEL}={self.project}":
                seen["label"] = True
            elif a == "--name":
                if not self.own(value(), "-"):
                    raise RunError("container name must carry the project prefix")
                seen["name"] = True
            elif a == "--network":
                if seen.get("network"):
                    raise RunError("a container joins exactly one network")
                if value() not in nets:
                    raise RunError("a container joins only a named network of this run")
                seen["network"] = True
            elif a == "--user":
                if value() != uid:
                    raise RunError("--user is only the invoking user and group")
            elif a == "--cap-drop":
                if value() != "ALL":
                    raise RunError("--cap-drop must be ALL")
                seen["cap"] = True
            elif a == "--security-opt":
                if value() != "no-new-privileges":
                    raise RunError("the only security option is no-new-privileges")
                seen["secopt"] = True
            elif a == "--read-only":
                seen["ro"] = True
            elif a == "--tmpfs":
                if value() not in RUN_TMPFS_OK:
                    raise RunError("tmpfs refused")
            elif a == "--shm-size":
                if value() != "1g":
                    raise RunError("shm-size refused")
            elif a == "-e":
                if value() not in RUN_ENV_OK:
                    raise RunError("environment value refused")
            elif a == "-v":
                self._mount(value())
            elif a in self.images:
                seen["image"] = True
                break  # the rest is the command run inside the container
            else:
                raise RunError(f"docker run flag refused: {a}")
            i += 1
        for key in ("rm", "label", "name", "network", "cap", "secopt", "ro", "image"):
            if key not in seen:
                raise RunError(f"docker run lacks required {key}")

    def _mount(self, spec):
        parts = spec.split(":")
        if len(parts) not in (2, 3) or (len(parts) == 3 and parts[2] != "ro"):
            raise RunError("mount form refused")
        src = os.path.realpath(parts[0])
        repo, run, out = (os.path.realpath(p) for p in (self.repo, self.run_dir, self.out_dir))
        if src == repo:
            if len(parts) != 3:
                raise RunError("the repository is mounted read-only")
        elif src == out:
            pass
        elif src == run or src.startswith(run + os.sep):
            pass
        else:
            raise RunError(f"mount source refused: {src}")


class Docker:
    def __init__(self, policy):
        self.policy = policy
        self.secret_values = []  # the run's secrets, set once they exist; every failure text is redacted of them

    def __call__(self, *args, timeout=900, check=True, capture=True):
        self.policy.check(args)
        proc = subprocess.run(["docker", *args], stdout=subprocess.PIPE if capture else None,
                              stderr=subprocess.STDOUT if capture else None, text=True, timeout=timeout)
        if check and proc.returncode != 0:
            raise RunError(f"docker {args[0]} failed ({proc.returncode}): "
                           + redact(proc.stdout or "", self.secret_values)[-1500:])
        return proc


# --- compose document ----------------------------------------------------------------

def compose_document(repo, project, subnet, secrets_):
    """The run's Compose file, derived from deploy/compose.json (same pinned images)."""
    with open(os.path.join(repo, "deploy", "compose.json"), encoding="utf-8") as fh:
        base = json.load(fh)["services"]
    app_env = {
        "ESPOCRM_DATABASE_PLATFORM": "Mysql", "ESPOCRM_DATABASE_HOST": "crm-db",
        "ESPOCRM_DATABASE_NAME": "crm", "ESPOCRM_DATABASE_USER": "crm",
        "ESPOCRM_DATABASE_PASSWORD": secrets_["db"], "ESPOCRM_ADMIN_USERNAME": secrets_["admin_user"],
        "ESPOCRM_ADMIN_PASSWORD": secrets_["admin"], "ESPOCRM_SITE_URL": APP_URL,
        "CRM_ALLOWED_SOURCES": subnet,
    }
    return {
        "name": project,
        "services": {
            "crm-db": {
                "image": base["crm-db"]["image"],
                "environment": {"MARIADB_DATABASE": "crm", "MARIADB_USER": "crm",
                                "MARIADB_PASSWORD": secrets_["db"], "MARIADB_ROOT_PASSWORD": secrets_["db_root"]},
                "volumes": [{"type": "volume", "source": "db", "target": "/var/lib/mysql"}],
                "networks": ["crm-net"],
                "healthcheck": base["crm-db"]["healthcheck"],
            },
            "crm-app": {
                "image": base["crm-app"]["image"],
                "depends_on": {"crm-db": {"condition": "service_healthy"}},
                "environment": app_env,
                "volumes": [
                    {"type": "volume", "source": "data", "target": "/var/www/html/data"},
                    {"type": "volume", "source": "custom", "target": "/var/www/html/custom"},
                    {"type": "volume", "source": "clientcustom", "target": "/var/www/html/client/custom"},
                    {"type": "bind", "source": repo, "target": "/repo", "read_only": True},
                    {"type": "bind", "source": os.path.join(repo, "deploy", "apache", "crm-access.conf"),
                     "target": "/etc/apache2/conf-enabled/crm-access.conf", "read_only": True},
                ],
                # crm-app-alt: a second name for the same application, resolvable only on the run network
                # (CRM-ACC-001A A2, journey step other-host-name).
                "networks": {"crm-net": {"aliases": ["crm-app", "crm-app-alt"]}},
                "healthcheck": base["crm-app"]["healthcheck"],
            },
        },
        "volumes": {"db": {}, "data": {}, "custom": {}, "clientcustom": {}},
        "networks": {"crm-net": {"driver": "bridge", "internal": True,
                                 "driver_opts": dict(BRIDGE_ISOLATED),
                                 "ipam": {"config": [{"subnet": subnet}]}}},
    }


def check_compose(doc, repo, project):
    """Refuse any Compose content outside WO 3.2: no ports, no host namespaces, no privilege,
    no socket, bind mounts only of the repository (read-only) and the Apache file."""
    for name, svc in doc["services"].items():
        for key in ("ports", "privileged", "network_mode", "pid", "ipc", "cap_add", "devices", "container_name",
                    "volumes_from", "extra_hosts", "env_file"):
            if key in svc:
                raise RunError(f"{name}: {key} is not allowed")
        for vol in svc.get("volumes", []):
            if vol["type"] == "bind":
                src = os.path.realpath(vol["source"])
                if not vol.get("read_only") or not (src == os.path.realpath(repo) or src.startswith(os.path.realpath(repo) + os.sep)):
                    raise RunError(f"{name}: bind mount refused: {src}")
            elif vol["type"] != "volume":
                raise RunError(f"{name}: volume type refused")
    if not doc["networks"]["crm-net"].get("internal"):
        raise RunError("the run network must have no external route")
    if doc["networks"]["crm-net"].get("driver_opts") != BRIDGE_ISOLATED:
        raise RunError("the run network must give the host no IPv4 address and no route")
    if doc["networks"]["crm-net"].get("enable_ipv6"):
        raise RunError("the run network is IPv4 only")
    if doc["name"] != project or not project.startswith(PREFIX):
        raise RunError("project name must carry the crm-browser- prefix")


# --- run directory -------------------------------------------------------------------

def make_run_dir(project):
    path = tempfile.mkdtemp(prefix=project + "-")
    with open(os.path.join(path, MARKER), "w", encoding="utf-8") as fh:
        fh.write(project + "\n")
    return path


def remove_run_dir(path, project):
    """Remove only a directory this run created: its marker names this project."""
    marker = os.path.join(path, MARKER)
    if os.path.islink(path) or not os.path.isdir(path) or not os.path.basename(path).startswith(project + "-"):
        raise RunError(f"refusing to remove {path}: not this run's directory")
    if not os.path.isfile(marker):
        raise RunError(f"refusing to remove {path}: no marker")
    with open(marker, encoding="utf-8") as fh:
        named = fh.read().strip()
    if named != project:
        raise RunError(f"refusing to remove {path}: marker does not name this run")
    shutil.rmtree(path)


def check_out_dir(out):
    if os.path.lexists(out):
        if os.path.islink(out) or not os.path.isdir(out) or os.listdir(out):
            raise RunError(f"--out must be absent or an empty directory: {out}")
    else:
        os.makedirs(out)
    return os.path.realpath(out)


def git_commit(repo):
    """HEAD commit if the checkout is clean Git work, else None (recorded as uncommitted).
    Fallback: with no git program on the host the checkout is recorded as uncommitted, which
    only makes `verify --commit` refuse the evidence; it never changes a step verdict."""
    def git(*a):
        return subprocess.run(["git", "-c", f"safe.directory={repo}", "-C", repo, *a], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    try:
        head, status = git("rev-parse", "HEAD"), git("status", "--porcelain", "--untracked-files=all")
    except OSError:
        return None
    if head.returncode or status.returncode or status.stdout.strip():
        return None
    return head.stdout.strip() if re.fullmatch(r"[0-9a-f]{40}", head.stdout.strip()) else None


# --- the run -------------------------------------------------------------------------

def step(msg):
    print(f"[browser-assurance] {msg}", file=sys.stderr, flush=True)


def host_routes(path="/proc/net/route"):
    """The host's IPv4 route table as networks, default route excluded (read from the host only)."""
    nets = []
    with open(path, encoding="ascii") as fh:
        next(fh, None)
        for line in fh:
            f = line.split()
            if len(f) < 8:
                continue
            dest, mask = int(f[1], 16), int(f[7], 16)
            if mask == 0:
                continue
            addr = ipaddress.IPv4Address(int.from_bytes(dest.to_bytes(4, "little"), "big"))
            netmask = ipaddress.IPv4Address(int.from_bytes(mask.to_bytes(4, "little"), "big"))
            nets.append(ipaddress.IPv4Network(f"{addr}/{netmask}", strict=False))
    return nets


def routes_overlapping(subnet, routes):
    net = ipaddress.IPv4Network(subnet)
    return [str(r) for r in routes if r.overlaps(net)]


def pick_subnet(routes=None):
    """A random /24 (second octet 200 to 255) that no host route (other than default) overlaps."""
    routes = host_routes() if routes is None else routes
    for _ in range(SUBNET_TRIES):
        subnet = f"10.{secrets.randbelow(56) + 200}.{secrets.randbelow(256)}.0/24"
        if not routes_overlapping(subnet, routes):
            return subnet
    raise RunError("no free subnet in the run range (second octet 200 to 255) was found: every candidate overlaps a host route")


def check_isolated(subnet, routes=None):
    """Fail closed: after the stack network exists the host must have no route for its subnet."""
    found = routes_overlapping(subnet, host_routes() if routes is None else routes)
    if found:
        raise RunError(f"the run network does not isolate the host (host routes for {subnet}: {found})")


def redact(text, secret_values):
    for v in secret_values:
        if v:
            text = text.replace(v, "[secret]")
    return text


def pinned_images(repo):
    with open(os.path.join(repo, "deploy", "compose.json"), encoding="utf-8") as fh:
        base = json.load(fh)["services"]
    return [base["crm-db"]["image"], base["crm-app"]["image"], RUNNER_IMAGE]


def run_command(args):
    accounts = core.load_accounts()
    expectations = core.load_expectations([a["kind"] for a in accounts])
    journeys = args.journey or sorted(expectations["journeys"])
    unknown = [j for j in journeys if j not in expectations["journeys"]]
    if unknown:
        raise RunError(f"unknown journeys: {unknown}")
    if args.fault in J1_FAULTS and "J1" not in journeys:
        raise RunError(f"fault {args.fault} takes effect in journey J1; select J1 or run another fault")
    out = check_out_dir(args.out)
    project = PREFIX + secrets.token_hex(4)
    run_dir = make_run_dir(project)
    images = pinned_images(REPO)
    docker = Docker(Policy(project, REPO, run_dir, out, images))
    uid = f"{os.getuid()}:{os.getgid()}"
    containers, networks = [], []
    fault_applied = set()
    compose = ["compose", "-p", project, "-f", os.path.join(run_dir, "compose.json")]
    failure = None
    started = False
    old = {s: signal.signal(s, _interrupt) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        sec = {k: secrets.token_urlsafe(24) for k in ("db", "db_root", "admin")}
        sec["admin_user"] = next(a["userName"] for a in accounts if a["kind"] == "administrator")
        nonce = secrets.token_hex(16)
        sec["proof"] = nonce
        docker.secret_values = _secret_values(sec)
        proof_sha = hashlib.sha256(nonce.encode()).hexdigest()
        # The run directory is private; it holds the Compose file with this run's own secrets.
        for attempt in range(5):
            subnet = pick_subnet()
            doc = compose_document(REPO, project, subnet, sec)
            check_compose(doc, REPO, project)
            with open(os.path.join(run_dir, "compose.json"), "w", encoding="utf-8") as fh:
                os.fchmod(fh.fileno(), 0o600)
                json.dump(doc, fh)
            started = True
            step(f"{project}: starting stack on {subnet}")
            try:
                proc = docker(*compose, "up", "-d", "--wait", timeout=1500, check=False)
            except subprocess.TimeoutExpired:
                _start_logs(docker, compose, sec)
                raise RunError("stack did not start within its time limit")
            if proc.returncode == 0:
                break
            if "overlap" not in (proc.stdout or "") or attempt == 4:
                _start_logs(docker, compose, sec)
                raise RunError("stack did not start: " + redact(proc.stdout or "", _secret_values(sec))[-1500:])
            docker(*compose, "down", "-v", "--remove-orphans", "-t", "5")
        check_isolated(subnet)  # fail closed, before the runner container and any journey
        step("deploying the repository's custom code and release settings")
        app_exec = [*compose, "exec", "-T", "crm-app"]
        docker(*app_exec, "sh", "-ec",
               "rm -rf /var/www/html/custom/Espo/Custom && mkdir -p /var/www/html/custom/Espo "
               "&& cp -R /repo/custom/Espo/Custom /var/www/html/custom/Espo/Custom "
               "&& rm -rf /var/www/html/client/custom/src && mkdir -p /var/www/html/client/custom "
               "&& if [ -d /repo/client/custom/src ]; then cp -R /repo/client/custom/src /var/www/html/client/custom/src; fi "
               f"&& printf '%s' '{nonce}' > {PROOF_PATH} "
               "&& chown -R www-data:www-data /var/www/html/custom /var/www/html/client/custom", timeout=300)
        if args.fault == "broken-screen":
            step("fault broken-screen: client code in this run's own stack only")
            docker(*app_exec, "sh", "-ec", BREAK_SCREEN, timeout=120)
            fault_applied.add("broken-screen")
        for cmd in ("clear-cache", "rebuild"):
            docker(*app_exec, "su", "-s", "/bin/sh", "www-data", "-c", f"cd /var/www/html && php bin/command {cmd}", timeout=900)
        for name, kind, value in _release_settings():
            docker(*app_exec, "su", "-s", "/bin/sh", "www-data", "-c",
                   f"cd /var/www/html && php bin/command config:set {name} {value} --type={kind}", timeout=300)
        # adminPanelIframeDisabled comes from config/release-settings.json (CRM-ACC-001A item 14).
        # Runner packages: fetched hash-checked on a helper network, installed offline later.
        egress = f"{project}_egress"
        docker("network", "create", f"--label={LABEL}={project}", egress)
        networks.append(egress)
        os.mkdir(os.path.join(run_dir, "wheels"))
        os.chmod(os.path.join(run_dir, "wheels"), 0o777)
        helper = f"{project}-wheels"
        containers.append(helper)
        docker("run", "--rm", "--name", helper, f"--label={LABEL}={project}", "--network", egress,
               "--user", uid, "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
               "--tmpfs", "/tmp", "-e", "HOME=/tmp", "-v", f"{REPO}:/repo:ro",
               "-v", f"{run_dir}/wheels:/wheels", RUNNER_IMAGE,
               "python3", "-m", "pip", "download", "--no-cache-dir", "--require-hashes", "--only-binary=:all:",
               "--no-deps", "-r", "/repo/tests/browser/requirements.lock", "-d", "/wheels", timeout=600)
        docker("network", "rm", egress)
        networks.remove(egress)
        with open(os.path.join(run_dir, "run.json"), "w", encoding="utf-8") as fh:
            os.fchmod(fh.fileno(), 0o644)
            json.dump({"base_url": APP_URL, "admin_user": sec["admin_user"], "admin_password": sec["admin"],
                       "proof_url": PROOF_URL, "proof_sha256": proof_sha, "journeys": journeys,
                       "fault": args.fault}, fh)
        runner = f"{project}-runner"
        containers.append(runner)
        step(f"running journeys {journeys} in the runner container")
        stop_watch = threading.Event()
        if args.fault == "killed-app":
            threading.Thread(target=_kill_app_when_started,
                             args=(docker, compose, out, stop_watch, fault_applied), daemon=True).start()
        proc = docker("run", "--rm", "--name", runner, f"--label={LABEL}={project}", "--network", f"{project}_crm-net",
                      "--user", uid, "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
                      "--tmpfs", "/tmp:exec,size=1g", "--shm-size", "1g", "-e", "HOME=/tmp",
                      "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONPATH=/tmp/pydeps",
                      "-v", f"{REPO}:/repo:ro", "-v", f"{run_dir}:/run-data:ro", "-v", f"{out}:/out",
                      RUNNER_IMAGE, "sh", "-ec",
                      "python3 -m pip install --no-cache-dir --no-index --find-links /run-data/wheels --require-hashes "
                      "--only-binary=:all: --no-deps --target /tmp/pydeps -r /repo/tests/browser/requirements.lock "
                      ">/dev/null && exec python3 -s -B /repo/scripts/browser_assurance_runner.py "
                      "--config /run-data/run.json --out /out",
                      timeout=RUN_TIMEOUT, check=False)
        stop_watch.set()
        containers.remove(runner)
        print(redact(proc.stdout or "", docker.secret_values), file=sys.stderr)
        if proc.returncode != 0:
            failure = "runner reported a failed step or error (exit %d)" % proc.returncode
        _write_manifest(docker, out, accounts, expectations, images, args.fault)
        failure = failure or fault_not_applied(args.fault, fault_applied, out)
    except (Exception, KeyboardInterrupt) as err:  # any failure ends in the one redacted report below
        failure = failure or f"{type(err).__name__}: {err}"
    finally:
        for s in old:
            signal.signal(s, signal.SIG_IGN)  # teardown is not interrupted
        leftovers = _teardown(docker, compose, project, run_dir, containers, networks, started)
        for s, h in old.items():
            signal.signal(s, h)
    if leftovers:
        print(f"[browser-assurance] LEFTOVER after teardown: {leftovers}", file=sys.stderr)
        return 3
    if failure:
        print(f"[browser-assurance] FAILED: {redact(failure, docker.secret_values)}", file=sys.stderr)
        return 1
    print("[browser-assurance] PASSED; nothing of the run remains", file=sys.stderr)
    return 0


def fault_not_applied(fault, applied, out):
    """A fault run must show its fault was applied (wrong-expectation: the runner says so in results.json)."""
    if not fault:
        return None
    if fault == "wrong-expectation":
        try:
            with open(os.path.join(out, "results.json"), encoding="utf-8") as fh:
                if json.load(fh).get("fault_applied") == fault:
                    return None
        except (OSError, ValueError):
            pass
    elif fault in applied:
        return None
    return f"fault {fault} was never applied; the run does not count"


def _secret_values(sec):
    return [sec[k] for k in SECRET_KEYS if sec.get(k)]


def _start_logs(docker, compose, sec):
    """A start that failed: the end of this run's application and database logs, secrets replaced."""
    for svc in ("crm-app", "crm-db"):
        proc = docker(*compose, "logs", "--no-color", "--tail", "60", svc, check=False)
        print(f"[browser-assurance] end of {svc} log:\n" + redact(proc.stdout or "", _secret_values(sec)),
              file=sys.stderr, flush=True)


def _interrupt(signum, _frame):
    raise KeyboardInterrupt(f"signal {signum}")


BREAK_SCREEN = (
    "mkdir -p /var/www/html/client/custom/src/views "
    "&& printf '%s\\n' \"define('custom:views/broken-screen', ['views/record/edit'], function (Dep) { "
    "return Dep.extend({setup: function () { throw new Error('browser-assurance fault: broken screen'); }}); });\" "
    "> /var/www/html/client/custom/src/views/broken-screen.js "
    "&& php -r '$f=\"/var/www/html/custom/Espo/Custom/Resources/metadata/clientDefs/Account.json\"; "
    "$d=is_file($f)?json_decode(file_get_contents($f),true):[]; "
    "$d[\"recordViews\"][\"edit\"]=\"custom:views/broken-screen\"; "
    "file_put_contents($f,json_encode($d));' "
    "&& chown -R www-data:www-data /var/www/html/custom /var/www/html/client/custom")


def _kill_app_when_started(docker, compose, out, stop, applied):
    """killed-app: once the first step has been recorded, stop the application of this run.
    The fault counts as applied only if the stop command succeeded."""
    first = os.path.join(out, "J1", "administrator", "create-firm.json")
    while not stop.is_set():
        if os.path.exists(first):
            if docker(*compose, "stop", "crm-app", check=False).returncode == 0:
                applied.add("killed-app")
            return
        stop.wait(0.5)


def _release_settings():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import shlex

    import release_settings
    for row in release_settings.lines(release_settings.load()):
        name, kind, value, _expected = row.split("\t")
        yield name, kind, shlex.quote(value)


def _write_manifest(docker, out, accounts, expectations, images, fault=None):
    results_path = os.path.join(out, "results.json")
    if not os.path.isfile(results_path):
        raise RunError("the runner wrote no results.json")
    with open(results_path, encoding="utf-8") as fh:
        res = json.load(fh)
    ids = {}
    for ref in images:
        proc = docker("image", "inspect", "--format", "{{.Id}}", ref, check=False)
        ids[ref] = proc.stdout.strip() if proc.returncode == 0 else "unavailable"
    manifest = core.build_manifest(out, git_commit(REPO), ids,
                                   core.package_hashes(os.path.join(REPO, "tests", "browser", "requirements.lock")),
                                   res.get("browser"), res["results"], expectations, fault)
    core.write_manifest(out, manifest)


def _teardown(docker, compose, project, run_dir, containers, networks, started):
    """Remove what this run created; return what still carries the project label."""
    problems = []
    for name in containers:
        docker("rm", "-f", name, check=False)
    if started:
        docker(*compose, "down", "-v", "--remove-orphans", "-t", "5", check=False)
    for name in networks:
        docker("network", "rm", name, check=False)
    try:
        remove_run_dir(run_dir, project)
    except (RunError, OSError) as err:
        problems.append(str(err))
    label = f"label={LABEL}={project}"
    for args in (("ps", "-a", "-q"), ("network", "ls", "-q"), ("volume", "ls", "-q")):
        proc = docker(*args, "--filter", label, check=False)
        if proc.stdout.strip():
            problems.append(f"{args[0]}: {proc.stdout.split()}")
    return problems


def verify_command(args):
    accounts = core.load_accounts()
    kinds = [a["kind"] for a in accounts]
    expectations = core.load_expectations(kinds)
    if not os.path.isdir(args.dir):
        raise RunError(f"not a directory: {args.dir}")
    problems = core.verify_evidence(args.dir, args.commit, expectations, kinds)
    for p in problems:
        print(f"[browser-assurance] REJECTED: {p}", file=sys.stderr)
    if problems:
        return 1
    print("[browser-assurance] evidence accepted", file=sys.stderr)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="browser_assurance", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--out", required=True)
    run.add_argument("--journey", action="append")
    run.add_argument("--fault", choices=FAULTS)
    ver = sub.add_parser("verify")
    ver.add_argument("dir")
    ver.add_argument("--commit", required=True)
    args = parser.parse_args(argv)
    try:
        return run_command(args) if args.command == "run" else verify_command(args)
    except (RunError, core.DataError) as err:
        print(f"[browser-assurance] refused: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
