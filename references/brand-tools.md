# Brand glossary, video inserts and social export

Available in this local Edvid installation. Adapted from agencia-digd/edvid commit 2175fe9.

## Glossary
Use a project-specific `<edit>/brand-glossary.json`; never assume another agency's brand.
Schema: {"replacements": [{"from": "confirmed misrecognition", "to": "correct name", "prev_any": ["optional preceding context"]}], "emph": ["important word"], "never_highlight": ["um", "que"], "flag_words": []}.
Replacements match one word; prev_any checks the previous three words. Do not guess corrections of prices, names or ambiguous speech. First run without --write and inspect the report. Apply only known/confirmed corrections. This changes captions, never spoken audio.

Run `uv run python helpers/caption_qa.py --transcript <edit>/transcripts/cut.json --captions <edit>/remotion/public/captions.json --glossary <edit>/brand-glossary.json`.
Add `--write` to apply; the original transcript gets a timestamped backup. Do not use source transcripts: times must belong to the approved final cut. With no glossary there are no brand substitutions.
For stacked captions, then run `uv run python helpers/caption_style.py --transcript <edit>/transcripts/cut.json -o <edit>/remotion/public/caption-cues.json --glossary <edit>/brand-glossary.json`.
`emph` prioritizes words; `never_highlight` excludes words and lines beginning with them from the colored serif highlight. This improves the existing stacked style; it is not a new visual style.

## Split-screen videos
New shortform projects accept local .mp4/.mov/.webm in splitInserts[].src as well as images. Put media in public/. Each insert starts at its own frame zero and loops muted for its window; the approved base video keeps its existing global clock and audio. Existing project templates are not upgraded automatically. Test window entry, exit and repeated inserts before delivery.

## Social copy
`uv run python helpers/encode_social.py <edit>/final.mp4` creates final-social.mp4 (1080x1920, H.264, AAC, Rec.709 tags). Use only a finished SDR Rec.709 vertical master. Horizontal media is padded, not cropped. Existing destinations are refused; choose a new name with -o. This is a second encode and may not always be smaller. Inspect duration, audio, image and file size before delivery.
