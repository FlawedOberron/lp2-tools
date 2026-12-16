# Ambient occlusion + bounce light (screen space), 2026-11-23

Our own pass: the engine's uAmbientOcclusionFilter exists but nothing makes one and its shader (TSSSAO) is in none of
the 647 shader packages; the game can't compile shaders.

- src/mods/ssgi.cpp / ssgi.h / ssgi.hlsl.h (HLSL compiled at run time with d3dcompiler_47..42). DX11 only.
- Hooks on the immediate context vtable, only once first turned on: 12 DrawIndexed, 13 Draw, 20 DrawIndexedInstanced,
  33/34 OMSetRenderTargets(+UAVs), 53 ClearDepthStencilView. SsgiPresent from ui.cpp Present11, SsgiReset before resize.
- Scene = the scene-like target (colour + depth of one size, back buffer aspect, >= half its size) with most draws last
  frame (>= 30). Runs the first time it is taken off after half of last frame's draws. UNVERIFIED in game: if it runs
  too late (after fog / HUD) or never, read the pass list in the log (one 3D frame is logged: "the frame's passes").
- Depth (own copy if not readable, MSAA sample 0) + resolved colour -> half size linear depth -> AO + bounce RGBA16F ->
  2 depth-aware blurs -> blend (one, src alpha) onto the scene, RGB only (fog / DOF read the alpha). State saved/restored.
- Camera planes uCamera +0x24/+0x28 (order not known, min/max used), fov +0x30 (degrees or radians guessed by size),
  from viewport 0. Reversed depth is taken from the last depth clear value.
- Tuning (Run()): radius 120 cm, bounce 350 cm, fade 60-120 m, High 8x5 samples, Low 5x3; bounce 1.8 in the shader.
- Settings: json graphics.ambient_occlusion 0/1/2 (default 0), graphics.bounce_light; ConfigSetGraphics.
- Menu: Options > Network renamed Mod Settings, rows 6-7 (netmenu.as/.cpp, MsgOption 421-427, lp2NetSet 6th arg
  "x" or two digits). DX9 shows "DirectX 11 only".
- Tested off screen (Wine + Proton 32-bit DXVK, no window): 1x / 8x MSAA, readable / copied depth, normal / reversed;
  alpha untouched, the state checked afterwards is restored. Frame cost not measured.

Next: in-game test; then DX9 (its MSAA depth can't be read: needs INTZ / RESZ or its own depth pass).
