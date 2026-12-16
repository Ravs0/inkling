# Inkling

Inkling helps Indian lawyers and in-house teams draft contracts. It formats rupee amounts and dates, checks defined terms, and points out clauses that deserve a second look. An octopus beside the document explains what changed.

**[Try the browser demo](https://ravs0-inkling.static.hf.space/)** · [User guide](docs/guide.md) · [Install the extension](extension/README.md) · [Get help](SUPPORT.md) · [Contribute](CONTRIBUTING.md)

## Try one clause

1. Open the demo. If you already have a draft there, use **Copy text** to save it elsewhere before choosing **New**.
2. Paste the example below and press Enter.
3. Open **Fixes** to see what Inkling changed. Choose **Undo and keep mine** if you prefer your wording.

**Before**

> The client will pay Rs 50000 within 30 days.

**After**

> The client shall pay INR 50,000 (Indian Rupees Fifty Thousand only) within thirty (30) days.

Review every change against the intended agreement. A change from *will* to *shall* can affect how a reader understands a duty. Inkling leaves impossible dates such as 31 February unchanged. It cannot tell whether a valid date is the one you intended. Check dates, amounts and obligations yourself.

## Choose how to work

| I want to… | Start here |
| --- | --- |
| Try Inkling without installing anything | [Browser demo](https://ravs0-inkling.static.hf.space/). This older build keeps one draft. |
| Keep several drafts and export to Word | [Open the local workspace](docs/guide.md#open-the-workspace). No account required. |
| Check a selection in Chrome or Edge | [Load the extension preview](extension/README.md). Review and copy changes yourself. |
| Work inside Word on Windows | [Windows companion](desktop/README.md). See the build instructions if there is no release yet. |
| Offer a hosted editor to a team | [Cloud setup](cloud/README.md). Includes server proofreading and optional AI features. |

## Inside the workspace

![A sample service agreement beside Inkling’s review panel. The panel shows two risks, missing clauses and individual edits with undo controls.](docs/images/workspace.png)

The screenshot shows the workspace in this branch. The public demo may look different. **Drafts** lets you search and duplicate agreements. Select the octopus to open review notes, or choose **Roam** to let it swim. [See the phone layout](docs/images/mobile.png).

## Before using client material

Use fictional text while trying Inkling. The local bundle, hosted editor and optional AI tools handle data differently. Browser drafts persist on the device and may be visible to anyone sharing the browser profile. [Read where your text goes](docs/privacy.md) before choosing a version.

## For contributors

Start with the [development guide](CONTRIBUTING.md) for a small test suite, repository map and instructions for submitting changes. The [Windows build](desktop/README.md), [cloud deployment](cloud/README.md) and [standalone AI service](server/README.md) each have their own setup guide.
