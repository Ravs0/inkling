# Where your text goes

[Home](../README.md) · [User guide](guide.md) · [Get help](../SUPPORT.md)

For a local review with no remote grammar or AI service, [build the offline bundle](../extension/README.md#build-the-files) and open its `index.html`. Use a private browser profile on a trusted device. Check your organisation’s rules before using any version with client material.

| Version | What happens to the text |
| --- | --- |
| Offline workspace and extension | The bundled rules run locally. Opening the popup attempts to read selected text in the active tab. A new draft stores the original input in the extension profile. Copying a revision puts it on the system clipboard. |
| Public demo and standalone web page | The editor runs in the browser and loads resources such as fonts and grammar code from external services. A host that provides AI integrations can process text when you use those features. |
| Hosted cloud editor | The server receives text for proofreading and files for document processing. AI requests can send contract content to Claude. Ask the operator about retention, logs and access. |
| Windows companion | The typing feature observes keyboard input in supported applications. Local proofreading works offline. AI redrafting, chat and optional listening or webcam features can send content off the device. See [Windows settings and limits](../desktop/README.md). |

## After a session

- Export drafts you want to keep. Drafts in browser storage can survive closing a tab or signing out. Someone with access to the same profile may be able to open them.
- On the new workspace, switch to another draft and delete unwanted entries from **Drafts**. Remembered corrections, conversation transcripts and merge inputs can be stored separately.
- To clear all local data for a site, first back up what you need, then use the browser’s site data controls. This may also remove preferences and sign you out. Clearing browser data does not remove downloads, clipboard copies or server-side records.
- For a report, replace real names, amounts and clauses with fictional ones. Never post a licence key, API key, client document or an unredacted screenshot.
