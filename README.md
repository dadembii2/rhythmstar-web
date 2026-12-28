# rhythmStar Web

Godot 4.8 single-threaded Web export of the rhythmStar prototype. The original Godot source is maintained in a separate repository.

- Play: https://dadembii2.github.io/rhythmstar-web/
- PC: hold Space and release to jump. Select songs with left/right.
- Mobile: hold and release. Landscape orientation recommended.

GitHub Actions reconstructs the WebAssembly engine from compressed parts, verifies every original export file by SHA-256 and deploys to GitHub Pages.

For local testing, run `python3 tools/assemble_site.py _site` and `python3 -m http.server 8080 --directory _site`. Start with a new destination directory.


## Post-deployment verification
`Verify deployed RhythmStar Web` runs after Pages completes, at 04:00/16:00 UTC,
and manually. It binds evidence to the latest successful Pages main commit,
verifies the published manifest and each export file before and after testing,
runs the existing full desktop/mobile portrait/mobile landscape play scenarios
against HTTPS (not loopback), and checks the browser-loaded JS/PCK/WASM hashes.
Performance measures cold/warm readiness and frame intervals in the same
runner, comparing the public build to its identical reconstructed local build.
The public readiness budget is 60s per run; at least 10 frames per sample,
median p95 per phase <= max(50ms, 2x local) and <= 250ms. These are CI
guardrails, not physical-device FPS targets. The original pre-deploy smoke
and SLICE-25 comparison remain mandatory and unchanged in scope.
Download `live-production-evidence-<run>-<attempt>`; require successful
validator and production jobs, exact web/source SHA, 3/3 smoke scenarios,
18 performance measurements, and both integrity results before source promotion.
No missing, skipped, stale, or failed mandatory evidence is accepted.
Human/critic gameplay and audio/visual review remain separate requirements.
