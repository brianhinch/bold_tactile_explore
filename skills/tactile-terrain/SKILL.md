---
name: tactile-terrain
description: Build, edit, describe and check 3D-printable tactile terrain models and tactile sampler plates with the tactile-terrain MCP tools. Use when the user wants a tactile or 3D-printed map, terrain model, relief model, or touch-readable map of a place, wants to change one (exaggeration, crop, features, line sizes), wants to know what a model contains, or wants to calibrate their tactile profile with a sampler.
---

# Tactile terrain

The user may be blind and using a screen reader. Everything you report must be complete as text.
Never refer to images, previews, colours or "as you can see". Use headings and short lines; put
units on every number; give positions as mm from the south-west corner, north is the far edge.

## Workflow for a new model

1. `list_capabilities` if you haven't this session, to learn the provider, style and preset names.
2. `resolve_area` with the place or bbox. Read back the area in km, elevation range, and the
   feature counts, including named streams and lifts, so the user can spot missing or wrong data.
3. Confirm the build parameters back to the user in ONE line (area, scale, exaggeration, base,
   mode, feature filters, tactile profile) and wait for a yes or changes.
4. `create_model`. Report the analysis it returns: warnings first, each with its proposed fix.
5. Always `describe_model` and give the user its text. It is Markdown: an "Overview" in plain
   English first, then detailed sections under headings the user can skip between. Read the
   overview first, then offer the detail. Don't drop line courses, crossings or cross-sections
   from the detail; they are the map.
   The overview is built by rules and can read stiffly. When the user wants it more natural,
   rewrite the Overview (and the paragraph under any feature heading) in your own words, using
   only facts in the detailed text. Keep every number and name exact, add nothing the text does
   not say, and keep the headings so the sections stay skippable.
6. `check_print` before calling the model done. Report the file paths.

## Choosing lines

- `resolve_area` lists roads with each ref and the road it belongs to ("CR 56 = Baseline Road"),
  so you never have to guess a ref. Roads filter by `classes`, `include_refs`, `include_names`,
  `exclude_refs` and `exclude_names`. Exclusions are applied last.
- Before changing a filter, run `preview_features`. It says which lines each feature would keep
  and which it would leave out, with lengths, without building anything.
- Creeks: `min_stream_order` keeps streams of at least that order. `include_names` only adds
  exceptions below it, so on its own it restricts nothing. For named streams only, add
  `"named_only": true`. Roads take `named_only` too.
- A divided road shows as two parallel lines. `analyze_model` flags it and its fix sets
  `"merge_within_m"` in that feature's filter, sized from the measured gap. Apply that fix rather
  than guessing a distance, then check `update_model`'s "Line changes" for lost length.
- To check a change without reading everything, call `describe_model` with `brief: true`. It also
  accepts `sections`, and each cross-section height is followed by its real elevation.

## Dashed or solid lines

Lines are drawn dashed by default: each raised line becomes a row of small raised blocks.
Rivers and creeks are the exception and stay solid, so water reads apart from dashed trails and
roads. The block height, width, length and gap come from the tactile profile's `dashes` table. To draw
solid ridges instead, `update_model` with `{"style": {"line_render": "solid"}}`, and
`{"style": {"line_render": "dashed"}}` turns dashes back on. Setting
a line render on one feature overrides both for that feature: `"solid"` for one solid road,
or `"dashed"` to draw a river dashed. To change one block size, set it
under `style.overrides`, for example `{"style": {"overrides": {"dashes": {"height_mm": 1.0}}}}`.
`describe_model`'s tactile legend says which way the lines are drawn, with the block sizes.

## Editing

Use `update_model` with the smallest change. Say what changed in before → after form, then run
`describe_model` again if anything the user can feel changed, and `check_print`.
If `analyze_model` attaches a fix, offer it; apply it only when the user agrees.
Every edit keeps the previous spec, so you can always back out of a mistake.

- "Undo that", or you notice your own edit was wrong (for example a crop took too much, or a
  filter dropped something you needed): `update_model` with `{"revert_to": "last"}`.
- Further back: `model_history` lists every version and what changed between them; pick a number
  and use `{"revert_to": N}`. Reverting is itself undoable, because the state you leave is kept.
- Don't try to undo a crop by cropping the other way: `crop_percent` is relative to the current
  area, so it does not invert. Revert, then make the smaller change.
- A `features` change in a merge-patch replaces the whole list. Read `get_spec` first and send
  every feature you want to keep, or revert and try again.
- Tell the user you reverted and why, in one line.
- Give `update_model` a short `reason` for each edit; `model_history` shows it later, so a new
  session can see why a version exists.
- `update_model` ends with "Line changes": per feature length and line count before and after,
  and crossings. A WARNING there (length cut by more than 20%, or lost crossings) means revert
  and rethink unless the user wanted it.

## Printers

`list_capabilities` shows the printers. When the user mentions a new machine (a friend's
printer, say), use `set_printer`. A new one needs the bed size x, y, z in mm, the nozzle
diameter and the grid size, all from the user; ask for what is missing and never guess.
To change an existing printer send only the fields that change. `remove_printer` needs the
user's yes first. After adding a printer, offer to point a model at it with `update_model`.

## Defaults and rules of thumb

- Take printer, units and tactile profile from the user's config; don't invent sizes.
- Never put tactile sizes in your own words as fixed rules; they come from the user's profile.
- Vertical exaggeration: about 1–1.5× for mountains, about 3× for plains or gentle terrain. Let
  the relief analyzer's suggestion win if it disagrees.
- Creeks: filter by stream order and add named exceptions rather than lowering the cutoff.
- If the user hasn't printed a sampler yet, suggest `create_sampler` before a big print.
- If a tool says a data service could not be reached, tell the user plainly and offer to retry;
  `doctor` shows which services are reachable.

## Sampler

`create_sampler` then `describe_model` on it, and read out every row. The readout reveals which
pairs are identical, so suggest the user feels the plate first and writes down what they could
and could not tell apart before hearing the details. Ask them to report results by row and
sample number. In this version, turn their results into suggested profile edits and show them;
there is no automatic calibration yet. A sampler plate cannot be edited; make a new one.
