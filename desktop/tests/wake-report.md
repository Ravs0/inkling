# Inkling wake-word and voice-command tests

Each line is spoken by a Windows voice into a 16 kHz recording with light room noise, run through the real Listener (the same code that listens to your microphone), and any command it hears is sent to Inkling's brain.

**7/7 passed.**

| | Voice | What was said | Push-to-talk | Heard as command | Action | Inkling replied |
|---|---|---|---|---|---|---|
| ✅ | Heera | Inkling, start a twenty five minute study session on contract law. | no | start a 25 minute study session on contract law. | study_start | Timer's on, Nimisha! Twenty-five minutes of contract law, starting now. Phone away, water nearby, and I'll keep watch from down here. Let's go! |
| ✅ | Ravi | Hey Inkling, please format my Word document. | no | please format my word document. | format_word | On it, Nimisha! Tidying your Word document now. Your study timer keeps running, so no minutes lost. Tentacles on the formatting! |
| ✅ | David | Inkling. / Stop correcting my typing for a while. | no | Stop correcting my typing for a while. | pause_fixes | Done, Nimisha! I've stopped correcting your typing, so type freely. Your study timer is still running. Just say the word and I'll start fixing again. |
| ✅ | Heera | Okay Inkling, start listening for deals in this meeting. | no | start listening for deals in this meeting. | start_listening | Listening for deals now, Nimisha! Ears up, all eight arms ready. Your study timer and the typing pause are still as they were. Go get that deal! |
| ✅ | Ravi | We need to buy more ink for the printer before Monday. | no | (stayed quiet) | - |  |
| ✅ | Heera | Let's get lunch at one, the canteen has biryani today. | no | (stayed quiet) | - |  |
| ✅ | David | Come over here, little one. | yes | Come over here, little one. | come_here | Coming, Nimisha! Swimming over to your cursor now. Your study timer's still ticking, and I'm still listening for deals. Busy little octopus! |
