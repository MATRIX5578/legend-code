## New: Legend Engine (part 1) - make 2D games inside Legend Code
Press **Game Engine** in the top bar: a colour wipe, a loading screen, and you're in the engine.

- **Scene editor:** drag things around, resize from the corner, grid with snap, zoom with the wheel, right-drag to move the view, undo/redo, copy, delete.
- **Ready-made things:** Player (platformer or top-down), Solid, Coin, Enemy (patrols, stomp it), Goal, Moving platform, Sprite, Text (`{score}` `{lives}`), Camera.
- **Inspector:** name, position, size, layer, colour, image, and each thing's behaviour (speed, jump, lives, range...).
- **Scripts in Python** for any thing: `on_start`, `on_update`, `on_collide`, `on_key` - opened in the code editor.
- **Play (F5)** runs your game in its own window; the game's output and errors show under the scene. F1 in the game shows hitboxes and FPS.
- **Templates:** Platformer, Top-down, Empty. Your game saves by itself.
- pygame is installed for you the first time you press Play.

Tested: the engine plays its own games on Windows, Mac and Linux (the platformer is played to the win by the test).

Next parts: asset library and ready UI, sprite animation, AI inside the engine, export to .exe/.app, and simple 3D.

Already installed? It updates itself (Windows and Mac).
