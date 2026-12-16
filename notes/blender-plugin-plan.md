# Blender add-on for character parts (started 2026-12-05)

Artist request: a Blender plug-in mapped like Switch Toolbox. Windows artist; Blender 4.2+ extension; self-contained.
Code: lp2-charedit/blender/ (lp2_character/, build.py, README.md). Uncommitted.

Decisions
- Handedness: the add-on flips on import/export. In Blender the character faces -Y and its left is +X; LP2 = (-100x, 100z, -100y),
  triangle winding reversed. Same rule as charedit.
- One writer: the add-on builds a charedit project dict and calls tools/export.py (now has configure(raw, data, image_loader)).
- No game data ships: Bake reads nativePC/arcXmlTmpPC/CustomParts/<bd|lg|hd|bk><series>.arc (rModels only) into the
  extension's user dir, then bake.py skeleton() + stock_mesh() (stock_mesh now also writes uvs).
- Layout: LPC_<id> collection (set props), LP2_rig (bones carry lp2_joint; others = custom, lp2_chain/lp2_radius bone props),
  body/head/back/legs part collections (part props), hand meshes named LHand_Grip.. RHand_Thumb = groups 200-207, LP2_reference.
- A body with only hand meshes is dropped (export.py replaces whole parts).

Done 2026-12-05 (headless Blender 5.2, Flatpak, isolated BLENDER_USER_RESOURCES):
- export.py refactor: charedit export byte-identical to before.
- Extension zip installs; bake (10 templates, 21 MB), New Character (2900, 2100), Add hands (no dupes), Check, Export.
- Readback: right hands at LP2 +X, left at -X; vertex counts and winding match the stock bd2900; chain + texture OK.
Not done / next
- Nothing tested in game; GUI not opened (panels untested by eye); Blender 4.2 not tested (only 5.2).
- Import an existing LPC set / stock part for editing (round trip).
- Textures from the material nodes instead of file paths; preview motions; weight checks UI.
- Ask the artist what "mapped like Switch Toolbox" means exactly.
