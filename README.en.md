<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/brand/hero-dark.svg">
  <img src=".github/brand/hero-light.svg" alt="blender-aaa-art-loop. Put the reference next to the render and fix what's off first. The built model of a boxy spaceship sits over its dotted reference outline, and only one nose edge that came out too short is marked in amber." width="100%">
</picture>

# blender-aaa-art-loop

[한국어](README.md) · [Skill text](skills/blender-aaa-art-loop/SKILL.md) · [Previewer details (Korean)](docs/previewer.md)

When I asked an agent to build Blender 3D assets (cockpits, ships, stations, props) and also handle sockets and exports in the same pass, the shapes kept falling apart. So I wrote an agent skill that keeps the art stage and the engineering stage completely separate. It comes with a previewer that stacks the reference image above the render so the agent can see what's off. It works the same in Claude Code, Codex and Antigravity.

## What's in here

| Path | What it is |
|---|---|
| `skills/blender-aaa-art-loop/SKILL.md` | The two-stage Art-First loop rules. Stage 1 is art only; sockets, export and baking wait for Stage 2. |
| `tools/blender-aaa-loop/hero_preview.py` | A Blender 4.5 previewer that writes `compare_side_by_side.jpg` (reference on top, render below). It's careful with integrated-GPU machines: it lowers its priority, caps render threads, renders one job at a time behind a lock and waits when free RAM is low. |
| `tools/blender-aaa-loop/tests/` | 6 unit tests and 5 integration tests for the previewer, plus fixtures |

## Getting started

You need Blender 4.5. To run the tests you also need Python and numpy.

```powershell
# 1) Install the skill (Claude Code shown here)
Copy-Item -Recurse skills\blender-aaa-art-loop $HOME\.claude\skills\

# 2) Put the previewer and a reference (target_ref_1080.jpg) in your working folder, then run
blender -b --factory-startup --python-exit-code 1 out/hero.blend -P hero_preview.py -- --mode cockpit --w 960 --h 540 --samples 32

# The Windows installer may not put Blender on PATH, so call it by full path
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 out\hero.blend -P tools\blender-aaa-loop\hero_preview.py -- --mode cockpit --out out --ref target_ref_1080.jpg
```

A fresh clone has no `out/hero.blend` and no reference. From the repo root you can build a tiny test scene and try it right away:

```powershell
# Tiny test scene + gradient reference. Arguments: <blend_out> <ref_out> <w> <h>
New-Item -ItemType Directory -Force out | Out-Null
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 -P tools\blender-aaa-loop\tests\make_fixture.py -- out\hero.blend out\target_ref_1080.jpg 960 540

# Run the previewer on that scene (pass the reference with --ref)
& "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 out\hero.blend -P tools\blender-aaa-loop\hero_preview.py -- --mode cockpit --out out --ref out\target_ref_1080.jpg --w 960 --h 540 --samples 8
```

Use `--mode exterior` for ships and stations. You get `out/preview_1p.png`, `out/preview_34.png` and `out/compare_side_by_side.jpg`. Results from the previous run aren't deleted; they're kept as `*.prev.*`.

If the reference image is missing, the tool stops with exit code `3` before it renders anything. A run that didn't produce a comparison board counts as a failure. The other exit codes and the environment variables are in [docs/previewer.md](docs/previewer.md).

## How it works

```mermaid
flowchart LR
  A[One reference image] --> B[Stage 1 shape, lighting, materials]
  B --> C[hero_preview.py]
  C --> D[Comparison board compare_side_by_side.jpg]
  D -->|fix what's off, go again| B
  D -->|passes by eye| E[Stage 2 sockets, export, bake]
```

Stage 1 is about shape, with no numeric audits. The agent opens the board itself, compares the reference on top with the render below and goes through at least 3 to 4 rounds of fixes. Only a `.blend` that the lead has looked at and passed moves on to Stage 2, where it gets sockets, a GLB/FBX export and baking.

## What it doesn't do

- Pass or fail is decided by eye, by a person or the agent. The previewer only builds the board and doesn't score anything.
- Lowering priority, pinning cores and the render lock only kick in on Windows. On other systems it just sets the thread count.
- The previewer targets Blender 4.5 (EEVEE Next), and the integration tests run on 4.5.
- The node names in the skill text (`oldlap`, `귀제비`) and the worker commands match my own setup. Change them to fit yours.
- There's no CI. You run the tests yourself.

## Tests

```powershell
python -m unittest discover -s tools/blender-aaa-loop/tests -v
```

The 6 unit tests run without Blender (numpy is required). The 5 integration tests need a real Blender 4.5 and are skipped if it isn't found. Set the `BLENDER_EXE` environment variable to point at a different Blender executable.

## More

- [docs/previewer.md](docs/previewer.md) (Korean): options, outputs, exit codes, the PC safeguards and their environment variables, test layout
- [skills/blender-aaa-art-loop/SKILL.md](skills/blender-aaa-art-loop/SKILL.md): the full two-stage rules

## License

Released under the [MIT License](LICENSE).

<sub>Made by [Gwijebi](https://wndi1130-dot.github.io/).</sub>
