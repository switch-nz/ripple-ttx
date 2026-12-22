# Water plant OT simulator: code to recover

**Lower priority: this waits until the platform is working.**

**There is no code here yet.** An earlier version was built in September 2026, but its files were never saved here. The project owner will
add them if they can be recovered. Otherwise, build it again from the description below.

## What it is
- A simulation engine in Python with no dependencies, a scenario file holding everything tunable, and an operator screen (HMI).
- It models a water plant's flow, chlorine dosing and contact time, and scores the participants' decisions.
- The attack makes the operator screen show normal readings while the real process drifts.

It is separate from the control panel's `water-ot-dosing` pack, which holds emails and files, not a simulation.

## Ideas agreed or discussed on 16 October
1. A "truth view" for the projector, showing what is physically happening beside what the operator sees.
2. Replay for the debrief.
3. Optional hardware: an LED plant board (about $50), then a small working water loop, then a real PLC. Hardware should only
   follow the simulation, so the exercise runs without it.

## What's left
1. Recover the code and put it here.
2. Choose its `.rpl` address and add it to the installer.
3. Let the control panel start, stop and reset it.
