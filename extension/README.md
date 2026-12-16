# Inkling for Chrome and Edge

Check selected text and copy back a revision. This is a preview you load from a folder. You can also use the bundled workspace by itself.

<img src="../docs/images/extension.png" width="390" alt="Inkling popup with the original payment clause, a suggested revision and buttons to copy or start a draft">

## Build the files

Download and extract the repository from **Code → Download ZIP**, or use a Git checkout. Open a terminal in the extracted folder that contains `README.md`, `web` and `extension`. Use Python 3.12. The build uses only the standard library.

**Windows PowerShell**

```powershell
py -3.12 extension/build.py
```

**macOS or Linux**

```sh
python3 extension/build.py
```

The command creates `build/inkling-extension/`. Check that the folder contains `manifest.json`. For just the offline workspace, open its `index.html` and stop here. Keep the files together.

## Load the extension

1. In Chrome, enter `chrome://extensions` in the address bar. In Edge, enter `edge://extensions`.
2. Enable **Developer mode**, choose **Load unpacked** and select **build/inkling-extension**. Selecting the source folder named **extension** skips the generated rules and editor.
3. Open the browser’s extensions menu and pin Inkling. On a managed computer, ask your administrator if unpacked extensions are disabled.

## Review a clause

Highlight a sentence on a regular webpage. Open Inkling from the toolbar and check the text in the box. If it is empty, paste the sentence yourself. Use **Review clause** or select the octopus.

- **Copy revision** puts the suggestion on your clipboard. Paste it yourself to change the source page.
- **New draft** opens a separate draft containing the original text in the box. To start with a revision, copy it into the box first.
- **Open workspace** returns to your last active extension draft.

The extension requests `activeTab` and `scripting` to read the current selection when opened. It does not continuously inspect pages. Browser settings pages, embedded frames and canvas editors may require manual paste. The bundle runs local rules without remote Harper or Claude. [More about privacy](../docs/privacy.md).

## Update or remove

Export important drafts first. To update, rebuild in the same location, choose **Reload** on the extension card and reopen the workspace. To uninstall, choose **Remove** on the card. Removing an extension can clear its local drafts.

[Workspace guide](../docs/guide.md) · [Troubleshooting](../SUPPORT.md)
