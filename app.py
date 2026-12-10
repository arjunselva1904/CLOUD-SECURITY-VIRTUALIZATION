from flask import Flask, render_template, request, jsonify
from datetime import datetime

app = Flask(__name__)

# ---- Physical host (the real machine that the hypervisor runs on) ----
HOST = {"cpu": 16, "ram": 32, "disk": 500}          # cores, GB, GB
RATES = {"cpu": 1.5, "ram": 0.5, "disk": 0.01}      # Rs per hour: per vCPU, per GB RAM, per GB disk
OS_LIST = ["Ubuntu 22.04", "Windows Server 2022", "CentOS 9", "Debian 12"]

vms = {}        # id -> VM dict
logs = []       # event log
next_id = 1


def log(event, level="info"):
    logs.insert(0, {"time": datetime.now().strftime("%H:%M:%S"), "event": event, "level": level})
    del logs[50:]


def usage():
    """CPU and RAM are used only by running VMs. Disk is used by every VM."""
    running = [v for v in vms.values() if v["state"] == "running"]
    return {
        "cpu": sum(v["cpu"] for v in running),
        "ram": sum(v["ram"] for v in running),
        "disk": sum(v["disk"] for v in vms.values()),
    }


def can_start(vm):
    u = usage()
    return u["cpu"] + vm["cpu"] <= HOST["cpu"] and u["ram"] + vm["ram"] <= HOST["ram"]


def add_vm(name, os_name, cpu, ram, disk, auto=False):
    """Creates a VM and tries to start it. Returns (vm, message)."""
    global next_id
    vm = {"id": next_id, "name": name, "os": os_name, "cpu": cpu, "ram": ram,
          "disk": disk, "state": "stopped", "auto": auto}
    next_id += 1
    vms[vm["id"]] = vm
    if can_start(vm):
        vm["state"] = "running"
        log(f"VM '{name}' created and started ({cpu} vCPU, {ram} GB RAM, {disk} GB disk)")
        return vm, "created and started"
    log(f"VM '{name}' created but not started - not enough CPU/RAM on host", "warn")
    return vm, "created but kept stopped (not enough CPU/RAM free)"


def running_vms():
    return [v for v in vms.values() if v["state"] == "running"]


# Demo data so the page is not empty on first run
add_vm("web-server", "Ubuntu 22.04", 2, 4, 40)
add_vm("db-server", "Debian 12", 4, 8, 100)
logs.clear()
log("CloudVirt started: 2 sample VMs loaded")


@app.route("/")
def home():
    return render_template("index.html", os_list=OS_LIST)


@app.route("/api/state")
def state():
    u = usage()
    return jsonify({"host": HOST, "used": u, "vms": list(vms.values()),
                    "logs": logs})


@app.route("/api/vms", methods=["POST"])
def create_vm():
    d = request.json or {}
    name = str(d.get("name", "")).strip()[:30]
    os_name = d.get("os", OS_LIST[0])
    try:
        cpu, ram, disk = int(d.get("cpu")), int(d.get("ram")), int(d.get("disk"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "CPU, RAM and disk must be numbers"})
    if not name:
        return jsonify({"ok": False, "message": "Give the VM a name"})
    if os_name not in OS_LIST:
        return jsonify({"ok": False, "message": "Unknown operating system"})
    if not (1 <= cpu <= HOST["cpu"] and 1 <= ram <= HOST["ram"] and 1 <= disk <= HOST["disk"]):
        return jsonify({"ok": False, "message": "Values are outside the host limits"})
    if usage()["disk"] + disk > HOST["disk"]:
        log(f"Create '{name}' failed - host disk full", "danger")
        return jsonify({"ok": False, "message": "Not enough free disk on the host"})
    vm, msg = add_vm(name, os_name, cpu, ram, disk)
    return jsonify({"ok": True, "message": f"VM '{vm['name']}' {msg}"})


@app.route("/api/vms/<int:vid>/<action>", methods=["POST"])
def vm_action(vid, action):
    vm = vms.get(vid)
    if not vm:
        return jsonify({"ok": False, "message": "VM not found"})
    if action == "start":
        if vm["state"] == "running":
            return jsonify({"ok": False, "message": "Already running"})
        if not can_start(vm):
            log(f"Start '{vm['name']}' failed - host out of CPU/RAM", "danger")
            return jsonify({"ok": False, "message": "Host does not have enough free CPU/RAM"})
        vm["state"] = "running"
        log(f"VM '{vm['name']}' started")
    elif action == "stop":
        vm["state"] = "stopped"
        log(f"VM '{vm['name']}' stopped", "warn")
    elif action == "delete":
        del vms[vid]
        log(f"VM '{vm['name']}' deleted - resources released", "warn")
    else:
        return jsonify({"ok": False, "message": "Unknown action"})
    return jsonify({"ok": True, "message": f"{action.title()} done"})


@app.route("/api/loadbalance", methods=["POST"])
def load_balance():
    d = request.json or {}
    try:
        n = max(1, min(int(d.get("requests", 0)), 1000))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Enter a number of requests"})
    algo = d.get("algorithm", "round_robin")
    pool = running_vms()
    if not pool:
        log("Load balancer: no running VMs to serve requests", "danger")
        return jsonify({"ok": False, "message": "No running VMs - start at least one"})
    counts = {v["id"]: 0 for v in pool}
    for i in range(n):
        if algo == "least_loaded":      # weighted: bigger VMs take more traffic
            target = min(pool, key=lambda v: counts[v["id"]] / v["cpu"])
        else:                            # round robin
            target = pool[i % len(pool)]
        counts[target["id"]] += 1
    result = [{"name": v["name"], "cpu": v["cpu"], "requests": counts[v["id"]]} for v in pool]
    log(f"Load balancer: {n} requests sent to {len(pool)} VMs ({algo.replace('_', ' ')})")
    return jsonify({"ok": True, "result": result, "total": n})


@app.route("/api/autoscale", methods=["POST"])
def autoscale():
    try:
        load = max(0, min(int(request.json.get("load")), 100))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Enter a load between 0 and 100"})
    autos = [v for v in vms.values() if v["auto"]]
    if load > 70:
        if len(autos) >= 5:
            msg = "High load, but the limit of 5 auto-scaled VMs is reached"
            log(msg, "warn")
        elif usage()["disk"] + 20 > HOST["disk"]:
            msg = "High load, but the host has no free disk to scale out"
            log(msg, "danger")
        else:
            vm, _ = add_vm(f"auto-vm-{next_id}", "Ubuntu 22.04", 2, 4, 20, auto=True)
            msg = (f"Load {load}% is above 70%: SCALE OUT - added '{vm['name']}'"
                   if vm["state"] == "running" else
                   f"Load {load}% is high but the host is out of CPU/RAM")
            log(msg, "warn")
    elif load < 30:
        if autos:
            gone = autos[-1]
            del vms[gone["id"]]
            msg = f"Load {load}% is below 30%: SCALE IN - removed '{gone['name']}'"
            log(msg)
        else:
            msg = f"Load {load}% is low and there are no auto-scaled VMs to remove"
            log(msg)
    else:
        msg = f"Load {load}% is normal (30-70%): no scaling needed"
        log(msg)
    return jsonify({"ok": True, "message": msg})


@app.route("/api/cost", methods=["POST"])
def cost():
    d = request.json or {}
    try:
        cpu, ram, disk, hours = (float(d.get(k)) for k in ("cpu", "ram", "disk", "hours"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Fill all four fields with numbers"})
    if min(cpu, ram, disk, hours) < 0 or hours > 744:
        return jsonify({"ok": False, "message": "Hours must be between 0 and 744 (one month)"})
    per_hour = cpu * RATES["cpu"] + ram * RATES["ram"] + disk * RATES["disk"]
    fleet = sum(v["cpu"] * RATES["cpu"] + v["ram"] * RATES["ram"] + v["disk"] * RATES["disk"]
                for v in running_vms())
    log(f"Cost estimate: Rs {per_hour * hours:.2f} for {hours:g} hours")
    return jsonify({"ok": True, "per_hour": round(per_hour, 2),
                    "total": round(per_hour * hours, 2),
                    "fleet_month": round(fleet * 730, 2), "rates": RATES})


@app.route("/api/logs", methods=["DELETE"])
def clear_logs():
    logs.clear()
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(debug=True, port=5001)
