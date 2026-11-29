# What Philibert can do in each app today

Step 1 of the handbook work (see PHIL_ROLE.md). Read from the code on 2026-11-29 (Philibert
8a8608b). It describes what exists; nothing here is built yet. The gaps feed the guides, the quiz and
the work list.

## Philibert's tools in its own chat (on a drive)

Its tool list is TOOL_SCHEMAS + AGENT_TOOL_SCHEMAS, less PORTABLE_DROP_TOOLS.

| Kind | Tools | Asks first? |
|---|---|---|
| Files on the PC | list_dir, read_file, search_files | no |
| | edit_file, write_file, run_script | yes |
| This computer | computer_info | no |
| Web (off while the Internet switch is off) | web_search, web_fetch | no |
| Its own browser | browser_open, browser_read, browser_find, browser_see | no |
| | browser_click, browser_type | yes, every time |
| Memory and notes | memory_search | no |
| App tools | band_info, teach_info | no |
| | band_save, publish_app | yes |
| | generate_image (only once Image Generation is set up) | no |
| Working | update_plan, ask_user | no |
| Coding leftovers | find_definition, find_references, design_review | no |

**Not on a drive:** run_shell, install_app, gui_action (mouse and keyboard), screen_capture,
hidden_desktop, resolve_app, delegate, list_specialists. The device tools come back only in a phone
chat whose phone has the Philibert app connected.

**Memory is already automatic:** extract_memory_from_conversation saves facts after a chat, into
the vault's AI Memory folder. The animation hooks in here.

## The apps

Three ways an app connects to AI today.

**A. Philibert can use the app from its chat (a tool exists)**

| App | Tools | What is missing |
|---|---|---|
| Band Manager | band_info, band_save | Several bands (nd_bands): which band the tools act on |
| Yo Teach | teach_info | Read only. No writing, no summary or document from the chat |
| Notes / Memory Vault | memory_search (writes go through write_file) | No note tool of its own: create, append or link a note in the vault |
| Image Generation | generate_image | Fine as is |
| Desktop (Full edition) | publish_app | Fine as is |

**B. The app calls a model itself, inside the app; the chat cannot reach it**

| App | AI inside the app | Guide |
|---|---|---|
| Yes Chef! | Help questions (ask), photo check (evaluate), import | guides/yeschef.md |
| Android Bully (TubeLoader) | Fixes install problems (assist) | guides/tubeloader.md |
| TabCrafter (+ Audio Splitter) | Questions about a tab (ask) | none |
| Yo Teach | Class and day summaries, documents | none |
| SpaceMap | Explains what a folder is (explain) | none |

**C. No AI connection**

Files, Retro Vault, Group Board, gig calendar and scheduler, Feedback Shooter, Model Manager,
Control Panel and Trash, Sync, the phone app (its chat has the PHONE_TOOLS set), and handing a job
to Philibert Code.

## Gaps against the role

1. **Opening things:** no tool opens an app, a window, a file in its app or a folder in Explorer. "Open
   my recipes" cannot be done. This is the basis of "controls your PC".
2. **Reminders and alerts:** nothing in the chat sets a reminder or raises an alert. The only
   reminders are Band Manager's table. The role asks for both, coming on their own.
3. **Apps in group B and C are invisible to the chat:** Philibert cannot find a recipe, look at
   free space in SpaceMap, add an event to the calendar or post to the Group Board.
4. **No control switches yet:** asking first is per tool (TOOL_TIERS), not per kind of action the
   user can toggle.
5. **Internet is off by default** in today's design; the role turns it on, with an offline mode.
6. **Guides exist for 2 apps,** and they are read only inside those apps, not by the chat.

## Suggested order

1. Quiz first: it measures today's tools and shows which gaps hurt most.
2. Guides for group A, read by the chat.
3. New tools, one app at a time, each with its guide and quiz section (the app rule):
   open_app / open_item, reminders and alerts, a notes tool, then the group B and C apps.
