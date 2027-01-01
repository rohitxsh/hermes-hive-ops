# Large architecture diagrams

For a full technical diagram with many components, trust boundaries and numbered flows. For a small flow use a ```mermaid block with `md-pdf` instead.

## Steps

If a diagram of this system exists in `~/artifacts` or the scratch folder, start from it: go to its generator script, or take the data and drawing code from the published HTML (the script in scratch is pruned, the page is kept). Then read only what changed since the commit it names, and do the checks below in full.

1. **Read before drawing.** Entry points, process start-up, routes, database schema, the isolation or permission code, the threat model, the design documents and their later decision comments, and the open tickets and pull requests. Take limits, names and versions from the code; documents lag behind it.
2. **Fix the skeleton.** Columns in the direction a request travels (clients, server, worker, engine or outside services). One frame per process, a different frame colour for privileged parts, a dotted frame per OS user or trust boundary. Under it a strip of three panels: numbered steps of one main flow, gaps, things around the core.
3. **Keep content as data.** One small generator script holds the boxes, lines and arrows of every variant and writes the pages: one static page per picture, plus one page with tabs. A wording fix is then one edit, and all pages stay the same.
4. **Let CSS place the boxes and JavaScript draw the arrows.** Use a grid with fixed column widths and about 96 px gaps for the arrows, then draw an SVG overlay from the real positions of the boxes. Hand-set coordinates break with every text change.
5. **Publish.** Each picture: `publish-artifact <page>.html --png-only --selector '#<id>'`. Then the tabbed page once for the HTML file; leave its PNG out of the reply, it repeats the first picture.
6. **Check** (below), fix, publish again, and check the new files.

## Canvas

- A 1920 px wide element with 14 px text gives a 3840 px wide PNG of about 1.5 MB, readable when opened at full size. Tell the reader to open it at full size: the inline preview is too small to read.
- Static pages must not hide overflow, or the picture is cut at the 1200 px viewport.
- On the tabbed page, scale the canvas to the window with `transform: scale(k)` and `transform-origin: 0 0`, and set `margin-bottom: (k-1) * height` so no empty space is left. Divide every `getBoundingClientRect` value by `k` before drawing, and draw again when a tab is shown: a hidden panel has no size.

## Arrows

- Define an arrow as from-box, side, position along that side, to-box, side, position, label, step numbers. Route it horizontal, vertical, horizontal through the gap between columns.
- Several arrows that rise through one gap: the lower the source, the closer its vertical part is to the target column. This nests the lines instead of crossing them. Keep each vertical part off frame borders, or it looks like part of the frame.
- Long routes that skip columns go through a free channel under the columns, one height per line.
- Put a label below the first horizontal part, or in the middle on a background-coloured rectangle. Text on a bare line is hard to read.
- Never route through a box. If the direct way is blocked, leave from another side.
- Number the arrows with the steps of the flow panel instead of writing long labels.
- Line style carries status too: solid for built, dashed for planned.

## Wording

- Lines of at most about 12 words, 2 to 4 per box, naming what the part does and its real limit.
- Take each planned line's status from the ticket and from the list of open pull requests, drafts included: a ticket labelled planned may already have a draft or parked pull request, and a ticket that only asks for a design is not yet a decision to build. Say "parked" or "needs a design first" in the line.
- Call the planned picture what the reader called it ("final version"). "First release" or a date promises a scope that the tickets may not state.
- Mark status on every line that differs. A whole process that is planned needs the mark in its subtitle as well, or its frame looks built.
- Give notes that are neither built nor planned ("later, outside this release") a neutral mark, not the one for built.
- Do not state an agreed plan as in effect. Licence terms, deployments and support for a device are the usual mistakes.
- Name the commit, the date and the sources at the bottom.

## Checks

- Compare the boxes and actors of the two pictures: everything in the first must be in the second, or be left out on purpose. One that silently disappears reads as a removed feature.
- Look at the whole PNG for structure, then zoom with the `region` option of the vision tool on each half: the full picture is shrunk for viewing, which hides text collisions and thin lines.
- After any change to viewport, overflow or scaling, check the right edge of the picture first.
- In a browser script on the tabbed page: only one panel visible, each control works by mouse and keyboard, no script errors, no `NaN` in the arrow paths, and no box whose `scrollWidth` or `scrollHeight` is larger than its visible size. Run it at 1440 and 1920 px width.
- Compare the commit named in the picture with the current head of the main branch just before sending.
