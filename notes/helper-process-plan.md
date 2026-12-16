# Helper process (2026-11-23, user asked: Steam client, map packages, crash dumps out of the game's 2 GB)

Stays 32-bit, in xlive_relay.exe: any separate process has its own address space, 64-bit adds nothing for these jobs; a 64-bit
dumper of a 32-bit game writes WOW64 dumps; a new file (+ steam_api64.dll) wouldn't be installed by players' current updater,
which only swaps xlive.dll and xlive_relay.exe. (mingw64 isn't installed here either.)

DONE, built + installed in both copies, UNTESTED IN GAME, uncommitted:
- xlive_relay.exe --worker <game pid>: relay/worker.cpp; game side core/worker.cpp; core/worker_proto.h (named shared memory + 4
  events, versioned; not pipes: an inherited handle would keep the relay's pipe open). Own process beside the network relay.
- Map unpacking: mods/unpack.cpp (moved out of packages.cpp), in the worker; falls back to in-process when no/old/killed/stuck
  helper. Log: "unpacked N files ... by the helper / in the game". Generated files, part sets, downloads, zip hashing: still in-process.
- Crash dumps (there were none, only the text log, which stays): ModCache\crash\crash-*.dmp, newest 5, at most 3 a session
  (the handler sees handled faults too). Also std::terminate. Not ERR08 (the game's own message box, no exception).
  xlive_worker.log also has the game's exit code. "mods": {"helper_process": false} turns it all off.
- Updater: the helper must carry this release's tag (xls-helper-tag:), else fetched again; no longer depends on network_app_id.
  make.sh checks the tag; install-xlive.sh now installs xlive_relay.exe too (the retail copy's was from 11-03).
- Tested under plain Wine with a harness: Battlegrounds identical to in-process, killed / old / missing helper, crash dumps.

STEAM CLIENT: measure first. Lobbies + P2P already run in the relay (Steam copy, app 480). Log lines "memory (before/after
SteamAPI_Init)" give what moving the rest could free. Reasons it may be little: Steam exes are SteamStub-wrapped (.bind), which may load
steamclient itself; the overlay is injected by Steam whatever we do. In-process Steam is needed for overlay calls
(ActivateGameOverlay*, invite dialog, GameOverlayActivated, gamepad text). Remaining to proxy: ISteamUser (voice), Friends, UserStats,
RemoteStorage, Utils, Apps, NetworkingSockets (~100 methods). Risk: Steam shows the overlay/achievements for the wrong process.
Decide from the numbers of a Steam run and a retail run. 2 GB measured on the user's Proton (11-17 log): WINE_LARGE_ADDRESS_AWARE isn't set.
