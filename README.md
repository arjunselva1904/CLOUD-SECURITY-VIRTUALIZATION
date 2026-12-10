# ☁️ CloudVirt – Cloud Computing and Virtualization

A simple cloud + virtualization lab built with **Flask (backend)** and **HTML/CSS/JavaScript (frontend)**.

## Features
- **VM manager** – create, start, stop and delete virtual machines on one physical host (16 cores, 32 GB RAM, 500 GB disk). The host refuses a VM when resources run out (resource pooling).
- **Load balancer** – distribute requests across running VMs using Round Robin or Least Loaded.
- **Auto-scaling** – load above 70% adds a VM, load below 30% removes one (elasticity).
- **Cost calculator** – pay-as-you-go cost of a VM and of all running VMs for a month (measured service).
- **Concepts** – IaaS/PaaS/SaaS, hypervisor types, VM vs container.
- **Event log** – records every action live.

## Run it
```bash
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

On Windows if `python`/`pip` is not recognized, use `py -m pip install -r requirements.txt` and `py app.py`.
