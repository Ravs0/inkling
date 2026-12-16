# Using Inkling

[Home](../README.md) · [Data and privacy](privacy.md) · [Troubleshooting](../SUPPORT.md)

For a quick look, open the [public demo](https://ravs0-inkling.static.hf.space/). It remembers one draft and may only support **Copy text** in your browser. The steps below describe the workspace shipped in this repository.

## Open the workspace

1. On the GitHub branch you want to try, choose **Code → Download ZIP**. Extract the whole archive. If you are reviewing a pull request, select its source branch first.
2. For the quickest start, open `web/index.html` in a browser. Keep the adjacent `web/assets` folder with the page. It loads fonts, the Word export library and additional grammar checks from the internet.
3. For a local-only version, follow the [offline build steps](../extension/README.md#build-the-files) and open `build/inkling-extension/index.html`. You can use that file without installing an extension.

The first visit shows a sample agreement. Watch the edits appear, then choose **New** for a blank document. Try fictional names and amounts first.

## Review deadlines

In the standalone editor and extension, look for warnings about conflicting payment, suspension, interest, cure and notice periods. Try “Pay each invoice within 30 days of the invoice date” and “Suspend services if an invoice remains unpaid 15 days after the invoice date” in separate paragraphs. Check the start event in each clause before editing.

These checks skip ambiguous deadlines and comparisons between calendar months and days. The hosted reviewer uses a separate set of rules. Always verify the actual dates, notice requirements and exceptions in your agreement.

## Write and review

Type a title on its own line, such as **Service Agreement**, then press Enter. Paste or write one clause per paragraph. Use Tab and Shift+Tab in the editor to change a clause’s level.

| Control | What to look for |
| --- | --- |
| **Fixes** | Compare the old and new wording. **Undo and keep mine** reverses an available edit and remembers that choice. |
| **To check** | Review possible risks, missing details and ambiguous wording, including clauses that clash when read together (for example a suspension right that starts before payment is due, or a notice exit inside a lock-in). Confirm each one in context. |
| **Clauses** | Check which standard provisions Inkling found. Decide which ones belong in this agreement. |
| **Rules** | Turn groups of automatic edits on or off. Choose **Tidy the whole document now** to run the enabled rules again. |

**Forget the fixes I undid** in **Rules** clears remembered exceptions. It does not restore an earlier draft.

## Save a version

- **Drafts** searches titles based on the first non-empty line. Change that line to rename a draft.
- Before negotiating a change, choose **Drafts → Duplicate current draft**. Give the copy a distinctive first line and wait for **Saved locally**.
- **Drafts → Delete** removes an inactive draft after confirmation. Export a backup first. To remove the current draft, open another one first.
- **Export .docx** downloads a Word document. **Copy text** gives you the text without the review notes. Keep the original file when formatting matters.

Drafts are specific to the browser profile and location. The extension, a local file and a hosted editor have separate libraries. Export before changing browsers, moving the local files or clearing site data. Undo history and the activity feed are temporary.

## Work with the octopus

Select the portrait to open the most relevant review tab. On a large screen, choose **Roam** to let Inkling swim. Drag the floating octopus to pin it, double-click it to release it, or choose **Dock** to return it to the panel. On a phone, the portrait sits above the document. Use the counters to reach review notes below it.

The portrait has text status labels and respects the device’s reduced-motion setting. You can also reach the review tabs directly without using the creature.

## Use the Windows companion

The [Windows guide](../desktop/README.md) covers setup and optional features. Click the octopus to open its panel. **Workspace** opens the local editor in your default browser. Text from Word is not automatically moved into that draft.

| Shortcut | Action |
| --- | --- |
| Ctrl+Alt+I | Review selected text |
| Ctrl+Alt+P | Pause or resume automatic corrections |
| Ctrl+Alt+O | Bring the octopus to the pointer |
| Ctrl+Alt+F | Format the active document. Save a copy first. |
| Ctrl+Alt+L | Request AI redrafting. Check [data handling](privacy.md) first. |
