# Custom emotes (2026-11-29)

The game calls emotes "Custom Appeal". Tool: lp2-tools/lp2emotes.py (table, flags); emote_table.json.

## Found (DX11 Steam addresses; port with sigport.py)
- Emote id: u8 0-119 (checks "< 0x78" / "0x77 <"). id -> motion: FUN_00c56950, table 0x15234d0 (8 bytes: u16 motion,
  u16 0, char* Japanese description); out of range -> 0x740. Motion 0x7NN = bank hmf8_7000 slot NN (0x40-0xdb used;
  bank has 220 slots, 40 empty; slot space to 0xff).
- Loop: FUN_00c56970: ids 0x53-0x56 (Superhero "left" variants) play with flags 0x110d instead of 0x100d.
- Customize preview: uIdCustomize (DX11 vf at 0xee9xxx): +0x2e0 selected id, +0x2e4 scroll, +0x2e8 category;
  play: FUN_00897a10(0, motion, 1.0, ..., 0x100d|0x110d); motion 0x758 (Spin) special-cased.
- Categories: 7, counts DAT_016336a0 {25,15,13,17,19,16,15}, first-1 DAT_016336b8, names DAT_0163356c = MsgMyPage
  255-261. Emote name = MsgMyPage 267 + id; DUMMY spares 262-266 (categories), 387-396 (names); 397+ other texts.
- Owned: 128 bits at sGame (DAT_018520c0) +0x509c8, MSB first (ids 120-127 have bits, unused).
- Equipped: cPlayer (player info, game+0x28[p]) +0x49c u8[8]; vf15 get / vf16 set (slot < 8).
- Motion flags (LMT header 0x150: blocks at +0x30/+0x78/+0xc0/+0x108 = u16 remap[32], u32 count, u32 offset ->
  (u32 bits, u32 frames) runs). Block 0 bits (names from DX11 0x9b48b0): 0x100000 OPEN_RIGHT_HAND,
  0x200000 GOODJOB(thumb)/0x400000 OPEN/0x800000 FIST/0x1000000 VICTORY/0x2000000 POINT _LEFT_HAND, 0x4000000
  WEAPON DISP OFF, 0x8000000 BLEND_CUT, 0x10000000-0x80000000 CANCEL_LV4-1 (stock emotes carry 0xf0000000).
  The game's LEFT hand = the character tool's +X hand. Block 2: one-frame pulses (sounds / effects via remap ids).

## Built (uncommitted, untested in game)
- lp2-charedit Emotes tab (tab 5): stock browser by category with preview (hands follow the flags, stock and
  imported part meshes), "Start from this", custom emote doc .lp2emote (name, category stock/new, lore 0-2, loop,
  frames at 30 fps, per-frame flags), hand/weapon strip + range editor, glTF export/import of the motion on the
  reference skeleton (round trip exact; via Blender exact at 30 fps, ~7 deg at 24 fps).
- bake.py: data/emotes.json + data/emotes/<id>.json (`bake.py --emotes`).
- Headless checks: `--emote-roundtrip ID OUT.glb`, `--emote-compare ID GLB`, `--emote-test OUT.lp2emote`.

## Network (RE 2026-11-29, DX11 Steam addresses)
- Wire: each player's 8 equipped emote ids travel as raw u8s in the game's own lobby player record:
  sNetRuleMediator (DAT_01852850) "Personal Info" records, base +0x148, stride 0x7c; "Custom Appeal" u8[8] at
  record +0x52 (sNet +0x19a + p*0x7c), next to "Custom Parts" (+0xc) and "Custom Weapon R/L" (+0x48/+0x4d)
  (property list in FUN at 0082.c ~3638, sNetRuleMediator::vf3).
- Receive: FUN_00f8cce0 fills cPlayer[p] (sGame+0x28[p]) mCustomAppealData (+0x49c) via cPlayer::vf16: remote
  players from that record, UNCHECKED; the local player from the save's equipped list sGame +0x501d8. (Exception: a
  mode with sGame+0x256 == 0 && +0x8174 == 0xe uses a built-in list for player 1.)
- Spawn: FUN_008fb130 copies cPlayer vf15 (slots 0-7) into the uHuman with uHuman::vf506 -> uHuman +0x24c2 u8[8]
  (only when human +0x1f == 1).
- Play: uHuman state byte +0x1a = 0xf..0x16 -> vf573..vf580 (uHuman::vf94 dispatch) -> vf507(slot): motion =
  vf508(slot) (= table[+0x24c2[slot]], id > 0x77 -> 0x740), loop if id 0x53-0x56 (flag 0x100), play via vf 0x38c;
  in state +0xcd0 == 3 some motions also call vf 0xaa4 (0x747/0x74a/0x74c/... voice/effect ids).
  So peers replay an emote BY SLOT from their copy of the sender's ids (inferred: the action state is synced, the
  ids come from the record). Confirm with a log line on vf507 (local + remote) in the first online test.
- Stock clients and ids >= 120: vf508 -> motion 0x740 = emote 0 "Move In!"; names MsgMyPage 267+id stay in range
  (841 messages; 267+255 = 522). No crash path found.
- 120-limit checks (DLL work list): FUN_00c56950, uHuman::vf508; ownership FUN_007de960 (set) / FUN_007de990 (get,
  hook: true for ours) / FUN_007e6f90 / FUN_007f9d80 / FUN_007fd2a0 (loops); FUN_007f9080 = "all emotes" award
  (17 excluded ids at DAT_017450b0; keep at 120); Customize lists FUN_00ef37e0, FUN_00efd850, FUN_00efdaa0,
  FUN_00ee6dd0; FUN_00f08e50, FUN_00f0add0, FUN_00f180a0, FUN_00e88c80 (not identified yet).

## Sync design (from the above)
- Wire stays stock: the record carries a FALLBACK stock id per slot (the emote's "base", chosen in charedit), so
  stock clients see a sensible stock emote, never "Move In!". Patch our outgoing record (find the writer of +0x52
  for the local player).
- Member data "emotes": "1;<slot>=<hash>" per custom slot (+ ";l.<hash>=<lore>"), like "parts".
- Receiver: after FUN_00f8cce0, for each remote player with "emotes" entries, rewrite cPlayer[p]+0x49c[slot] to a
  LOCAL id (120-255, one shared local registry: ours + downloaded) whose motion is loaded in a local hmf8_7000
  slot; missing -> fetch (TransferFetch, ModCache\emotes\remote\<hash>), keep fallback until it arrives; lore
  filter -> keep fallback. No per-peer id space on the wire.
- Save: keep the save's equipped list stock (fallback ids); our own custom choices in a sidecar (like parts), so
  removing the DLL leaves a clean save.
- Local ids >= 120 need motion slots: hmf8_7000 has 40 empty of 220 + 0xdc-0xff = 76 (check the bank's real
  free slots when writing the appender).

## Next
1. (done, see Network) confirm slot replay with a vf507 log line online.
2. LMT encoder (lp2-tools): frames + flags -> motion blob with relocatable offsets (tracks, keys, flag runs).
3. Package: LPE_<hash>/ emote.json (name, category, lore, loop, hand flags) + motion blob; charedit Export.
4. DLL: append motions to hmf8_7000 on load (patch the file bytes like the message files), ids 120+ (FUN_00c56950,
   loop check, the "< 0x78" checks, ownership = always for ours), names/categories as MsgMyPage messages, the
   Customize Flash list (not looked at yet), new categories.
5. Sync: same as parts (member data hash list, TransferFetch, remote cache), map remote ids/slots per peer; stock
   clients: fall back to a stock emote.
