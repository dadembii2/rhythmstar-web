# rhythmStar Web

Godot 4.8 single-threaded Web export of the rhythmStar prototype. The original Godot source is maintained in a separate repository.

- Play: https://dadembii2.github.io/rhythmstar-web/
- PC: hold Space and release to jump. Select songs with left/right.
- Mobile: hold and release. Landscape orientation recommended.

GitHub Actions reconstructs the WebAssembly engine from compressed parts, verifies every original export file by SHA-256 and deploys to GitHub Pages.

For local testing, run `python3 tools/assemble_site.py _site` and `python3 -m http.server 8080 --directory _site`. Start with a new destination directory.
