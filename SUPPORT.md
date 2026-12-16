# Get help with Inkling

[User guide](docs/guide.md) · [Extension setup](extension/README.md) · [Privacy](docs/privacy.md)

| What you see | What to try |
| --- | --- |
| No **Drafts** or **Roam** button | The public demo uses an earlier editor. Open the [workspace in this branch](docs/guide.md#open-the-workspace). On a phone, the octopus stays docked. |
| A draft appears to be missing | Return to the same profile, site or file location. Check **Drafts** by the first line. Extension drafts live separately. Avoid clearing storage while looking for a draft. |
| **Unsaved** or export unavailable | Use **Copy text** immediately and save it in another editor. Check browser storage and download permissions. The older demo may require a host integration for Word export. |
| The same correction keeps coming back | Use **Undo and keep mine** in **Fixes**. If needed, disable its rule group under **Rules**. |
| Nothing happens when you select text | Open the extension from the toolbar after selecting text. Paste into the popup for embedded documents or unsupported pages. |
| The popup opens without working controls | Rebuild and load `build/inkling-extension`. Reload the extension and reopen its tabs. |
| No AI or voice controls | The offline browser bundle runs local rules. Hosted AI needs an enabled service. The standard Windows installer omits voice features. |
| Windows typing fixes do not appear | Check the app list in Settings and whether fixing is paused. Ctrl+Alt+P toggles it. For existing text, select it and press Ctrl+Alt+I. |

## Report a problem

[Search existing issues](https://github.com/Ravs0/inkling/issues) or [start a report](https://github.com/Ravs0/inkling/issues/new/choose). Include the version you used, your browser or operating system, the steps and what you expected. For an accessibility problem, mention the input method, zoom level or assistive technology if useful.

**GitHub issues are public.** Use a made-up clause that reproduces the problem. For security-sensitive findings, use **Security → Report a vulnerability** if available. Otherwise ask for a private contact without posting the details.
