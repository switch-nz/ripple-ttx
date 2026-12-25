# Exercises

Scenario packs for the general release go here, one folder each. They must be fictional and contain no client material.

The packs so far are with the control panel, in `apps/control-panel/src/exercises/`. There are 24, and the setup wizard picks one from
a sector and an incident type. The incident type sets the story. The sector sets the leaked data, who must be told, and the repercussions.

| | Third-party breach | Ransomware | Insider threat | AI-driven attack | Others |
|---|---|---|---|---|---|
| **Water** | Weakest Link | Locked Out | One of Us | Machine Speed | Murky Waters (control system attack) |
| **Energy** | Weakest Link | Locked Out | One of Us | Machine Speed | Dark Grid (control system attack) |
| **Healthcare** | Weakest Link | Downtime | One of Us | Machine Speed | |
| **Business** | Weakest Link | Locked Out | One of Us | Machine Speed | Paid in Full (email fraud) |
| **Public sector** | Weakest Link | Locked Out | One of Us | Machine Speed | False Alarm (account takeover) |

Weakest Link, Locked Out, One of Us and Machine Speed are shared storylines, made into packs from `apps/control-panel/scenarios/`. To change one, or add a
sector or incident type, see "Shared storylines" in `apps/control-panel/src/README.md`. These five were each written for one sector:

| Sector | Exercise | Organisation | What happens |
|---|---|---|---|
| Water | Murky Waters | AquaFlow Water Services | Chlorine dosing is changed from outside, then ransomware |
| Energy | Dark Grid | NorthGrid Energy | Someone opens breakers and freezes the control room's screens |
| Healthcare | Downtime | Merrowbank Hospital | Ransomware stops patient records, and patient files are stolen |
| Business | Paid in Full | Tidewell Homewares | Invoice fraud, a watched mailbox and stolen customer details |
| Public sector | False Alarm | Portwick District Council | A false evacuation alert, hours before a real storm |

In Machine Speed, an AI tool attacks by itself: it clones a voice, tricks the organisation's own text assistant, and writes a report about its
success that isn't all true. Participants get the traces such tools leave: an activity log, the written-out call, tailored emails, and the
tool's briefing, task list and report. All of it is invented, and none of it works as a tool or a prompt. Keep it that way.

Every exercise has its own slides, which change by themselves as injects are sent. Each runs for two hours and practises crisis communication, coordination inside the team, and pressure from the media
and the public. The public's part happens on the social media and news sites: worried questions, a rumour, and a news story. None needs the OT
simulator. Several teams can take the same exercise on one server, but they share its clock, social media and news site.

To make your own, open the Exercises tab in the control panel and choose **Create an exercise**, or copy one of these. It saves to a file you can share.

Keep private exercises outside this project.
