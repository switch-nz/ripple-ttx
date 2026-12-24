# Exercises

Scenario packs for the general release go here, one folder each. They must be fictional and contain no client material.

The packs so far are with the control panel, in `apps/control-panel/src/exercises/`. There are 19, and the setup wizard picks one from
a sector and an incident type. The incident type sets the story. The sector sets the leaked data, who must be told, and the repercussions.

| | Third-party breach | Ransomware | Insider threat | Others |
|---|---|---|---|---|
| **Water** | Weakest Link | Locked Out | One of Us | Murky Waters (control system attack) |
| **Energy** | Weakest Link | Locked Out | One of Us | Dark Grid (control system attack) |
| **Healthcare** | Weakest Link | Downtime | One of Us | |
| **Business** | Weakest Link | Locked Out | One of Us | Paid in Full (email fraud) |
| **Public sector** | Weakest Link | Locked Out | One of Us | False Alarm (account takeover) |

Weakest Link, Locked Out and One of Us are shared storylines, made into packs from `apps/control-panel/scenarios/`. To change one, or add a
sector or incident type, see "Shared storylines" in `apps/control-panel/src/README.md`. These five were each written for one sector:

| Sector | Exercise | Organisation | What happens |
|---|---|---|---|
| Water | Murky Waters | AquaFlow Water Services | Chlorine dosing is changed from outside, then ransomware |
| Energy | Dark Grid | NorthGrid Energy | Someone opens breakers and freezes the control room's screens |
| Healthcare | Downtime | Merrowbank Hospital | Ransomware stops patient records, and patient files are stolen |
| Business | Paid in Full | Tidewell Homewares | Invoice fraud, a watched mailbox and stolen customer details |
| Public sector | False Alarm | Portwick District Council | A false evacuation alert, hours before a real storm |

Each has its own slides, which change by themselves as injects are sent. Each runs for two hours and practises crisis communication, coordination inside the team, and pressure from the media
and the public. The public's part happens on the social media and news sites: worried questions, a rumour, and a news story. None needs the OT
simulator. Several teams can take the same exercise on one server, but they share its clock, social media and news site.

To make your own, open the Exercises tab in the control panel and choose **Create an exercise**, or copy one of these. It saves to a file you can share.

Keep private exercises outside this project.
