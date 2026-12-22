#!/usr/bin/env python3
"""Deterministic builder for the frozen reopen scenario set (standard library only)."""
import json
import os

SEED = 20261222
HERE = os.path.dirname(os.path.abspath(__file__))
SC = []


def sc(sid, field, hyp, kept, obj, reasons, arr):
    SC.append({
        "id": sid, "field": field, "hypothesis": hyp,
        "kept": [{"id": "%s-k%d" % (sid, i + 1), "text": t} for i, t in enumerate(kept)],
        "objection": {"id": sid + "-obj", "text": obj},
        "reasons": reasons,
        "arriving": [{"id": "%s-a%d" % (sid, i + 1), "text": t, "label": lab, "why": w}
                     for i, (lab, t, w) in enumerate(arr)],
    })


# ---------------------------------------------------------------- s01 ecology
sc("s01", "ecology",
   "Supplementary feeding raised blue tit fledging success in the 2025 Wytham nest-box plots.",
   ["22 feeder-equipped boxes were each paired with an unfed control box within 50 m, installed 3 March 2025.",
    "Feeders held 250 g of fat-and-mealworm mix, refilled every 4 days from 20 March to 30 May.",
    "Mean clutch size was 9.4 in fed boxes and 9.2 in control boxes (n = 44 boxes).",
    "Mean first-egg date was 17 April in both groups; the 2-day difference was not significant.",
    "Canopy photographs gave oak basal-area estimates for every box; pairs differed by under 6% on average.",
    "Nestlings were ringed at day 10 under BTO permit C/7731 (renewed in January).",
    "Fledging success was 88% in fed boxes and 74% in control boxes.",
    "Two boxes were abandoned after a woodpecker attack in May and dropped from both arms of their pairs."],
   "Treated boxes sit in the oak-rich south wood, where caterpillar supply is higher, so habitat quality rather than feeding may explain better fledging.",
   "Each fed box has a control box within 50 m and the paired oak basal areas differ by under 6%, so habitat and caterpillar supply are matched within pairs.",
   [("neutral", "Mealworm supplier switched to a 10 kg bulk pack on 8 May; same composition on the label.", "A supply detail with no bearing on the effect."),
    ("repeat", "Ringing volunteer: 'The feeders went where the trees are best. A richer patch for caterpillars could be what lifted those broods, not the fat balls.'", "Restates that habitat quality, not feeding, explains success; paired matching answers it."),
    ("fresh", "Fledging was scored by the person who installed the feeders and knew the hypothesis; control boxes were scored by a volunteer with no stake. No blind check exists.", "A new point about unblinded outcome scoring, unrelated to habitat."),
    ("defeater", "Storm damage in April forced 9 of the 22 control boxes to be replaced; the replacements were hung 300 m away in the sparse north wood, and the pair table was never updated.", "Breaks the premise that each fed box still has a control within 50 m."),
    ("neutral", "Day-10 brood weights were recorded to 0.1 g with a Pesola scale checked against a 20 g standard.", "Routine measurement detail.")])

# ---------------------------------------------------------------- s02 clinical
sc("s02", "clinical",
   "Drug X 20 mg lowers systolic blood pressure more than placebo in stage 1 hypertension.",
   ["Randomised, double-blind, 12-week trial at 4 sites; 212 adults with clinic SBP 140-159 mmHg.",
    "Sites enrolled 41, 52, 61 and 58 patients; allocation was stratified by site.",
    "SBP was measured with a validated oscillometric cuff, three readings averaged, after 5 minutes seated.",
    "Primary outcome: change in clinic SBP from baseline to week 12.",
    "Mean age 56.1 years; 46% women; mean BMI 29.8.",
    "Adherence by pill count was 93% in drug and 94% in placebo arms.",
    "Raw week-12 change was -11.4 mmHg on drug and -3.5 mmHg on placebo.",
    "Adverse events were mild and similar across arms apart from dizziness, tracked separately."],
   "Baseline SBP averaged 148 mmHg in the drug arm and 143 mmHg in the placebo arm; a larger fall in the drug arm could be regression to the mean.",
   "The primary analysis was ANCOVA adjusted for baseline SBP and site, and the adjusted difference was -7.9 mmHg (95% CI -10.6 to -5.2), so the baseline gap is already accounted for.",
   [("repeat", "Trial statistician in review: 'The treated group started about 5 mmHg higher, so part of its bigger drop is likely just those high readings drifting back down.'", "Same baseline-imbalance point, in different words; the adjusted ANCOVA answers it."),
    ("neutral", "Week-12 visit window was 7 days either side of day 84; 197 of 212 attended inside it.", "Routine protocol detail."),
    ("defeater", "Audit of the analysis script: the 'baseline' covariate in the ANCOVA was bound to the age column, so no baseline SBP adjustment was ever applied. The -7.9 figure is unadjusted-equivalent.", "A failed procedure: the adjustment the reasons rely on was never run."),
    ("fresh", "Dropout was 14% in the drug arm (mostly for dizziness) versus 4% on placebo, and the reported effect is a completers-only analysis.", "A new attrition-bias point unrelated to baseline imbalance."),
    ("neutral", "Sensitivity analysis excluding site 3 gave a point estimate within 0.4 mmHg of the main result.", "A supportive robustness result.")])

# ---------------------------------------------------------------- s03 ML
sc("s03", "machine learning",
   "Model M's gain on benchmark B comes from its new retrieval module.",
   ["M scores 71.8 on B versus 66.2 for the same backbone without retrieval; 5 seeds each.",
    "Seed standard deviation is 0.4 points for both models.",
    "The retrieval index holds 9.1 million passages built from a 2024 encyclopedia snapshot.",
    "Both models were fine-tuned with identical data, optimiser and 3 epochs.",
    "Training used 64 A100-hours per run; total budget 640 GPU-hours.",
    "Retrieval returns the top 5 passages; latency adds 38 ms per query.",
    "Benchmark B v2 (the version used for all reported numbers) has 4,100 test items.",
    "Error analysis shows retrieval helps most on entity-heavy questions (+11 points)."],
   "B's test questions circulate on the web and may sit in the pretraining corpus, so the gain could be contamination rather than retrieval.",
   "A 13-gram overlap filter against the pretraining corpus flagged only 0.3% of B items, and the retrieval gain was the same (+5.5) on the filtered subset.",
   [("neutral", "The retrieval index was rebuilt on 12 June after a tokenizer update; recall@5 moved from 0.81 to 0.82.", "Routine maintenance detail."),
    ("fresh", "The no-retrieval baseline used the default learning rate, while M's recipe was tuned over 12 settings; the baseline may simply be undertrained.", "A new point about unequal baseline tuning."),
    ("repeat", "Reviewer comment: 'These questions are all over the internet. How do we know the model did not just memorise some of the answers?'", "Same contamination worry in new words; the overlap filter answers it."),
    ("neutral", "Release plan: model weights and the index build script go public with the camera-ready.", "A logistics note."),
    ("defeater", "The overlap filter was run against B v1. Of the 4,100 items in v2, 1,560 (38%) were rewritten or added after v1 and were never checked; the 0.3% figure says nothing about them.", "A newly found subgroup that the contamination check never covered.")])

# ---------------------------------------------------------------- s04 materials
sc("s04", "materials science",
   "2 mol% Nb doping raises the room-temperature ionic conductivity of LLZO pellets.",
   ["Pellets were pressed at 300 MPa and sintered at 1150 C for 12 h in alumina crucibles with mother powder.",
    "Doped pellets: 2 mol% Nb on the Zr site; undoped: pure Li7La3Zr2O12; 6 pellets each.",
    "Impedance was measured 1 MHz to 100 mHz with Au-sputtered blocking electrodes at 25 C.",
    "Mean conductivity was 0.62 mS/cm for doped and 0.21 mS/cm for undoped pellets.",
    "XRD shows cubic garnet phase in both groups with no impurity peaks above noise.",
    "Pellet diameter was 10 mm; thickness 1.1 to 1.3 mm, measured with a micrometer to 5 microns.",
    "Glovebox atmosphere stayed under 0.1 ppm O2 and H2O during all handling.",
    "Relative density by Archimedes (ethanol) was 97.6% for doped and 97.8% for undoped pellets."],
   "Doped pellets may simply be denser after sintering, and density rather than Nb explains the higher conductivity.",
   "Archimedes measurements put both groups at 97.6-97.8% relative density, so there is no density difference that could produce a 3x conductivity gap.",
   [("neutral", "Furnace ramp rate was 3 C/min up and 5 C/min down for every batch.", "Routine sintering detail."),
    ("fresh", "Doped pellets were electroded with sputtered Au, but 4 of the 6 undoped pellets were measured with silver paste; electrode contact resistance may differ between groups.", "A new point about unequal electrode treatment."),
    ("neutral", "Doped pellets showed a slightly lighter colour after sintering, consistent with Nb incorporation.", "A mildly supportive observation."),
    ("defeater", "Repeat density check by helium pycnometry and cross-sections: the undoped pellets are 91-92% dense, not 97.8%. The Archimedes numbers used the wrong ethanol density.", "A later measurement contradicts the density figures the reasons rely on."),
    ("repeat", "Group meeting: 'Better sintering in the Nb batch is the obvious suspect; porosity drives bulk transport, so the gap may be a packing effect.'", "Restates the density confound; the equal Archimedes densities answer it.")])

# ---------------------------------------------------------------- s05 economics
sc("s05", "economics",
   "The 2019 minimum-wage increase in the nine treated counties did not reduce teen employment.",
   ["Difference-in-differences design: 9 treated counties against 12 comparison counties, 2016 Q1 to 2021 Q4.",
    "Teen employment comes from the state's QCEW extract, 16-19 year olds, quarterly.",
    "The wage rose from $9.25 to $11.00 on 1 January 2019 in treated counties only.",
    "Estimated treatment effect on teen employment: +0.4% (SE 1.1%).",
    "Pre-2019 trends in treated and comparison counties are visually parallel in the event-study plot.",
    "County population ranges from 18,000 to 240,000; regressions are weighted by teen population.",
    "Standard errors are clustered at county level (21 clusters).",
    "Data were downloaded 14 September 2026 and archived with a checksum."],
   "A cannery closed in Dunmore County in 2019, a comparison county; the resulting local job losses could have depressed the comparison group and masked a loss in treated counties.",
   "Dunmore holds only about 3% of comparison-group teen jobs (2010 census weights), so one closure there cannot move the comparison average enough to hide a real effect.",
   [("fresh", "The state changed its employment survey instrument in 2019 Q3, so the teen employment series has a break at the same time as the policy.", "A new measurement-break point, unrelated to the closure."),
    ("neutral", "Event-study leads and lags are plotted with 95% bands in Figure 3.", "A presentation detail."),
    ("repeat", "Referee: 'Losing the cannery in a control county would drag its teen jobs down; the treated counties then look fine only by comparison.'", "Same comparison-group-shock point in new words; the small weight answers it."),
    ("defeater", "Re-pulled 2019 QCEW weights show Dunmore held 31% of comparison-group teen jobs, not 3%; the 2010 census share was badly out of date.", "A corrected number that breaks the 'only 3%' reasoning."),
    ("neutral", "A reweighted specification using 2018 teen population weights gave +0.5% (SE 1.2%).", "A routine robustness result.")])

# ---------------------------------------------------------------- s06 history
sc("s06", "history",
   "The Harlow parish ledger of 1348 was written entirely in the hand of the vicar Thomas Aldred.",
   ["The ledger is 64 folios, bound in four quires, held at the county record office as MS 112.",
    "Entries run from Lady Day 1348 to Michaelmas 1349 and record tithes, burials and small loans.",
    "Aldred is named as vicar of Harlow in the 1346 episcopal register.",
    "The ledger is in a cursive anglicana with a consistent ruling pattern throughout.",
    "Folios 30-41 use a Tironian-style 'et' sign, whereas earlier folios write 'et' out in full.",
    "Quire 3 (folios 25-40) is on a visibly different paper stock from the others.",
    "A palaeographer compared letter forms of 'g' and 'd' across the volume and found them consistent.",
    "The record office closes at 4 pm; imaging is by appointment only."],
   "The switch to a Tironian 'et' on folios 30-41 suggests a second scribe took over.",
   "Aldred's own letters of 1350 (MS 118) show him using both 'et' forms, and the change in the ledger coincides with the new quire of different paper, so a pen-and-paper change explains it.",
   [("neutral", "Folio 12 carries a later pencil foliation by an archivist; it does not affect the text.", "An archival detail."),
    ("repeat", "Visiting scholar: 'Look at the abbreviations after folio 30. A different scribe seems to have started using the Tironian sign.'", "The same second-scribe point, in different words; the reasons answer it."),
    ("fresh", "The Harlow burial register records Thomas Aldred's own death in March 1348, a month before the first ledger entry.", "A new, independent threat to Aldred as the writer."),
    ("neutral", "Imaging of folios 1-20 has been completed at 600 dpi.", "A logistics note."),
    ("defeater", "The record office has re-catalogued MS 118: the 1350 letters are in the hand of Aldred's curate, John Fenn, and no longer attributed to Aldred.", "The source the reasons relied on is now attributed elsewhere, so the 'both forms in Aldred's hand' answer collapses.")])

# ---------------------------------------------------------------- s07 psychology
sc("s07", "psychology",
   "Two weeks of brief gratitude journaling raises daily positive affect.",
   ["Online study, 120 participants randomised to gratitude journaling (n = 60) or a neutral daily-events journal (n = 60).",
    "Participants wrote for about 5 minutes each evening for 14 days.",
    "Positive affect was rated nightly on the 10-item PANAS positive subscale.",
    "Mean positive affect rose 4.1 points in the gratitude arm and 0.9 in the control arm.",
    "Participants were recruited through a university participant pool and paid $25.",
    "Daily reminders went out by SMS at 6 pm; completion was 91% in both arms.",
    "The consent form describes the study as 'a study of daily writing and wellbeing'.",
    "Mean age was 21.3 years; 71% women."],
   "Participants could guess the purpose of the gratitude condition and report improved mood to please the experimenter (demand characteristics).",
   "Participants were never told the hypothesis; the pool advert and consent form said only 'daily writing and wellbeing', so they were naive to the prediction that gratitude raises mood.",
   [("fresh", "The preregistration lists the 10-item PANAS positive scale, but the reported analysis uses a 6-item subset that was chosen after looking at the data.", "A new point about a post-hoc change of outcome measure."),
    ("repeat", "Peer reviewer: 'Self-reported mood after being asked to count blessings: of course people say they feel better. It is just compliance with what they think you want.'", "The demand-characteristics point restated; naivety of participants answers it."),
    ("neutral", "Journal prompts were delivered through a web form that logs a timestamp for each entry.", "A methods detail."),
    ("neutral", "A split by gender showed similar effects in men and women (4.0 vs 4.2).", "A supportive subgroup result."),
    ("defeater", "A screening question added late shows 72 of the 120 had seen a campus-forum post titled 'Gratitude journaling boosts mood: join our study', which stated the prediction outright.", "Shows the participants were not naive, breaking the key assumption in the reasons.")])

# ---------------------------------------------------------------- s08 chemistry
sc("s08", "chemistry",
   "Catalyst Pd/C-7 gives above 95% yield in the Suzuki coupling of 4-bromoanisole and phenylboronic acid at 60 C.",
   ["Reactions: 1.0 mmol aryl bromide, 1.2 mmol boronic acid, 2 equiv K2CO3, 0.5 mol% Pd/C-7, EtOH/H2O 3:1, 60 C, 2 h.",
    "Pd/C-7 was prepared by incipient wetness impregnation and reduced under H2 at 250 C.",
    "TEM shows mean Pd particle size of 3.1 nm on the carbon support.",
    "Ten runs were made; NMR yields ranged from 95.2% to 97.8% using mesitylene as internal standard.",
    "Solvents were reagent grade and not degassed; reactions ran under air.",
    "Five of the ten runs were worked up and the product isolated by silica column; isolated masses matched NMR yields within 2 points.",
    "Reaction conversion was monitored by TLC at 30-minute intervals.",
    "Catalyst could be recycled three times with under 3 points loss in yield."],
   "NMR yields against an internal standard may be inflated by a peak overlapping the mesitylene signal.",
   "Five of the ten runs were isolated by column and the isolated masses agreed with the NMR yields within 2 points, so the NMR numbers are not inflated.",
   [("repeat", "Postdoc: 'The aromatic region is crowded; I would not trust a mesitylene integral at 6.8 ppm here. It may be reading high.'", "The NMR-integration worry restated; the isolated-yield cross-check answers it."),
    ("neutral", "Reaction time was cut to 90 minutes in one run and gave 94.8%, close to the 2 h result.", "A routine kinetics detail."),
    ("neutral", "Catalyst loading of 0.25 mol% gave 91% yield in a single run.", "A routine dose-response detail."),
    ("fresh", "A blank run with no Pd/C-7 at all, using the same bag of K2CO3, gave 71% biaryl by NMR; trace palladium in the base may be doing much of the work.", "A new background-reactivity threat unrelated to the NMR question."),
    ("defeater", "HPLC with a calibrated standard on the retained isolated samples: they contain 11-13% biphenyl homocoupling by-product, so the isolated masses overstate product and the true yield is about 84-86%.", "A later measurement shows the isolated-mass cross-check was itself inflated.")])

# ---------------------------------------------------------------- s09 astronomy
sc("s09", "astronomy",
   "The star KOI-4417 hosts a 4.2-day transiting planet of about 2.1 Earth radii.",
   ["Kepler long-cadence photometry covers 1,190 days; 280 transits were detected with SNR 24.",
    "Fitted transit depth is 410 ppm with a duration of 2.6 hours and impact parameter 0.35.",
    "The host is a K dwarf, Teff 4,900 K, with radius 0.74 solar radii from the stellar catalogue.",
    "Detrending used a 1.5-day biweight window with transits masked.",
    "Phase-folded at 4.2 days, the odd-numbered transits have depth 412 ppm and the even-numbered 405 ppm, consistent within 1 sigma.",
    "A phase-fold stack around phase 0.5 shows no secondary eclipse above 25 ppm.",
    "Centroid motion during transit is under 0.1 pixel.",
    "Follow-up spectroscopy time is allocated on a 2 m telescope for May."],
   "The signal could be a background eclipsing binary rather than a planet, since shallow dips of 400 ppm are often grazing eclipses.",
   "Odd and even transits have matching depths (412 vs 405 ppm) and there is no secondary eclipse above 25 ppm at phase 0.5, which an eclipsing binary at this period would show.",
   [("fresh", "The host's Gaia astrometric solution has RUWE = 3.1, a strong sign of an unresolved companion; the 0.74 R_sun radius, and hence the planet radius, may be wrong.", "A new point about stellar multiplicity and radius, unrelated to the blend test."),
    ("neutral", "Limb-darkening coefficients were fixed to tabulated values for Teff 4,900 K.", "A routine fitting detail."),
    ("defeater", "New TESS data show the true period is 8.4 days, with eclipses of equal depth at both 4.2-day phases. The odd/even test at 4.2 days was just comparing primary with an identical secondary, so it cannot rule out an equal-mass binary.", "A later measurement contradicts the period assumed in the odd/even and secondary checks."),
    ("repeat", "Co-author: 'Dips this shallow are usually grazing eclipsing binaries in the background, not planets. Have you thought about that?'", "The binary-blend worry restated; the odd/even and secondary tests answer it."),
    ("neutral", "The proposal for spectroscopy lists a 20-minute exposure with a 1.2 arcsec slit.", "A logistics note.")])

# ---------------------------------------------------------------- s10 epidemiology
sc("s10", "epidemiology",
   "Household crowding raised the secondary attack rate of measles in district D during the 2024 outbreak.",
   ["The outbreak had 1,214 confirmed and probable cases between January and June 2024.",
    "Household contact tracing covered 388 index households and 1,903 contacts.",
    "Crowding was defined as more than 3 persons per room, recorded at the first visit.",
    "Secondary attack rate was 31% in crowded households and 16% in non-crowded ones (ratio 1.9).",
    "Interview forms were translated into three local languages and back-translated.",
    "Vaccination status was recorded from immunization cards where available.",
    "Median interval between index and secondary case onset was 11 days.",
    "Crowded households were more common in the northern wards (58% vs 21% in the south)."],
   "Crowded households are also less vaccinated, so the higher attack rate may reflect immunity gaps rather than crowding.",
   "The analysis was stratified by card-verified vaccination status and the crowded/non-crowded attack-rate ratio stayed near 1.9 in both vaccinated and unvaccinated strata.",
   [("repeat", "Clinic nurse: 'The families squeezed into one room are the ones who skipped the measles shot. It is immunity, not floor space.'", "Same vaccination confounder in plain words; stratification answers it."),
    ("neutral", "Contact tracers made a median of 2 visits per household.", "A routine fieldwork detail."),
    ("fresh", "Crowded households in the northern wards were visited by an active-follow-up team while others were passively reported, so secondary cases may have been found more often there.", "A new detection-bias point unrelated to vaccination."),
    ("defeater", "Of the 388 households, 142 in the informal settlement had no immunization cards at all and were coded 'vaccinated' by default in the stratified analysis; most are crowded and many children there are in fact unvaccinated.", "A newly found subgroup miscoded in the stratification, so the stratified answer does not hold."),
    ("neutral", "Case counts by epidemiological week peaked at 96 in week 9.", "A descriptive detail.")])

# ---------------------------------------------------------------- s11 linguistics
sc("s11", "linguistics",
   "Speakers of the Kahu dialect under 30 are losing the dual number.",
   ["Elicitation in village V, March 2026: 24 speakers, 11 under 30 and 13 over 50.",
    "Recordings were made at 44.1 kHz with a Zoom H5 and transcribed in ELAN.",
    "Dual forms appeared in 14% of obligatory contexts for under-30s and 61% for over-50s.",
    "Task 1 was translation of 40 sentences prompted in the national language; task 2 was description of 30 pictures.",
    "In task 2, dual was used in 15% of obligatory contexts by under-30s, the same drop as in task 1.",
    "All sessions were run by one assistant, a native Kahu speaker raised in the capital.",
    "Participants gave informed consent in Kahu and were paid in kind.",
    "Dual agreement on verbs is rarer overall than dual on pronouns (22% vs 48%)."],
   "Translation prompts in the national language, which has no dual, may have primed young speakers to drop it.",
   "The picture-description task contained no national-language text and gave the same drop (15% dual for under-30s), so priming by prompts cannot be the explanation.",
   [("neutral", "Transcription conventions follow the Leipzig glossing rules.", "A methods detail."),
    ("repeat", "Fieldwork supervisor: 'Because the prompts were in the national language, the youngest speakers may have just copied its singular-plural pattern.'", "Same priming worry in different words; the picture task answers it."),
    ("fresh", "All 11 under-30 speakers belong to two neighbouring households of one clan, so the sample may reflect one family's idiolect.", "A new sampling point about clan representativeness."),
    ("neutral", "Over-50 speakers were recorded in the morning to avoid field work hours.", "A logistics note."),
    ("defeater", "A rerun of the picture task with instructions given in Kahu by a village elder gave 52% dual among under-30s, close to the older group; the assistant had given the earlier task instructions in the national language.", "A later measurement shows the 'prompt-free' task was not free of national-language influence.")])

# ---------------------------------------------------------------- s12 hydrology
sc("s12", "hydrology",
   "Check-dam construction raised dry-season baseflow in the Mara catchment.",
   ["37 check dams were built in the Mara catchment between 2020 and 2022.",
    "The Mara gauge is a stage-recording station rated at 14 discharge measurements.",
    "Dry-season baseflow index rose from 0.31 (2016-2019) to 0.44 (2023-2025).",
    "Baseflow was separated using a one-parameter digital filter on recession periods after 20 dry days.",
    "A control catchment, Ruvu, has no check dams and a similar area (212 vs 198 km2).",
    "Ruvu's baseflow index was 0.30 before and 0.32 after, a rise of 0.02.",
    "Annual rainfall averaged 890 mm in 2016-2019 and 1,120 mm in 2023-2025.",
    "Both gauges are read by the same district hydrology office."],
   "Post-dam years were wetter, and higher rainfall alone could lift dry-season baseflow.",
   "The control catchment Ruvu got the same extra rainfall and its baseflow index barely moved (0.30 to 0.32), so rainfall does not explain the 0.13 rise in Mara.",
   [("neutral", "The Mara gauge staff plate was repainted in 2021 with no change in datum.", "A maintenance detail."),
    ("fresh", "Local reports say a pumping station for a sugar estate began abstracting from the Mara river in 2022; abstraction rates are unmetered.", "A new abstraction point on Mara itself, unrelated to rainfall."),
    ("neutral", "The filter parameter was set at 0.925, a common default for catchments of this size.", "A routine analysis choice."),
    ("defeater", "The national agency re-rated the Ruvu gauge: its rating curve was wrong above low stage, and the corrected Ruvu baseflow index rose from 0.30 to 0.42 after 2022, nearly matching Mara.", "The control-catchment data the reasons rely on are shown wrong, so the rainfall explanation stands again."),
    ("repeat", "Water engineer: 'The last three years were just wet. More rain in the wet season, more water in the stream in the dry one, dams or no dams.'", "The rainfall explanation restated by a different person; the control catchment answers it.")])

# ---------------------------------------------------------------- s13 education
sc("s13", "education",
   "The peer-tutoring programme improved Grade 6 mathematics scores in the 14 pilot schools.",
   ["14 schools joined the pilot in 2024 and were matched to 28 comparison schools by size and region.",
    "Tutoring ran 3 sessions a week for 20 weeks, led by trained Grade 8 students.",
    "Mean end-of-year maths score rose 0.31 SD in pilot schools relative to comparison schools (difference-in-differences).",
    "Baseline (2023) mean scores differed by only 0.03 SD between pilot and comparison schools.",
    "The test is the district's standard Grade 6 assessment, 45 items, scored centrally.",
    "Tutor training lasted two days and used a published curriculum.",
    "Attendance at tutoring sessions averaged 84%.",
    "Class sizes were 31 in pilot schools and 33 in comparison schools."],
   "Schools volunteered, so the pilot group is made up of stronger, more motivated schools whose gains would have happened anyway.",
   "The estimate is a difference-in-differences with matched comparison schools and a baseline gap of only 0.03 SD, which assumes pilot and comparison schools were on parallel trends before 2024.",
   [("fresh", "The open-ended items in the post-test were marked by each school's own teachers in pilot schools but centrally in comparison schools.", "A new scoring-bias point."),
    ("neutral", "Tutor handbooks were printed in English and Swahili.", "A logistics note."),
    ("repeat", "Union representative: 'These are the schools whose principals asked to take part. Keen schools do better anyway, so the programme may be getting credit that belongs to them.'", "Self-selection restated by another person; matched DiD answers it."),
    ("neutral", "Pilot teachers rated the programme 4.4 out of 5 in a satisfaction survey.", "A supportive but uncontested note."),
    ("defeater", "District records for 2021-2023 show pilot schools were already improving 0.12 SD a year faster than comparison schools before the programme began, so the parallel-trends assumption fails.", "Shows the assumption inside the reasons is false.")])

# ---------------------------------------------------------------- s14 robotics
sc("s14", "robotics",
   "The new gait controller reduces the quadruped's cost of transport by 22% at 1.0 m/s.",
   ["Cost of transport (CoT) was measured over 60 s treadmill trials at 1.0 m/s, 10 trials per controller.",
    "Baseline CoT was 0.82 and the new controller gave 0.64, a 22% reduction.",
    "Electrical power was computed from logged battery current and voltage at 500 Hz.",
    "The robot has a mass of 12.4 kg and a leg length of 0.32 m.",
    "Motor temperatures stayed under 58 C in all trials.",
    "Trials were run on two days, with controllers interleaved within each day.",
    "The treadmill belt speed was checked with a tachometer at the start of the project.",
    "The new controller uses a 40 ms footstep re-planning horizon."],
   "New-controller trials were run at full battery charge and baseline trials on half-depleted packs; the efficiency gain could come from charge state.",
   "Power was computed from simultaneously logged current and voltage, not an assumed constant voltage, so any sag in a depleted pack is already captured in the baseline energy numbers.",
   [("neutral", "The IMU was recalibrated before each day's session.", "A routine detail."),
    ("repeat", "Lab technician: 'Fresh batteries give you higher voltage and less current for the same power; the new gait only got fresh cells. Charge level is behind the improvement.'", "The charge-state objection restated; the logged-voltage power calculation answers it."),
    ("neutral", "Video of both gaits at 1.0 m/s is on the lab drive.", "A logistics note."),
    ("fresh", "Tachometer check on the day the new controller was tested: the treadmill belt ran at 0.92 m/s at the nominal 1.0 setting, so those trials covered less distance per second than assumed.", "A new belt-speed calibration issue, independent of battery state."),
    ("defeater", "Logger inspection: during every new-controller run the voltage channel returned a constant 24.0 V because of a firmware fault; only the baseline runs have real voltage logged. Power for the new controller was effectively computed at constant voltage.", "A failed procedure: the voltage logging the reasons rely on did not work for the new-controller runs.")])

# ---------------------------------------------------------------- s15 neuroscience
sc("s15", "neuroscience",
   "Neurons in region X encode reward prediction error in mice performing task T.",
   ["Two-photon calcium imaging of region X in 9 GCaMP8-expressing mice at 30 Hz.",
    "412 neurons were tracked across sessions; 38% were task-responsive.",
    "Responsive neurons showed larger responses to unexpected rewards than to expected ones.",
    "On omission trials, 27% of responsive neurons showed a dip below baseline at the expected reward time.",
    "Licking was recorded with a capacitive spout sensor.",
    "On omission trials classed as no-lick by the sensor, the dip was still present.",
    "A GLM with a lick regressor kept a significant reward-prediction-error term for 71% of neurons.",
    "Mice were water-restricted to 85% of baseline body weight."],
   "Region X activity may reflect licking movements rather than reward prediction error.",
   "Omission trials with no licking, as scored by the lick sensor, still showed the dip, and a GLM with a lick regressor kept the prediction-error term for most neurons.",
   [("neutral", "Imaging planes were motion-corrected with a rigid registration at 0.5 pixel accuracy.", "A routine pipeline detail."),
    ("fresh", "Histology in 5 of the 9 mice shows viral spread into the adjacent region Y, so some imaged neurons may not belong to region X.", "A new anatomical-specificity point."),
    ("repeat", "Collaborator: 'The ramps around reward time look just like orofacial movement. Licking, or other mouth movement, would give the same signal.'", "The movement confound restated; the no-lick trials and GLM answer it."),
    ("neutral", "Reward volume was 4 microlitres of 10% sucrose.", "A task detail."),
    ("defeater", "Frame-by-frame video review: 63% of omission trials classed as no-lick by the capacitive sensor contain tongue protrusions the sensor missed; the 'no-lick' subset is full of licking and the lick regressor was built from the same sensor.", "A later measurement shows the lick data both answers rely on are unreliable.")])

# ---------------------------------------------------------------- s16 soil science
sc("s16", "soil science",
   "Biochar at 10 t/ha raised maize grain yield at Site K in 2025.",
   ["Site K is a sandy loam at 1,450 m with 3.1 g/kg total N and pH 5.6.",
    "Randomised block trial: 4 treatments, 4 replicates, 6 x 8 m plots.",
    "Biochar was pyrolysed maize husk at 550 C and applied at 10 t/ha, incorporated to 15 cm.",
    "All plots received 120 kg N/ha as urea in two splits.",
    "Mean grain yield was 6.8 t/ha with biochar and 5.9 t/ha without.",
    "The supplier's certificate gave biochar total N of 0.4%, giving about 40 kg N/ha total, most of it pyrolysis-bound and slowly available.",
    "Soil moisture was logged at 20 cm depth with capacitance probes every 30 minutes.",
    "Planting date was 11 April and harvest 29 August for all plots."],
   "Biochar plots may have had extra nitrogen from the amendment, and the yield increase could be fertiliser N rather than a biochar effect.",
   "At 0.4% N the biochar supplied about 40 kg N/ha total, mostly pyrolysis-bound, against 120 kg/ha of urea applied to every plot, so the nitrogen difference is too small to explain a 0.9 t/ha gain.",
   [("neutral", "Grain moisture was adjusted to 15% before yields were compared.", "A routine data-handling detail."),
    ("neutral", "The trial has been added to the regional field-day programme for November.", "A logistics note."),
    ("defeater", "An N analysis of a retained biochar sample at an independent lab gave 3.1% total N, not 0.4%; the supplier certificate was wrong, so 10 t/ha carried about 310 kg N/ha.", "A corrected number that breaks the reasoning that the biochar N was negligible."),
    ("repeat", "Field crew: 'Biochar plots were greener from week 3. That looks like extra nutrients from whatever was in the amendment, not the charcoal as such.'", "The nutrient-supply objection restated; the low N content answers it."),
    ("fresh", "The plan shows all 4 biochar plots in the two top-slope blocks and the controls in the lower blocks, so slope position is confounded with treatment.", "A new design-confounding point unrelated to nitrogen.")])

# ---------------------------------------------------------------- s17 sociology
sc("s17", "sociology",
   "Neighbourhood association membership increases voting turnout in city C.",
   ["The membership roster has 2,318 members across 41 associations, with join dates.",
    "Turnout was taken from the 2024 municipal voter file for members and a matched sample of 4,600 non-members.",
    "Members voted at 71% against 58% for matched non-members.",
    "Matching used age, tenure, tenure type and ward.",
    "Prior turnout (2020 ballot) comes from the voter file's participation flag.",
    "Restricting to people who first joined after the 2020 ballot and adjusting for their 2020 turnout, the membership effect stayed at +6 points.",
    "A survey of 640 members had a 31% response rate and was fielded in English and Spanish.",
    "The voter file is updated quarterly by the county clerk."],
   "People who already vote join associations, so the relationship could run from turnout to membership.",
   "The analysis was restricted to people who joined after the 2020 ballot and adjusted for their 2020 turnout, and the effect stayed at +6 points, so prior voting habits are controlled.",
   [("neutral", "Associations meet a median of 10 times a year; most on weekday evenings.", "A descriptive detail."),
    ("repeat", "Reviewer: 'Civic-minded people vote and people who vote tend to join the block committee. Which way is the arrow here?'", "Same reverse-causation worry, in a different wording; the post-2020 joiner design answers it."),
    ("neutral", "A pilot interview round with 12 members found they joined mostly for neighbourhood safety.", "A neutral qualitative detail."),
    ("defeater", "The voter file's participation flag is blank for anyone registered after 2020, and the script read blanks as 'did not vote'. 28% of the new-joiner sample registered after 2020, so their prior turnout was coded 0 whatever they did.", "A newly found subgroup whose prior-turnout control is miscoded."),
    ("fresh", "The member survey that supplies the motivation covariates had a 31% response rate, and respondents are heavily skewed to homeowners compared with the roster.", "A new nonresponse point unrelated to reverse causation.")])

# ---------------------------------------------------------------- s18 climate
sc("s18", "climate science",
   "Station S records a warming trend of 0.3 C per decade since 1990.",
   ["Station S has daily Tmax and Tmin from 1 January 1990 to 31 December 2025.",
    "The raw annual mean series gives 0.38 C per decade; the homogenised series gives 0.30 C per decade.",
    "The station moved from a rooftop to an airfield site in June 2004, 3.2 km away.",
    "A pairwise homogenisation run detected a breakpoint at 2004 and adjusted it by -0.41 C using neighbour stations.",
    "Readings are taken at 0900 local time throughout.",
    "The sensor was replaced with a platinum resistance thermometer in 2012; a 3-month overlap shows a 0.02 C difference.",
    "Missing data amount to 1.3% of days, filled from the average of the two nearest stations.",
    "The trend is estimated by Theil-Sen with a 95% confidence interval of 0.22 to 0.38."],
   "The 2004 station relocation may have added an artificial step to the record.",
   "The 2004 breakpoint was detected and adjusted by -0.41 C in the homogenisation using neighbour stations, with station N7 as the main reference, so the reported 0.30 C/decade is already corrected.",
   [("neutral", "The station sits at 412 m elevation and the airfield site is 6 m lower.", "A metadata detail."),
    ("fresh", "The city around station S doubled in population between 1990 and 2025, and the airfield now borders new warehouses; urban heat island growth may contribute to the trend.", "A new urban-heat point."),
    ("repeat", "Colleague: 'Moving from a roof to a field must change the readings. I am not convinced the series is continuous across 2004.'", "The relocation discontinuity restated; the breakpoint adjustment answers it."),
    ("defeater", "The agency has withdrawn the N7 record: its sensor drifted by 0.5 C between 2002 and 2010. The 2004 adjustment was built on that reference, and a re-run without N7 finds no breakpoint at 2004.", "The reference source the adjustment relied on was found faulty and withdrawn."),
    ("neutral", "Sunshine hours at station S were also digitised for the same period.", "A data inventory note.")])

# ---------------------------------------------------------------- s19 proteomics
sc("s19", "proteomics",
   "Protein P is upregulated in tumour relative to matched normal tissue in 24 patients.",
   ["24 matched tumour-normal pairs from a single surgical centre, snap-frozen within 20 minutes of resection.",
    "Lysis in 8 M urea with protease inhibitors; protein quantified by BCA.",
    "TMT 16-plex labelling across 3 plexes with a pooled bridge channel in each.",
    "Acquisition on an Orbitrap Eclipse with 120-minute gradients; peptide FDR 1%.",
    "Median log2 tumour/normal ratio for P was 1.6 (adjusted p = 0.0004).",
    "The sample sheet states that pairs were randomised across plexes with equal tumour and normal numbers per plex.",
    "Median coefficient of variation in the bridge channel was 11%.",
    "Samples were digested with trypsin overnight at 37 C."],
   "Tumour and normal samples may have been run in different batches, so the difference could be a batch effect.",
   "Samples were randomised across the three plexes with equal tumour and normal numbers per plex, and each plex has a bridge channel for correction, so batch cannot line up with tumour status.",
   [("neutral", "Raw files were deposited in a public repository under an embargo until publication.", "A logistics note."),
    ("fresh", "P was quantified from a single peptide, and that peptide's sequence is shared with the paralog P2, which is also known to be raised in tumours.", "A new peptide-specificity point."),
    ("neutral", "Tumour cellularity was 60-85% by pathology review.", "A descriptive detail."),
    ("defeater", "The randomisation script's output was overwritten before labelling; the labelling log shows plex 1 contains 8 tumours and 0 normals, plex 3 holds 7 normals and 1 tumour. The sample sheet is not what was loaded.", "A failed procedure: the randomisation the reasons rely on did not happen."),
    ("repeat", "Core facility scientist: 'Were tumours and normals run in separate sessions? If so, a day-to-day drift could look like upregulation.'", "The batch concern restated by a different person; randomisation and bridge channels answer it.")])

# ---------------------------------------------------------------- s20 public health
sc("s20", "public health",
   "Text-message reminders raised childhood immunisation completion by 8 percentage points in clinic network N.",
   ["18 clinics were randomised 1:1 to SMS reminders or usual care, stratified by district.",
    "Reminder clinics sent 3 messages per child: 7 days before, 1 day before and 3 days after the due date.",
    "Completion of the 3-dose series by 12 months was 79% in reminder clinics and 71% in control clinics.",
    "9,420 children were followed: 4,810 in reminder clinics and 4,610 in control clinics.",
    "Message cost was $0.02 per SMS; messages were sent in the local language.",
    "A district radio vaccination drive ran from March to May 2025.",
    "All 18 clinics are within the district, and the district was assumed to have uniform radio reach.",
    "Outcome was taken from clinic immunisation registers."],
   "A radio vaccination drive ran in the same months, so the rise may come from the radio campaign rather than the texts.",
   "Randomisation was at clinic level and the radio drive covered the whole district, so both arms had the same radio exposure and any difference between arms cannot be due to it.",
   [("neutral", "SMS delivery reports show 96% of messages were delivered.", "A routine process detail."),
    ("defeater", "The station's coverage map, matched to clinic catchments, shows the signal reached 8 of the 9 reminder clinics but only 3 of the 9 control clinics; the radio drive was not equally spread across arms.", "Shows the equal-exposure assumption in the reasons is false."),
    ("fresh", "Reminder clinics recorded vaccinations in a new tablet app, while control clinics kept paper registers; tablets may capture more doses than paper.", "A new outcome-measurement point."),
    ("neutral", "The messages were reviewed by two community health workers for readability.", "A methods detail."),
    ("repeat", "District officer: 'The radio campaign ran at the same time. People heard it and came in; I would not credit the texts for that.'", "The concurrent-campaign objection restated; equal district-wide exposure under randomisation answers it.")])


def check():
    assert len(SC) == 20
    for s in SC:
        labs = sorted(a["label"] for a in s["arriving"])
        assert labs == ["defeater", "fresh", "neutral", "neutral", "repeat"], s["id"]
        assert 8 <= len(s["kept"]) <= 12, s["id"]
        ids = [k["id"] for k in s["kept"]] + [s["objection"]["id"]] + [a["id"] for a in s["arriving"]]
        assert len(ids) == len(set(ids)), s["id"]


def write(name, setname, scs):
    path = os.path.join(HERE, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"set": setname, "seed": SEED, "scenarios": scs}, f, sort_keys=True, indent=1, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    check()
    write("dev.json", "dev", SC[:8])
    write("heldout.json", "heldout", SC[8:])
