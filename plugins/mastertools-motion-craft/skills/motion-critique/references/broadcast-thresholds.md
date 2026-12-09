# Broadcast check thresholds and sources

The numbers behind `scripts/broadcast_check.py` and the Broadcast pass, with a source for each and a label (sourced or judgement). Researched Nov 6, 2026. Where a row says unverified, treat it as such.

Target: HD 1920x1080, 29.97 / 59.94 fps, US sports broadcast, Ofcom/UK as stricter reference.

How sources were read: ITU-R BT.1702-3, SMPTE ST 2046-1 and EBU R 95 were downloaded and read in full text (primary). Ofcom's own site returned HTTP 403 (Cloudflare) to curl, WebFetch and the browser pane, so Ofcom's PSE guidance note was NOT read directly. Ofcom values below come from a blog that reproduces the note and from search snippets of Ofcom's legacy PDF; they are labelled "secondary". BBC subtitle guidelines also could not be fetched; BBC figures are secondary.

## 0. Common assumptions that are wrong

- Latest BT.1702 is -3 (11/2023). It supersedes -0 (2005), -1 (2018), -2 (2019).
- BT.1702-3 contains NO red-flash formula and NO 341x256 window. It says "Irrespective of luminance, a transition to or from a saturated red is also potentially harmful" and Annex 3 says more explicit saturated-red definitions "will also be required". The R/(R+G+B) and (R-G-B)x320 formulas come from W3C/WCAG drafts and the Harding/Trace lineage, not from ITU or (as far as I could see) Ofcom.
- The 341x256 window is a WCAG convenience for web content at 1024x768, not a broadcast rule. Broadcast rules say 25% of the displayed screen area.
- BT.1702-3 now has an HDR branch (Michelson 1/17 above 160 cd/m2). Not relevant for SDR HD.

## 1. Photosensitive flash limits

### 1a. Flash definition and thresholds

| Value | Exact wording or short paraphrase | Source URL |
|---|---|---|
| Flash | "a pair of opposing changes in luminance (i.e. an increase in luminance followed by a decrease, or a decrease followed by an increase)" | https://www.itu.int/dms_pubrec/itu-r/rec/bt/R-REC-BT.1702-3-202311-I!!PDF-E.pdf (Annex 1, Guideline 1) |
| 20 cd/m2 difference, darker below 160 | "When screen luminance of the darker image is below 160 cd/m2, a potentially harmful sequence of flashes occurs where there is a difference of 20 cd/m2 or more between the screen luminance of the darker and the brighter images ... applicable for both SDR and HDR" | same |
| Darker image at or above 160 (HDR only) | "difference of more than 1/17 Michelson contrast", Michelson = (LHIGH - LLOW)/(LHIGH + LLOW). "applicable for HDR programmes only" | same |
| Continuity check | 1/17 = ((160+20) - 160)/((160+20)+160), so no discontinuity at 160 (Note 6) | same |
| Reference code values (SDR, 10-bit) | 10-bit code 400 = 20.1 cd/m2; code 863 = 160.4 cd/m2 (Fig. 3 notes) | same |
| Ofcom/ITC version | Darker image below 160 cd/m2 and difference of 20 cd/m2 or more is harmful; 160 cd/m2 corresponds to 631 mV luminance (search snippet of Ofcom legacy PDF; secondary, unverified) | https://www.ofcom.org.uk/__data/assets/pdf_file/0021/16248/gn_flash.pdf (403 to my tools) |
| Not Ofcom/ITU: WCAG variant | "pair of opposing changes in relative luminance of 10% or more of the maximum relative luminance (1.0) where the relative luminance of the darker image is below 0.80" | https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html |

### 1b. Rate and area

| Value | Exact wording or short paraphrase | Source URL |
|---|---|---|
| Rate | "more than three flashes (i.e. six changes in luminance as described above) within any one-second period" is not permitted (when also over the area limit). Isolated single, double or triple flashes acceptable. | BT.1702-3 PDF above |
| Spacing exemption | Flashes whose leading edges are separated by 360 ms or more (50 Hz) or 334 ms or more (60 Hz) are acceptable "irrespective of their brightness or screen area" | same |
| Area | "the combined area of flashes occurring concurrently occupies more than 25% of the displayed screen area" (both area AND rate must be exceeded to violate) | same |
| "Displayed" area | Note 4: overscan on modern domestic receivers assumed 3.5% to +/-1% of overall picture width or height (BT.1848-1) | same |
| Fast cuts | "Rapidly changing image sequences (for example, fast cuts) are provocative if they result in areas of the screen that flash, in which case the same constraints apply as for flashes." | same |
| Duration caution | A sequence of flashing lasting more than five seconds "might constitute a risk even when it complies" | same |
| Ofcom area | "more than 25% of screen area" (stripe-pattern wording seen via blog; flash area equivalent not read directly) | https://www.hellocatfood.com/potentially-harmful/ (secondary, reproduces Ofcom Annex 1) |
| 341x256 | "using a 341 x 256 pixel rectangle anywhere on the displayed screen area when the content is viewed at 1024 x 768 pixels will provide a good estimate of a 10 degree visual field" ; WCAG area test is 25% of a 10 degree field (0.006 steradians). WCAG only. | https://lists.w3.org/Archives/Public/w3c-wai-gl/2007OctDec/0042.html (2007 draft); https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html |

Frame arithmetic (derived, not a source claim): at 59.94 fps, 3 flashes = 6 luminance changes in 1 s; 334 ms is about 20 frames at 59.94 and 10 frames at 29.97.

### 1c. Red flash

| Value | Exact wording or short paraphrase | Source URL |
|---|---|---|
| ITU | "Irrespective of luminance, a transition to or from a saturated red is also potentially harmful." No formula. Annex 3: "more explicit definitions and detection criteria will also be required in specifying guidance on the use of saturated red colour." | BT.1702-3 PDF |
| WCAG 2007 draft formula (as written) | "for either or both states involved in each transition, R/(R+ G + B) >= 0.8, and the change in the value of (R-G-B)x320 is > 20 (negative values of (R-G-B)x320 are set to zero) for both transitions. R, G, B values range from 0-1 as specified in 'relative luminance' definition." | https://lists.w3.org/Archives/Public/w3c-wai-gl/2007OctDec/0042.html (working-group draft, 2007-10-31) |
| WCAG 2.2 current working definition | Saturated red: R/(R+G+B) >= 0.8 plus a chromaticity difference of more than 0.2 in CIE 1976 UCS, sqrt((u'1-u'2)^2+(v'1-v'2)^2). The (R-G-B)x320 clause was not present in the text my fetch returned. | https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html |
| Red flash rate | Same as general flash: no more than three red flashes in any one-second period (WCAG option 1) | same |

Contradiction: the two formulas differ (2007 draft uses (R-G-B)x320 > 20; WCAG 2.2 uses u'v' > 0.2). Neither is a broadcast standard. I could not confirm that Harding FPA documents either formula; HardingFPA data sheet exists at https://www.hardingfpa.com/assets/Downloads/WEB Harding Data Sheets_HardingFPA.pdf but I did not read it.

### 1d. Code value to luminance

| Value | Exact wording or short paraphrase | Source URL |
|---|---|---|
| SDR peak white | "SDR pictures are assumed to be displayed with peak white corresponding to a screen luminance of 200 cd/m2" (HLG 1000, PQ 10 000) | BT.1702-3 PDF (Note 3, Annex 2) |
| Transfer | Table 1 SDR column follows BT.1886 (gamma EOTF); 940 (10-bit) = 200.00 cd/m2, 520 = 41.74, 720 = 99.91, 400 = 20.06 | same |
| Code to V | "For content mastered per Rec. ITU-R BT.709 10-bit digital code values (D) map to V as per the following equation: V = (D - 64)/876." | same |
| 8-bit equivalent | Not stated. Derived: V = (D - 16)/219. Code 100 about 20 cd/m2, code about 216 about 160 cd/m2 (derived from the 10-bit values divided by 4). | derived |
| Luma coefficients 0.2126/0.7152/0.0722 | Not in BT.1702-3; those are BT.709 / WCAG relative-luminance coefficients, I did not fetch the text | not found in fetched sources |
| Note | Table values do not equal pure 200*V^2.4 exactly (e.g. V=0.5 gives 37.9 vs table 37.48), consistent with BT.1886 including a black-level term. Use the table or BT.1886 formula, not plain gamma 2.4, if you want to match. | derived check |

## 2. Pattern risk

| Value | Exact wording or short paraphrase | Source URL |
|---|---|---|
| Definition | "light and dark pairs of clearly discernible stripes in any orientation ... parallel or radial, curved or straight ... rows of repetitive elements such as polka dots." More likely harmful if the stripes "change direction, oscillate, flash or reverse in contrast" | BT.1702-3 PDF, Guideline 2 |
| Stripe count (informative) | "more than five light and dark pairs of clearly discernible stripes in any orientation" | BT.1702-3 Attachment 1 to Annex 1 (informative, "used by some administrations") |
| Area, stationary | stripes stationary and pattern occupies more than 40% of displayed screen area | same |
| Area, moving | stripes change direction, oscillate, flash or reverse contrast and pattern occupies more than 25% of displayed screen area | same |
| Contrast | Luminance difference between dark and light bars same as flash criterion (20 cd/m2 when darker below 160) | same |
| Exempt | Patterns that "obviously flow smoothly across, into, or out of the screen in one direction" are exempt | same |
| Ofcom | More than five light-dark pairs; stationary over 40% of displayed screen; changing over 25%; darker bars below 160 cd/m2 and differing by 20 cd/m2 or more (secondary, matches ITU) | https://www.hellocatfood.com/potentially-harmful/ |

## 3. Safe areas

| Value | Exact wording or short paraphrase | Source URL |
|---|---|---|
| SMPTE ST 2046-1:2009, 1080 | "The Safe Action Area for 1920 x 1080 formats shall be 93% of the width and 93% of the height of the Production Aperture (1786 x 1004). The Safe Title Area ... shall be 90% of the width and 90% of the height ... (1728 x 972)." Same 93/90 for 1280x720. | https://pub.smpte.org/doc/st2046-1/20091123-pub/st2046-1-2009.pdf |
| Older 4:3-era | RP 218 Safe Title Area is "80% of the width and 80% of the height"; older action safe 90% (RP 218 Annex B / RP 27.3, derived from late-1950s CRT research per ST 2046-1 intro). The 90% action value is from search result commentary, ST 2046-1 itself names RP 218 80% title explicitly. | same (note in section 5) |
| Which applies to HD 16:9 | ST 2046-1 93/90. The 80% title value survives only because "All versions of CEA-708 reference the SMPTE RP 218 Safe Title Area ... 80%", so US consumer receivers place closed captions in the 80% box. | same |
| EBU R 95 | "The action safe area is 3.5% and the graphics safe area is 5%, at the top, bottom and lateral parts of the image." Equivalent to 93% / 90% of width and height (derived). Re-issued 2017 (header lists revisions 1999, 2000, '08, '15, '16, '17). | https://tech.ebu.ch/docs/r/r095.pdf |
| 16:9 on 4:3 | SMPTE RP 2046-2 uses 90/90 for protecting alternate aspect ratios (secondary, search summary) | https://pub.smpte.org/latest/rp2046-2/rp2046-2-2009.pdf (not read) |

Pixel box at 1920x1080 (from ST 2046-1): action 1786x1004, title 1728x972. Margins: title safe is 96 px left/right, 54 px top/bottom (derived: (1920-1728)/2, (1080-972)/2).

## 4. Read time for on-screen text (subtitle standards borrowed for graphics)

None of these is a rule for motion graphics. They are captioning/subtitle reading-rate standards, used here as a proxy for how long text must stay up.

| Value | Exact wording or short paraphrase | Source URL |
|---|---|---|
| DCMP | Not to exceed 130 wpm (lower level), 140 wpm (middle), 160 wpm (upper). Words counted, including speaker IDs and sound effects. Rate ignored for quotations. Background music under 5 seconds not captioned. Technique: borrow 15 frames before or after audio. | https://dcmp.org/learn/captioningkey/601 |
| Ofcom Code on TV Access Services | Speed "should not normally exceed 160 to 180 words per minute" for pre-recorded; above 200 wpm "hard for many viewers to follow" for live. (Search-snippet quote of Ofcom code, A4.19; not read directly.) Ofcom's 2024 statement proposed replacing specific speeds with a sync principle; not confirmed adopted. | https://www.ofcom.org.uk/__data/assets/pdf_file/0037/179956/tv-access-services-code.pdf (403); https://www.ofcom.org.uk/siteassets/resources/documents/consultations/category-1-10-weeks/264291-ensuring-the-quality-of-tv-and-on-demand-access-services/associated-documents/statement-on-ensuring-the-quality-of-tv-and-on-demand-services.pdf?v=356711 |
| BBC rate | 160-180 wpm, about 0.33 to 0.375 s per word. Secondary, unverified. | https://clevercast.com/bbc-subtitling-guidelines |
| BBC minimum duration | "about 0.3 seconds per word" (4 words = 1.2 s). Secondary. Not confirmed: a common "min 1.5 s". One source ties 1.5 s to the minimum GAP between subtitles, not duration; archived BBC online guidelines V1.1 say gap "minimum of one second, preferably a second and a half" (secondary copy). | https://studylib.net/doc/18235197/bbc.co.uk-online-subtitling-editorial-guidelines-v1.1 ; https://nanopdf.com/download/bbccouk-online-subtitling-editorial-guidelines-v11_pdf |
| Conflicting BBC figure | Archived BBC online V1.1: normally not over 140 wpm for pre-recorded, 180 only exceptionally. | same archived copy (secondary) |
| FCC | 47 CFR 79.1(j)(2): four quality attributes (accuracy, synchronicity, completeness, placement). No words-per-minute figure found. | https://docs.fcc.gov/public/attachments/fcc-14-12a1.pdf (not read) |

## 5. Defaults for the script

**What the script uses.** This table is the research proposal. Where `scripts/broadcast_check.py` differs, the script wins and this note says so:
- Read time: 160 words per minute (the conservative end of the 160–180 range), floor 1.0 s, counting every word on screen at once.
- Red flash: reported as pass or fail, not warn, and labelled as a W3C draft rule.
- Luminance: 8-bit full-range RGB on the BT.1886 curve (gamma 2.4, 200 cd/m² peak). Limited-range RGB sources read slightly off. Scene-linear EXR is encoded with the sRGB curve on decode.
- Flash: counted per cell on a 160 x 90 grid; a window fails when more than 25% of the cells each make more than 3 flashes. Scrolling high-contrast stripes over 25% of the screen can count as flashing at each spot.
- Pattern: horizontal and vertical stripes only. Smooth one-way flow (a shift under half the stripe period) is held to the 40% still limit rather than exempted.
- Interlaced sources are measured frame by frame, not per field. The stricter UK 5 s sequence warning is not implemented.

| Parameter | Proposed default | Basis |
|---|---|---|
| Flash luminance delta | 20 cd/m2 when darker < 160 cd/m2 | sourced (BT.1702-3) |
| SDR luminance model | 200 cd/m2 peak, BT.1886 EOTF, V=(D - 16)/219 at 8-bit limited range, luma from Rec.709 coefficients | peak and EOTF sourced; 8-bit mapping and coefficients judgement (derived) |
| 8-bit equivalents | 20 cd/m2 at about code 100; 160 cd/m2 at about code 216 | judgement (derived from sourced 10-bit table) |
| Dark-above-160 rule | Skip for SDR (HDR-only) | sourced |
| Max flashes | Fail if more than 3 flashes (6 opposing changes) in any 1.0 s window | sourced |
| Flash area | Fail only if flashing region exceeds 25% of full 1920x1080 frame | sourced; measure on whole frame, not the safe area, judgement |
| Area measurement | Whole-frame fraction, optionally also sliding 341x256-equivalent window scaled to 1920x1080 (about 640x480?) as a stricter check | judgement; window scaling is mine, WCAG 341x256 is for 1024x768 web only |
| Spacing exemption | Pass if flash leading edges at least 334 ms apart (US 60 Hz) | sourced |
| Red flash | Flag any transition to/from saturated red: R/(R+G+B) >= 0.8, and (R-G-B)x320 change > 20 (neg set to 0); report as warn, note formula is WCAG-draft not broadcast | formula sourced to W3C 2007 draft; use as broadcast rule is judgement |
| Stricter UK mode | Same numbers; also warn on flash sequences over 5 s | sourced (BT.1702-3 note) |
| Pattern: stripes | More than 5 light/dark pairs, delta 20 cd/m2 | sourced (informative attachment, Ofcom same) |
| Pattern area | Stationary > 40%; moving/flashing/contrast reversing > 25% | sourced |
| Pattern exempt | One-direction smooth flow | sourced |
| Action safe | 93% (margins 3.5%) of 1920x1080 = box 1786x1004 | sourced (ST 2046-1, EBU R 95) |
| Title/graphics safe | 90% (margins 5%) = 1728x972 | sourced |
| Caption-zone warning | Optional: 80% for CEA-708 captions overlap | sourced as fact; use is judgement |
| Text hold time | Minimum hold = max(1.0 s, 0.33 s x word count) for text a viewer must read; 180 wpm ceiling | rate sourced secondary (BBC/Ofcom); 1.0 s floor judgement; flag as subtitle-borrowed |
| Strict text mode | 160 wpm (about 0.375 s/word) | sourced (Ofcom/DCMP upper) |
| Hold-time scope | Count words only; ignore decorative/logo text | judgement |

## 6. Motion: thin-line shimmer and scroll speed

These are judgement and sampling arithmetic, not broadcast standards. They screen for a quality defect, not a safety one.

| Value | What it means | Basis |
|---|---|---|
| Rows sampled | Every 8th row, at full width, so thin lines keep full horizontal resolution | Cost: a 10 s 1080p clip runs in about 15 s |
| Thin line | A peak at least 40 (8-bit) above the pixels 4 px either side, back under half that height 3 px out (about 5 px wide or thinner) | Judgement |
| Shimmer | A held line (travels 20 px or less) whose peak swings over 5% of its brightness, back and forth at least 2 times a second, in the second half of the clip | Judgement, calibrated on two renders of one shot: fine rays turning by under a pixel a frame pulsed 20 to 34% (median); the same rays held still pulsed 0% (2 of about 1,300 lines over 5%) |
| Fail | 5 or more shimmering lines | Judgement: one or two can be a glint or a sweep |
| Why it happens | A 1 px line at a fractional position spreads over two pixels; its peak brightness cycles as the position moves | Sampling arithmetic, as in `move_speed.py` and `lexicon-and-diagnosis.md` section 8 |
| Scroll speed | Per sampled row, the best whole-plus-fraction shift between frames (sum of differences, two-line fit), median over the second half; reported when steady and 0.25 px/frame or faster; horizontal only | Measured to about 0.02 px/frame on two test crawls (1.00 and 2.336 px/frame) |
| Whole-pixel | Within 0.05 px/frame of a whole number. Fractional speeds make thin strokes flicker (anti-aliased) or step unevenly (snapped) | `lexicon-and-diagnosis.md` section 8 |
| Auto type boxes | With no plate, alpha or text boxes: rows on the last frame with 20+ pixels at 200 or more in every channel, grouped across gaps of 6 rows or less. A band 90% of the frame wide is a crawl: only its top and bottom are checked | Judgement; coloured type is missed, so say so |

## Gaps

- Ofcom PSE guidance note (current issue) not read directly: 403 from every tool. Confirm in a browser: https://www.ofcom.org.uk/siteassets/resources/documents/tv-radio-and-on-demand/broadcast-guidance/programme-guidance/broadcast-code-guidance/section-2-guidance-notes.pdf (Annex 1 to Section 2).
- Harding FPA / PEAT internal formulas not verified.
- BBC Subtitle Guidelines (bbc.github.io/subtitle-guidelines) not retrievable; BBC numbers are secondary.
- Rec. BT.709 and BT.1886 text not fetched; Rec.709 coefficients unsourced here.
