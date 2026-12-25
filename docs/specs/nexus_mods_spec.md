# Nexus mods for QA scenarios

**Status:** built on 2026-12-24 in [QA #53](https://github.com/gnarlyman/viblivion-qa/pull/53): pins, the store, what runs record, download from Nexus, and the Settings card. Used with a real Premium account since the same day. All mods in `index.json` are pinned. Section 9 lists what is left.

A scenario names the mods it needs. The harness downloads each one once from Nexus Mods, checks it, keeps it in a folder chosen on the Settings page, and puts it in the sandbox of both engines. The game folder is never touched.

## Decisions

| Question | Decision |
|---|---|
| Sign-in | The user's own Nexus **personal API key**. No OAuth, and no other app's token. |
| Which version | One exact file per mod, pinned by file ID and SHA-256 in the repo. Never "latest". |
| Where pins live | `scenarios/mods.json`. Scenarios refer to a mod by a short name. |
| Where files live | One local folder, set in Settings. Default `<artifacts_root>\mods`. |
| When it downloads | When a run, a sweep or a **Download** click needs a file that is missing. No background checks. |
| Installers | Never run. Each pin lists which archive folders go where. |
| Mod files in git | Never. The repo is public. It holds IDs and hashes only. |

## 1. Sign-in

OAuth is not needed. The v1 API takes a personal key in an `apikey` header, and the [policy](https://help.nexusmods.com/article/114-api-acceptable-use-policy) allows personal keys for applications "intended for personal use only".

Another app's token is ruled out:

- The policy forbids request metadata that "impersonates another application", and the [official client's README](https://github.com/Nexus-Mods/node-nexus-api) says it is "not acceptable for an application to use API keys created for other applications".
- The risk falls on the user's Nexus account.
- It gains nothing. Download rights come from the account's membership, not from the app.

If the harness is ever offered to other people as an app, it has to be registered with Nexus first.

| Item | Design |
|---|---|
| Get a key | [Nexus account, API access](https://www.nexusmods.com/users/myaccount?tab=api%20access) |
| Enter it | Settings page. Nexus is asked first, and only a key it accepts is saved. |
| Stored in | `<artifacts_root>\secrets\play_keys\NEXUS_API_KEY.key`, with the storage of the other API keys (`web/play_keys.py`) |
| Override | `NEXUS_API_KEY`, used only when no key is saved |
| Never | Returned by the API, logged, put on a command line, or sent to the download servers (separate HTTP client) |
| Request headers | `Application-Name: vibqa`, `Application-Version`, and a matching `User-Agent` |

The dashboard listens on `0.0.0.0` over plain HTTP. Enter the key on this PC, not from another machine. The page says so when it is opened over plain HTTP under another host name.

### Premium and free accounts

`download_link` works directly for Premium members only. Everyone else has to click on the website for each file (`403` without the site's key, `410` once that link has expired).

| Account | What happens |
|---|---|
| Premium | Fully automatic |
| Free, or none | The list shows the file name and a link to the mod's page. Download it in the browser, save it in the `inbox` folder and select **Check inbox**, or run `vibqa mods import <file>`. |

Files are pinned and kept, so a free account does this once per file. The tool does not register itself for `nxm://` links, because that would take them away from Vortex or Mod Organizer.

## 2. Pins: `scenarios/mods.json`

```json
{
  "version": 1,
  "mods": {
    "ocov2": {
      "title": "Oblivion Character Overhaul",
      "version": "2.03",
      "nexus": {"game": "oblivion", "mod_id": 44676},
      "files": [
        {
          "name": "Oblivion Character Overhaul v203-44676-2-03.zip",
          "file_id": 1000007063,
          "size": 180400201,
          "sha256": "of the archive",
          "install": [{"from": "Data", "to": "Data"}]
        }
      ],
      "exclude": ["thumbs.db"],
      "obse": {"Example.dll": "SHA-256 of a 32-bit OBSE plugin to keep"},
      "tree_sha256": "of the unpacked result"
    }
  }
}
```

The scenario entry in `index.json` gets `"mods": ["ocov2"]` in place of `"mod_overlays": ["mods/ocov2/Data"]`. `plugins` stays as it is. `mod_overlays` keeps working for hand-made test files and is applied after `mods`.

- **`install`** maps an archive folder to `Data` or a folder below it. Several entries cover packs with numbered option folders. The deepest matching folder decides.
- **`file_id`** is empty for a file that was added by hand. The download then finds the file by its name, and the SHA-256 proves that it is the right one.
- **`obse`** lists the OBSE plugin DLLs to keep, by name and SHA-256. Only Retail gets them, with their `.ini`. Any other program in an archive is dropped and reported. A pinned DLL is used before a hand-copied one in `obse_retail\Plugins`.
- **`tree_sha256`** covers the sorted relative paths, each file's SHA-256 and the date rule in section 4.

`vibqa mods add <name> <address of the mod's page>` downloads the mod's `MAIN` file, writes the entry and finds the `install` map. If the page has no single main file, it lists the files and asks for `--file-id`. If the layout is unclear, it lists what it found and asks for `--install FROM=TO`. For an archive that is already on this PC, use `--file <archive> --mod-id <n> --title <text>` instead of the address.

```powershell
vibqa mods add blockhead https://www.nexusmods.com/oblivion/mods/43752 --obse Blockhead.dll --exclude "*readme*"
```

Then name the mod in the scenario's `mods`.

## 3. Storage

```text
<mods folder>\
  inbox\                               files downloaded by hand
  archives\<mod_id>\<sha16>\<name>     original downloads
  staging\<random>\                    unpacking in progress
  locks\                               one file per mod
  packages\<name>\<tree_sha16>\
    Data\  obse\  package.json         ready to use, never changed afterwards
```

A changed pin gets a new package folder, so a running game never sees its files change.

**The folder has to be on a local NTFS drive.** Sandboxes link mod folders with junctions, which cannot point to a network location. `Z:` is refused with that reason. `D:` has the most room (1.8 TB free, `E:` 572 GB).

The Settings page sets the folder and saves it in `<artifacts_root>\mods_settings.json`. `VIBQA_MODS_DIR` goes before it, so that worktrees or scratch databases can share one store. A folder inside the game install or `Documents\My Games` is refused.

**Changing the folder moves nothing.** The new folder fills on demand. Copy `archives` over to avoid a second download. Moving trees that sandboxes link into caused [H-511](../issues/H-511/README.md).

## 4. From download to sandbox

1. **Lock** the mod, so that parallel workers download it once.
2. **Look** for the package, then the archive, then the inbox. Stop at the first match.
3. **Download** into a staging folder, checking free space first. If one download server fails, the next is tried.
4. **Check** the SHA-256 against the pin.
5. **List, then unpack** with 7-Zip (zip, 7z, rar) into a new staging folder. Absolute paths, `..`, links and oversized archives are refused before unpacking.
6. **Apply** `install` and `exclude`, set the file dates, compute `tree_sha256`, compare it with the pin.
7. **Rename** staging to its final name. An interrupted run leaves only a staging folder.

### File dates are part of the result

Both engines use file dates, so unpacking has to set them the same way every time.

| Files | Rule in the game | What the tool sets |
|---|---|---|
| Meshes, textures, sounds | A loose file replaces an archived one only if it is newer ([H-512](../issues/H-512/README.md)) | `2030-01-01` UTC, so replacements always apply. |
| `.esp`, `.esm` | Load order is oldest first (`TESDataHandler.cpp:961`) | Copied into each sandbox and dated in the order of the scenario's `plugins` list, after the game's own plugins |

Before step 1 the `plugins` order had no effect ([H-515](../issues/H-515/README.md)). Hand-made `mod_overlays` folders keep their own file dates, except for the plugins in the list.

## 5. Runs

- **Before any game starts,** a sweep or `compare-builds` fetches the missing mods of all its scenarios, one at a time. No game slot is held. Single runs and queued jobs fetch theirs before the run starts.
- **If a mod is missing,** only its scenarios fail, before their game starts and with the reason. The rest of the sweep runs.
- **Both engines** use the same package and record `mod_inputs`: the packages as `ocov2@<tree_sha16>`, a hash of hand-made overlay files, and the plugin list.
- **Goldens and stored viblivion runs** are reused only if `mod_inputs` still matches. A new mod version makes them stale, and moving the store does not. This fixes [H-514](../issues/H-514/README.md). Runs of scenarios without mods stay valid.
- **Comparisons** refuse a Retail reference with other mod files than the viblivion run. Two viblivion runs may differ, so that mod versions can be compared.
- **Before each run,** file count, sizes and dates are checked against `package.json`. `vibqa mods verify` does the full hash check.

## 6. Settings page and commands

A **Mods** card goes under *AI session video*, with the same form style:

| Row | Content |
|---|---|
| Mods folder | Path, free space, and why a folder is refused |
| Nexus account | The steps to get a key, a key field and **Connect**. Afterwards `Connected · Premium` or `Connected · Free account`, and **Disconnect**. The account name and email are not shown. |
| Mods | Title, version, size, how many scenarios use it, and `Ready`, `Downloading 43%`, `Unpacking` or `Not downloaded` with the reason of the last failure. Button: **Download**, **Check inbox** or **Unpack** |

| Command | Purpose |
|---|---|
| `vibqa mods list` | Pins, status and the scenarios that use them |
| `vibqa mods add <name> <address>` | Pin a new mod from its Nexus page. `--replace` changes a pin. |
| `vibqa mods fetch [name…]` | Download now, all pins by default |
| `vibqa mods import <file>` | Take a file downloaded by hand |
| `vibqa mods verify` | Full hash check |

| Route | Purpose |
|---|---|
| `GET`, `PUT /api/settings/mods` | Folder. `GET .../folder` checks it with the existing time limit. |
| `GET /api/settings/mods/account` | Ask Nexus whether the key works and whether the account is Premium |
| `PUT`, `DELETE /api/settings/mods/key` | Save or remove the key |
| `GET /api/mods` | The table above |
| `POST /api/mods/{name}/fetch` | Queue a `mod_fetch` job, so progress shows on the Queue page |

Changes need the same request header check as the other settings.

## 7. Limits and failures

| Case | Behavior |
|---|---|
| Rate limit | 2,500 requests a day, then 100 an hour. A fetch needs two or three. The tool stops on `429` and shows the time from `X-RL-Hourly-Reset`. |
| Key rejected | "Nexus did not accept the key", with the Settings link. No retries. |
| File removed from Nexus | The kept archive still works. Without it, the scenario is skipped and the file named. |
| Hash differs from the pin | The file is deleted and the run is refused. The pin is never updated automatically. |
| Drive full | Checked before download and before unpacking |

## 8. Code

| Part | Location |
|---|---|
| Pins, unpacking, store, what runs record | `src/vibqa/mods/` (`pins.py`, `unpack.py`, `store.py`, `inputs.py`) |
| Nexus client | `src/vibqa/mods/nexus.py` |
| Commands and routes | `src/vibqa/mods/cli.py`, `src/vibqa/web/mods.py` |
| Folder field | Shares `live/settings.py` and `web/folder_check.py` with the recording folder |
| Settings card | `web/static/views/settings.js` |
| Use in runs | `scenarios.py`, `sandbox.py`, both runners, `cli.py` (preparation and golden matching), `worker.py` |
| Doctor | Folder usable, 7-Zip found, pins ready |

`httpx` is already a dependency. 7-Zip is a new requirement on the host and is installed here (26.03).

## 9. What is built

1. **Store without network. Built.** Pins, `import`, unpacking, dates and golden hashes. Fixes H-514 and H-515.
2. **Download. Built.** Key, Nexus client, `fetch`, and the preparation step in sweeps.
3. **Settings card and the `mod_fetch` job. Built.**
4. **Pinning from a Nexus page. Built.** AliveWaters 0.6, Blockhead 11.1 and OCOv2 2.03 are pinned this way, with their file IDs. No scenario uses a hand-made mod folder or a hand-copied OBSE plugin any more.
5. **Left for later:** `vibqa mods prune` to list and delete packages that no pin uses.

### Done when

- With the store deleted, `vibqa sweep --scenarios s_ocov2_races_and_ages` fetches, runs and matches Retail as in H-512 (0.01 to 0.30%).
- A second sweep makes no request to Nexus and reuses the golden.
- Changing one byte of a package stops the run. Changing a pin makes only that mod's goldens stale.
- Two workers starting together download once.
- Archives with `..`, absolute paths, links or an unlisted `.dll` are covered by tests, using a fake Nexus server.
- The key appears in no log, run summary, API response or process command line.
- The Settings page passes `tools/ui_check.py`.

## Not confirmed yet

- Whether files Nexus lists as `ARCHIVED` can still be downloaded. `OLD_VERSION` files can: Blockhead 8.0 to 11.0 were, on 2026-12-24.

## Where the hand-made files came from

| Files | Compared with Nexus |
|---|---|
| `mods\alivewaters\Data` | Same 268 files as `AliveWaters-6914.rar`, without its readme |
| `mods\ocov2\Data` | Same files as the 2.03 archive, apart from two `Thumbs.db` |
| `obse_retail\Plugins\Blockhead.dll` | **Not a Nexus release.** See [H-516](../issues/H-516/README.md) |

**API sources:** [v1 specification](https://api.swaggerhub.com/apis/NexusMods/nexus-mods_public_api_params_in_form_data/1.0) (sign-in, limits, status codes), [official client types](https://github.com/Nexus-Mods/node-nexus-api/blob/master/src/types.ts) (file fields), [v2 reference](https://graphql.nexusmods.com/) (v1 stays supported "for the foreseeable future"). Read 2026-12-24.
