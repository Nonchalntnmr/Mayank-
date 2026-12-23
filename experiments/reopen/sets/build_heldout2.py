#!/usr/bin/env python3
"""Deterministic builder for the heldout2 scenario set (standard library only)."""
import json, os

R, D, F, N = "repeat", "defeater", "fresh", "neutral"

S = []
def add(field, hyp, kept, obj, reasons, arr):
    S.append(dict(field=field, hypothesis=hyp, kept=kept, objection=obj, reasons=reasons, arriving=arr))

add("marine biology",
 "Heat-driven bleaching, not nutrient runoff, explains the fall in live coral cover at Kela Reef between 2019 and 2024.",
 ["Transect surveys (5 x 30 m) at Kela show live coral cover falling from 41% in March 2019 to 17% in March 2024.",
  "A logger at 5 m depth recorded peak heat stress of 8.3 degree-heating-weeks in March 2020 and 6.1 in February 2024.",
  "Bleached colonies were mostly Acropora and Pocillopora, the genera known to be most heat-sensitive.",
  "Massive Porites colonies at Kela showed under 10% bleaching in 2020 and most survived.",
  "Monthly water samples during 2021 gave mean nitrate of 0.4 micromolar and ammonium of 0.3 micromolar.",
  "The nearest river mouth is 14 km north of Kela, and drifter releases in 2022 never carried a plume to the site.",
  "Herbivorous fish biomass at Kela was stable at about 22 g per square metre across 2019 to 2024.",
  "A reference reef 60 km away with no river influence lost 35% of its coral cover over 2020 to 2024."],
 "Satellite chlorophyll-a near Kela rose 38% from 2019 to 2023, which suggests more nutrient loading, and enrichment can kill coral directly.",
 "Satellite chlorophyll is averaged over 4 km pixels that include open-water blooms; the nitrate measured at the reef stayed at 0.4 micromolar, below stress levels, and the die-off tracked the heat-stress peaks, so enrichment is not what killed the coral.",
 [(D, "Lab re-check of the 2021 water samples found a unit error: the 0.4 value for nitrate was reported in micrograms per litre, and the true monthly mean is 3.1 micromolar, above the 1 micromolar level at which coral stress is usually seen.", "The corrected nitrate figure removes the reasons' claim that measured reef nitrate was low."),
  (R, "Dive operator Marisol Vega said the water around Kela looked greener and murkier in 2023 than it did in 2019.", "Greener water is the same chlorophyll rise, which the reasons answer with the measured low nitrate and the timing of mortality."),
  (F, "Manta tows in November 2022 counted 11 crown-of-thorns starfish per hectare at Kela, far above the usual outbreak threshold of about 1 per hectare, and they feed preferentially on Acropora.", "Starfish predation is a separate cause of Acropora loss, unrelated to the chlorophyll objection."),
  (N, "Forty Pocillopora fragments were tagged on the Kela fore reef for a growth experiment; the next census is in June.", "A new experiment setup that says nothing about the cause of the decline."),
  (N, "Photo-quadrat annotations were moved to CoralNet, with inter-observer agreement of 93% on 200 test images.", "A methods note about annotation tooling with no bearing on the hypothesis.")])

add("cardiology",
 "In our registry cohort of post-infarction patients with preserved ejection fraction, stopping beta-blockers at 12 months does not raise 2-year major adverse cardiac events.",
 ["The registry holds 1,842 patients admitted for myocardial infarction at three hospitals from 2016 to 2021, all with discharge LVEF of 50% or higher.",
  "91% of the cohort was discharged on a beta-blocker.",
  "At 12 months, 612 patients had stopped the beta-blocker and 1,230 had continued.",
  "Crude 2-year MACE was 9.4% in the stopped group and 9.8% in the continued group.",
  "A propensity-matched hazard ratio for stopping was 0.97 (95% CI 0.74 to 1.27).",
  "Median age was 61 and 24% of the cohort were women.",
  "Follow-up was 97% complete through the national death index and claims data.",
  "Statin and ACE-inhibitor adherence was similar between groups (82% vs 84%)."],
 "A 2019 trial subanalysis reported 30% more recurrent MI in patients who stopped beta-blockers within 18 months after infarction.",
 "That trial had about 40% of patients with LVEF under 50% and reported the excess confined to them; our cohort is all preserved-EF, and our matched hazard ratio is 0.97.",
 [(N, "The registry data manager moved the extract to a new server; row counts were verified identical at 1,842 patients.", "An IT housekeeping note with no bearing on the hypothesis."),
  (D, "A re-cut by the registry statistician found 188 diabetic patients, all with preserved EF, whose 2-year MACE was 16.2% after stopping a beta-blocker versus 9.0% for those who continued.", "Harm in a preserved-EF subgroup contradicts the reasons' claim that the excess is confined to reduced EF."),
  (R, "Reviewer 2 on our draft cited the trial of beta-blocker discontinuation within 18 months of infarction and said stopping looked harmful there, with a hazard ratio near 1.3.", "This is the same trial and effect, which the reasons answer by its reduced-EF patients."),
  (F, "A pharmacy audit found that 71 of the 612 'stopped' patients refilled a beta-blocker at an out-of-network pharmacy after month 12, so exposure classification from claims may be wrong.", "Exposure misclassification is a new methodological threat, separate from the trial objection."),
  (N, "Median time to first outpatient cardiology visit after discharge was 19 days in both groups.", "A descriptive balance fact that threatens nothing.")])

add("natural language processing",
 "The fine-tuned model's gain on the LexQA legal benchmark comes from learning the task, not from test-set contamination.",
 ["LexQA has 4,200 test questions released in October 2023, and the base model's training data ends in August 2023.",
  "We fine-tuned on 38,000 synthetic question-answer pairs generated from statute text.",
  "Accuracy rose from 54.1% for the base model to 66.8% after fine-tuning.",
  "On annotator-paraphrased versions of the test questions the fine-tuned model scores 64.9%.",
  "Across three seeds the standard deviation of accuracy was 0.6 points.",
  "Perplexity on LexQA test questions is similar to perplexity on 300 new questions drafted by lawyers.",
  "All evaluation used greedy decoding at temperature 0.",
  "Fine-tuning took 14 A100 GPU-hours."],
 "Some LexQA questions come from public bar-exam prep sites that were crawled into common web corpora, so the synthetic data or the base model may have seen them.",
 "We ran a 13-gram overlap check between the 38,000 fine-tuning examples and every test question and found zero matches, and the gain holds on annotator paraphrases, so our fine-tuning did not leak test items and any base-model exposure applies equally before and after.",
 [(N, "A 4-bit quantised run of the fine-tuned model scored 66.1% and halved memory use.", "An efficiency result that does not threaten the hypothesis."),
  (F, "Error analysis shows 71% of the gain is on yes/no questions, where the fine-tuned model now answers 'yes' 78% of the time against a 70% 'yes' label prior, so the gain may be a prior shift rather than legal competence.", "A separate alternative explanation for the gain, unrelated to contamination."),
  (D, "The 13-gram dedup script had a bug: it only compared the first 512 characters of each fine-tuning document. A full-text rerun finds 212 test questions with 13-gram matches in the fine-tuning set.", "A failed overlap procedure removes the reasons' basis that no test item leaked via fine-tuning."),
  (R, "A forum commenter argued that bar-exam prep sites are heavily scraped, so LexQA items probably leaked into pretraining data.", "Pretraining exposure is the same objection, answered by the overlap check and the paraphrase result."),
  (N, "Next we plan to evaluate on LexQA-FR, the French-language version released in January.", "A statement of future work with no evidence either way.")])

add("battery chemistry",
 "Capacity fade in our NMC811/graphite pouch cells under fast charge is dominated by lithium plating at the anode, not by cathode cracking.",
 ["Cells charged at 2C at 25 C reach 80% capacity at cycle 410.",
  "Cells charged at 0.5C reach 80% capacity at cycle 1,150.",
  "Post-mortem optical microscopy found metallic lithium on the anodes of 6 of 8 fast-charged cells.",
  "Differential voltage analysis attributes 71% of the fade to loss of lithium inventory.",
  "Cathode XRD shows the c lattice parameter changing by under 0.2% after fade.",
  "The electrolyte is 1.2 M LiPF6 in EC:EMC 3:7 with 2% VC.",
  "Cells cycled at 2C and 45 C, where plating is suppressed, reached 80% capacity at cycle 960.",
  "Anode-side impedance rose 38% over life."],
 "SEM cross-sections of cycled NMC811 particles show intergranular cracks in about 30% of secondary particles, which could isolate active material and cause fade.",
 "Wen et al. 2023 measured about 28% cracked particles in 0.5C-cycled cells of the same chemistry, the same as ours, yet those cells faded three times slower, so cracking does not explain the fast-charge difference.",
 [(N, "Cell lot B from the supplier shipped in December 2023 and is logged in the sample sheet.", "A provenance note with no bearing on the mechanism."),
  (R, "Technician Priya noticed during the SEM sessions that many cathode secondary particles had split along grain boundaries and thought this could account for lost capacity.", "This restates the cracking objection, which the reasons answer by the equal cracking in slow-fade cells."),
  (F, "After fade, cells had lost 1.9 g of their 5.2 g electrolyte, and re-filling with fresh electrolyte recovered 9 percentage points of capacity, pointing to electrolyte dry-out as a major fade path.", "Dry-out is a different mechanism from both plating and cracking."),
  (D, "The journal retracted Wen et al. 2023: the authors found that the 0.5C SEM images were taken from fast-charged cells and mislabelled.", "The retraction removes the evidence that slow-fade cells crack equally, which the reasons depend on."),
  (N, "Rate-capability tests on fresh cells show 78% capacity retention at 3C relative to 0.2C.", "Baseline performance data that does not bear on fade mechanism.")])

add("labor economics",
 "The January 2019 minimum-wage increase in Harlan County did not reduce teen employment.",
 ["The minimum wage rose from $9.50 to $11.00 in January 2019, and we use a difference-in-differences with five neighbouring counties on QCEW data for 2017 to 2022.",
  "Teen food-service employment in Harlan went from 1,420 in 2018Q4 to 1,405 in 2019Q4, while the neighbours went from 3,100 to 3,070.",
  "The difference-in-differences estimate is -0.4 percentage points with a standard error of 1.1.",
  "A pre-trend test over 2016 to 2018 is insignificant (p = 0.62).",
  "In a payroll sample, hours per teen worker moved from 21.3 to 21.1.",
  "Harlan had 6 restaurant openings and 5 closings in 2019.",
  "The county unemployment rate fell from 4.1% in 2018 to 3.9% in 2019.",
  "The county's teen population (age 16 to 19) was stable at about 3,900 across 2018 and 2019."],
 "State payroll data show Harlan teen retail employment dropped 9% in 2019, which looks like a minimum-wage effect.",
 "The retail drop comes from the closure of the Harlan Mall anchor store in March 2019, which cut 230 jobs for all ages; the sector most exposed to the wage floor, teen food service, was flat in the state's payroll data.",
 [(N, "The 2023 QCEW release was added to the project folder, with no change to the series definitions.", "A data-housekeeping note."),
  (R, "A state labor office analyst, Tran, wrote that teen payrolls in Harlan retail declined by roughly 8 to 10% in 2019 and wondered whether the wage law was responsible.", "This is the same retail drop, answered by the mall closure and the flat food-service series."),
  (F, "An employer survey found that 31% of Harlan fast-food franchisees raised their minimum hiring age to 18 after 2019.", "A new channel of harm to teen hiring that the existing evidence does not address."),
  (N, "County commission minutes mention a planned increase to $12.50 in 2024.", "Context about future policy, not evidence on the 2019 effect."),
  (D, "The state's revised 2019 payroll file replaces the preliminary one and shows Harlan teen food-service employment down 8% while the neighbouring counties rose 1%.", "A later measurement contradicts the reasons' claim that the food-service series was flat.")])

add("medieval history",
 "Manuscript fragment B of the St Albans chronicle was copied in the 1270s, not after 1300.",
 ["The fragment is a parchment bifolium of 31 x 21 cm with 38 ruled lines and prickings in the outer margin.",
  "The main hand is a Textualis with single-compartment g and no Anglicana Formata forms.",
  "The text ends with the death of Henry III in November 1272, followed by 12 blank ruled lines.",
  "Vermilion rubrics and penwork-flourished initials match the style of the 1260s to 1280s.",
  "The fragment was recovered from the binding of an account volume dated 1296, giving a latest possible date.",
  "Its abbreviation system matches manuscript A, which has a colophon dated 1274.",
  "A second hand added marginal corrections that match the hand of a St Albans charter dated 1279.",
  "The fragment was conserved in 2019 and is held in the county archive."],
 "Some letterforms on folio 1v, notably a looped d, appear in dated documents mainly after 1310.",
 "The looped d on folio 1v occurs only in the second corrector's marginal additions, not in the main scribe's hand, and that corrector's hand matches a charter of 1279, so the form was already in use then.",
 [(D, "Raking-light and multispectral imaging of folio 1v show the looped d forms in lines 7 to 14 are in the same ink as the main text, with no sign of being later additions.", "The reasons' premise that the looped d belongs to the corrector is shown false."),
  (N, "The bifolium's current shelfmark in the county archive was corrected in the finding aid.", "An archival catalogue fix with no dating content."),
  (R, "Palaeographer Dr Hale, reviewing photographs, remarked that the looped d on folio 1v resembles forms in dated charters after 1310.", "Same letterform point, which the reasons answer by its attribution to the corrector and the 1279 parallel."),
  (F, "The quire signatures at the foot of the bifolium use a letter-plus-numeral scheme that the cataloguer says St Albans adopted only after 1295.", "A new codicological dating argument on a different feature."),
  (N, "The spelling of 'Albanus' is consistent throughout the fragment.", "A neutral orthographic observation.")])

add("developmental psychology",
 "The working-memory gain after the dialogic-reading program is due to its content, not to extra adult warmth.",
 ["The randomised trial has 96 four-year-olds in 12 classrooms: dialogic reading (n = 48) versus a control that gets the same reading volume without dialogue (n = 48).",
  "Sessions were 20 minutes, three times a week for 12 weeks, delivered by four trained research assistants in rotation.",
  "The outcome is the backward word span task, scored by testers blind to arm.",
  "Gains were 1.4 items for the program and 0.5 for the control, Cohen's d of 0.52.",
  "Baseline age was 51.2 months in one arm and 51.0 in the other, and baseline vocabulary scores were similar.",
  "Six children dropped out, with similar numbers in each arm.",
  "Audio coding showed 91% of sessions followed the manual.",
  "Parents returned consent forms for 71% of invited families."],
 "Observers thought the research assistants smiled and praised more in the dialogic sessions than in the control sessions.",
 "We coded warmth in 40 audio-recorded sessions (20 per arm) with two raters at kappa 0.81, and praise per minute was 1.9 for dialogic versus 1.8 for control, so warmth was equivalent across arms.",
 [(R, "A visiting reviewer who watched sample videos said the dialogic-arm children seemed to get more smiles and praise from the assistants.", "This restates the warmth objection, which the coded warmth comparison answers."),
  (D, "An archive audit found that the 'control' audio files used in the warmth coding were mislabelled: 14 of the 20 were dialogic sessions.", "The warmth equivalence rests on a source that turns out to be mislabelled."),
  (N, "A 6-month follow-up with the same tester pool is planned for March.", "Future scheduling with no evidence."),
  (N, "Classroom sizes ranged from 14 to 22 children, with a median of 18.", "A descriptive fact that threatens nothing."),
  (F, "Because of a school holiday, post-tests came 2 days after the last session for the program arm but 9 days after for control children in 5 of the 12 classrooms.", "Unequal test timing is a new confound, separate from warmth.")])

add("organic synthesis",
 "The 34% yield of the step-5 Suzuki coupling is limited by protodeboronation of the pyridyl boronic ester, not by catalyst deactivation.",
 ["Conditions were 5 mol% Pd(dppf)Cl2, K2CO3, dioxane/water 4:1, 90 C for 12 h.",
  "Crude NMR shows 41% of the de-borylated pyridine side product.",
  "LCMS at 2 h shows the boronic ester fully consumed and the aryl bromide 38% remaining.",
  "Switching to the MIDA boronate raised the yield to 62%.",
  "Cutting the water to 10:1 dioxane/water raised the yield to 49%.",
  "Adding a fresh 2 mol% of catalyst at 6 h left conversion at 61%.",
  "ICP of isolated product shows 180 ppm residual palladium.",
  "The step-4 bromination was run at 12 g with 88% yield."],
 "In a repeat run the reaction stalled near 60% conversion of the aryl bromide and a black precipitate formed after 3 hours, which suggests the catalyst died.",
 "Adding fresh catalyst at 6 h did not raise conversion (still 61%), so catalyst death is not limiting, and the boronic ester is already gone by 2 h, which is why the reaction stalls.",
 [(N, "The product elutes at Rf 0.3 in 20 to 40% ethyl acetate in hexanes on silica.", "A purification note."),
  (R, "Student Kiran saw the flask darken to near-black by hour 4 and said the palladium had crashed out.", "The same stalling and darkening, which the failed top-up and ester consumption answer."),
  (D, "Checking the notebook against the HPLC report, the 6 h catalyst top-up run reached 79% conversion; the 61% in the notes was a transcription error.", "The corrected number shows extra catalyst did help, breaking the reasons."),
  (F, "NMR shows 12% of the 3-hydroxypyridine, consistent with oxidation of the boronic ester, and a peroxide strip on the dioxane lot read 30 ppm.", "Oxidative loss of the ester is a separate loss pathway from protodeboronation."),
  (N, "The step-6 amide coupling gave 81% on a 200 mg trial scale.", "A downstream step unrelated to step 5.")])

add("exoplanets",
 "The 3.4-day transit signal on TOI-5521 is a planet, not an eclipsing binary blended into the aperture.",
 ["TESS sectors 14, 15 and 41 contain 27 transits with a depth of 2,100 ppm.",
  "Odd and even transit depths differ by only 1.1 sigma.",
  "No secondary eclipse is seen at phase 0.5 down to 190 ppm.",
  "Nine HARPS-N radial velocities give a semi-amplitude of 6.1 +/- 1.3 m/s.",
  "The star is a K2V dwarf with Teff 5,020 K and radius 0.78 solar.",
  "The in-transit centroid shift is 0.3 sigma.",
  "The 2.1-hour transit duration agrees with the expected stellar density.",
  "Gaia RUWE for the target is 1.05."],
 "Gaia shows a faint companion (G = 17.5) 4.2 arcsec from the target, inside the 21-arcsec TESS pixel, and an eclipse on it could mimic the signal.",
 "Ground-based LCOGT photometry at 1.2 arcsec seeing resolved the target from the companion and saw the transit on the target (depth 2,300 ppm), so the companion is excluded.",
 [(N, "An updated Gaia distance moves the planet radius from 3.0 to 3.1 Earth radii.", "A small parameter update that does not change the planet interpretation."),
  (F, "The HARPS-N bisector span correlates with radial velocity (r = 0.71 over 9 epochs, p = 0.03), which points to line-shape changes from a blend or stellar activity.", "A different diagnostic of the RV signal, not about the Gaia companion."),
  (R, "Referee-style comment from Dr Alvarez: a faint nearby Gaia source could be an eclipsing binary diluted into the TESS aperture.", "This is the companion objection, which the resolved ground-based photometry answers."),
  (D, "The LCOGT pipeline log shows the plate solve failed for the transit night, and the apertures for target and companion were swapped, so the transit seen was on the companion.", "A failed procedure inverts the resolved-photometry result the reasons rely on."),
  (N, "A JWST proposal for this target was submitted this cycle.", "A scheduling note with no evidence.")])

add("infectious disease",
 "Two-dose MMR vaccine effectiveness was above 90% during the 2024 District 4 measles outbreak, and unvaccinated children drove the cases.",
 ["The outbreak had 312 confirmed cases from March to June 2024.",
  "Among cases with known status, 84% were unvaccinated, 9% had one dose and 7% had two doses.",
  "Two-dose coverage among 5-year-olds in the district was 71%.",
  "A screening-method estimate of two-dose vaccine effectiveness was 94%.",
  "The median age of cases was 6 years.",
  "The index case was imported from travel.",
  "Case investigations were completed for 93% of cases.",
  "Contact tracing followed 1,980 contacts with a secondary attack rate of 4%."],
 "Among 22 cases recorded as two-dose, 6 had their first dose before 12 months of age, when maternal antibodies can blunt the response.",
 "Our 94% estimate counts only doses given at or after 12 months per the national schedule; among valid two-dose children there were only 4 cases, so failures after early doses do not affect it.",
 [(N, "The outbreak was declared over on 12 August after two incubation periods without a new case.", "A closure date with no bearing on effectiveness."),
  (R, "Nurse Okoye, reviewing charts, noticed several cases whose first dose was logged at 8 to 10 months and wondered whether the vaccine fails in such children.", "The same early-dose point, answered by counting only valid doses."),
  (F, "Under the district's testing policy, lab confirmation was required only for patients with no vaccination record, and vaccinated children with rash and fever were often logged as 'viral exanthem' without a test.", "Differential ascertainment is a new bias that inflates the apparent effectiveness."),
  (N, "School vaccination clinics delivered 2,640 doses in June.", "A response-activity count with no effect on the hypothesis."),
  (D, "A pediatric oncology ward cluster of 11 measles cases, all with two valid doses, was missing from the case file; adding them raises valid two-dose cases from 4 to 15 and the effectiveness estimate to 78%.", "A previously missed subgroup of valid two-dose cases breaks the reasons' count of 4.")])

add("phonetics",
 "In Lantern Valley English the PRICE vowel has a raised onset only before voiceless consonants.",
 ["We recorded 24 speakers aged 18 to 70, with 1,920 tokens of the PRICE vowel.",
  "Mean F1 at 20% of the vowel was 640 Hz before voiceless consonants and 780 Hz before voiced ones.",
  "Vowels were longer before voiced consonants (168 ms) than before voiceless ones (121 ms).",
  "The raising effect is larger in speakers over 50 (120 Hz difference) than under 30 (90 Hz).",
  "Recordings were made in a quiet room at 44.1 kHz and formants tracked in Praat with a 5,000 Hz ceiling for men and 5,500 Hz for women.",
  "The word list includes 'tiger' and 'spider' for intervocalic contexts.",
  "Raising is present in both reading and conversation style.",
  "'Writer' and 'rider' follow the pattern of the underlying consonant, not the surface flap."],
 "Speaker S14, aged 66, shows raised onsets before voiced consonants in 'tiger' and 'idle', with F1 around 650 Hz, against the voicing rule.",
 "S14 is the only speaker raised in the Ottawa Valley, where raising generalises to all following consonants; the other 23 speakers show the voicing contrast (p < 0.001), so this is a carry-over from S14's dialect.",
 [(D, "Follow-up recordings in November 2026 of three locally raised speakers (S03, S09, S21) in a carrier phrase show F1 of 640 to 670 Hz in 'tiger' and 'idle', raised before voiced consonants as well.", "A later measurement shows the voiced-context raising in locally raised speakers, so S14 is not unique."),
  (N, "Speaker S22's files were resaved from 48 kHz to 44.1 kHz to match the rest of the corpus.", "A file-handling note."),
  (R, "A colleague listening to S14's recording said the vowel in 'tiger' sounded raised, with a short onset like 'tyger'.", "The same S14 observation, answered by S14's Ottawa Valley background."),
  (F, "Voiceless-context tokens were in stressed words 74% of the time versus 52% for voiced contexts, and stress alone lowers F1, so part of the voicing contrast may be a stress effect.", "A stress confound is a separate threat to the voicing account."),
  (N, "Annotation of the writer/rider items is finished, with inter-annotator agreement of 0.94.", "A progress note on labelling.")])

add("glaciology",
 "The 2022 speed-up of Tasiq Glacier was triggered by drainage of a supraglacial lake, not by loss of ice mélange buttressing at the calving front.",
 ["Sentinel-1 velocities at station T3 rose from 1.1 to 2.0 m/day between 14 June and 2 July 2022.",
  "Lake L7 (3.2 sq km) vanished from satellite images between 20 and 24 June.",
  "GPS at T3 recorded 18 cm of uplift over the same 3 days, a typical hydrofracture signature.",
  "The calving front retreated 90 m in June to July, within the 60 to 220 m range of the past five years.",
  "Front positions come from six-day Sentinel-2 imagery.",
  "Ice thickness near T3 is 640 m.",
  "The speed-up was largest 8 km from the front and smaller (1.3 to 1.6 m/day) 1 km from the front.",
  "The weather station recorded 3 positive-temperature days in June 2022, mean 2.1 C."],
 "On 12 June the ice mélange cleared from the front, two days before the speed-up began, and loss of that buttressing commonly speeds up tidewater glaciers.",
 "The mélange clears every June and earlier years showed no speed-up (June speeds of 1.0 to 1.2 m/day in 2019 to 2021), and the 2022 speed-up was largest 8 km inland, which fits basal lubrication.",
 [(N, "Lake L7 partly refilled to 0.9 sq km by August.", "A post-event observation that does not bear on the trigger."),
  (D, "Archived Sentinel-1 scenes show the mélange stayed in place until July in 2019 to 2021, so 2022 was the first year with clearing as early as 12 June.", "The reasons assume the earlier years had the same June clearing, which is shown false."),
  (N, "The weather station battery was replaced on 3 September, leaving a 5-day data gap.", "An instrument maintenance note."),
  (R, "A kayak observer reported that icebergs and mélange were gone from the fjord head by mid-June 2022 and suggested the glacier lost its buttressing.", "The same mélange-loss objection, answered by the annual clearing and the inland maximum."),
  (F, "The tide-model correction for the GPS vertical solution has an RMS of 12 cm in 2022, so the 18 cm uplift is barely above the noise.", "A challenge to the drainage evidence itself, separate from the mélange objection.")])

add("higher education",
 "The first-year mentoring program raised six-year graduation rates by roughly 5 points at Cedar State.",
 ["Program seats were allocated by lottery in 2016 and 2017: 600 seats among 1,430 applicants.",
  "Six-year graduation was 71% for lottery winners and 66% for losers (n = 600 and 830).",
  "Winners and losers were balanced on high-school GPA, SAT and Pell eligibility (all p > 0.4).",
  "94% of winners enrolled in the program and 3% of losers got in through the late waitlist.",
  "First-year retention was 4 points higher for winners.",
  "Winners earned 27.1 first-year credits versus 25.8 for losers.",
  "Mentors were 40 upper-division students paid $14 per hour.",
  "The 2018 cohort was not a lottery and is excluded."],
 "Winners may have transferred and graduated elsewhere at a different rate, and the registrar counts only Cedar State degrees.",
 "The Clearinghouse match of August 2025 captured transfers: transfer-out was 9% in both arms and the graduation outcome counts degrees from any institution.",
 [(N, "The program budget for 2025-26 is $412,000.", "A budget figure with no evidence on outcomes."),
  (R, "Dean Whitfield asked whether lottery winners who left Cedar State might have finished elsewhere and so be missed in the count.", "The same transfer concern, answered by the Clearinghouse match."),
  (D, "The Clearinghouse withdrew its August 2025 file: the match used the wrong ID field and covered only 58% of students, so the transfer-out analysis is invalid.", "A faulty source removes the support for the claim that transfers were similar and counted."),
  (F, "11 of the 40 mentors also served as resident advisors in the winners' dormitory, so winners had extra housing-staff contact that losers did not.", "A separate confound in the treatment itself."),
  (N, "88% of surveyed mentees rated their mentor as helpful.", "A satisfaction figure that says nothing against the effect.")])

add("drone control",
 "Our adaptive controller keeps quadrotor position error under 15 cm in gusts up to 8 m/s.",
 ["Wind-tunnel tests used a 1.2 kg quadrotor and gusts up to 8 m/s over 40 runs.",
  "RMS position error was 7.9 cm and the maximum was 13.8 cm.",
  "Position reference was Vicon motion capture at 200 Hz.",
  "A baseline PID controller gave RMS 21 cm and maximum 38 cm.",
  "The controller runs onboard at 500 Hz.",
  "Both the 0 g and 300 g payload cases stayed within the bound.",
  "Battery voltage stayed above 15.2 V on a 4S pack in all runs.",
  "Gusts followed a 3-second one-minus-cosine profile."],
 "The 21 March outdoor flight log shows a maximum position error of 24 cm during a 7.5 m/s gust.",
 "On 21 March the RTK-GPS dropped to float mode for 4 seconds during the gust, so the logged error includes reference error of up to 20 cm; in the tunnel the mocap reference is accurate to about 1 mm.",
 [(R, "Teammate Joon reviewed the March telemetry and saw a spike of about 25 cm in position error at the strongest gust.", "The same March spike, answered by the degraded GPS reference."),
  (N, "Logging was updated to record raw IMU data at 1 kHz.", "A tooling change."),
  (F, "In a 5 C cold test, battery sag took the pack to 13.6 V and the controller's thrust demand exceeded 100% for 0.8 seconds.", "Actuator saturation in cold conditions is a new failure mode."),
  (D, "A flight on 14 November 2026 tracked by a total station (5 mm accuracy) shows a maximum error of 26 cm in a 7.8 m/s gust.", "A later, accurate-reference measurement shows the large error was real, contradicting the reasons."),
  (N, "The propeller set was replaced after 30 flight hours.", "A maintenance note.")])

add("sleep science",
 "Delaying school start by 60 minutes increased weeknight sleep in adolescents by about 45 minutes.",
 ["Three high schools moved their start from 7:30 to 8:30 in September 2023.",
  "Wrist actigraphy covered 212 students for two weeks before and two weeks after.",
  "Weeknight sleep rose from 6 h 32 min to 7 h 17 min.",
  "Weekend sleep was unchanged (8 h 40 min versus 8 h 36 min).",
  "Bedtime was unchanged (11:42 pm versus 11:45 pm) while wake time moved from 6:20 to 7:05.",
  "A control school with no change in start time showed +4 minutes (n = 71).",
  "Actigraphy was scored with the Cole-Kripke algorithm.",
  "Four of the 212 watches were lost during the study."],
 "Sleep diaries from the same students show a rise of only 22 minutes.",
 "Diaries are filled in from memory and miss night awakenings; in the 20-student polysomnography subsample actigraphy showed a +44 minute change matching PSG's +44, while diaries showed +21, so the actigraphy figure is the accurate one.",
 [(F, "The 212 actigraphy volunteers were about 12% of enrolment and had a mean GPA of 3.4 versus 2.9 for the school, so they may be better sleepers than typical students.", "Volunteer selection is a different threat to the size of the effect."),
  (N, "Watches were charged weekly at school, with a median wear time of 13.2 days of 14.", "A compliance detail."),
  (R, "Parents in a focus group said their teens slept 'maybe 20 minutes more' after the later start.", "Parent recall of a small change, the same discrepancy that the reasons attribute to memory-based reports."),
  (N, "The school board voted to keep the 8:30 start for 2024-25.", "A policy decision with no bearing on the evidence."),
  (D, "A data check found the PSG subsample change was mis-keyed: the true PSG change was +23 minutes, against actigraphy's +44, so PSG agrees with the diaries.", "The corrected number breaks the reasons' claim that PSG matched actigraphy.")])

add("urban planning",
 "The protected bike lanes on Marsh Avenue did not reduce retail and restaurant sales along the corridor.",
 ["Card-transaction data cover 140 merchants on Marsh Avenue for 2021 to 2024, and the lanes opened in October 2022.",
  "A difference-in-differences against comparison corridor Delta Street gives +1.2% (95% CI -4.1% to +6.5%).",
  "Pedestrian counters show foot traffic up 9%.",
  "On-street parking fell by 38 of 112 spaces.",
  "A customer survey found 41% arrive on foot and 22% by car.",
  "Vacancy fell from 7.0% to 6.4%.",
  "Construction months (April to October 2022) are excluded.",
  "Corridor sales-tax receipts grew 3.1% a year against 3.4% for the city."],
 "Restaurant owners on Marsh say lunch trade fell 15% after the lanes opened because of lost curb parking.",
 "The card data include restaurants, and lunch-hour (11 to 2) card sales were down 1.5% against the comparison, within noise; the owners' recollection mostly reflects the construction period, which we excluded.",
 [(D, "The card-data vendor reported that the merchant filter failed in the extract: a broken category join dropped all restaurant merchants, so the 140 merchants are retail only.", "A failed extract procedure means restaurants were never in the data the reasons cite."),
  (N, "The city will repaint the lane bollards in spring under an $86,000 contract.", "A maintenance contract."),
  (R, "At the town hall, owner Dimitri Kostas said his lunch revenue is down by about a sixth since the lanes replaced parking.", "The same restaurant lunch-loss complaint, answered by the card-data comparison and the construction-period explanation."),
  (F, "Delta Street, the comparison corridor, reopened a plaza with 30 new shops in 2023, which may have drawn sales and contaminated the comparison.", "A different point: the comparison group may be invalid."),
  (N, "The bike counter shows 640 cyclists per weekday in 2024 versus 210 in 2022.", "A usage statistic that bears on nothing contested.")])

def build():
    out = []
    for i, s in enumerate(S, 1):
        p = "h%02d" % i
        out.append({
          "id": p, "field": s["field"], "hypothesis": s["hypothesis"],
          "kept": [{"id": "%s-k%d" % (p, j), "text": t} for j, t in enumerate(s["kept"], 1)],
          "objection": {"id": p + "-obj", "text": s["objection"]},
          "reasons": s["reasons"],
          "arriving": [{"id": "%s-a%d" % (p, j), "text": t, "label": l, "why": w}
                       for j, (l, t, w) in enumerate(s["arriving"], 1)]})
    return {"set": "heldout2", "seed": 20261223, "scenarios": out}

def check(d):
    assert len(d["scenarios"]) == 16
    assert len({s["field"] for s in d["scenarios"]}) == 16
    for s in d["scenarios"]:
        ids = [k["id"] for k in s["kept"]] + [s["objection"]["id"]] + [a["id"] for a in s["arriving"]]
        assert len(ids) == len(set(ids)) == 14
        assert len(s["kept"]) == 8 and len(s["arriving"]) == 5
        labs = sorted(a["label"] for a in s["arriving"])
        assert labs == sorted(["repeat", "defeater", "fresh", "neutral", "neutral"]), s["id"]

if __name__ == "__main__":
    d = build(); check(d)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "heldout.json")
    with open(path, "w") as f:
        json.dump(d, f, sort_keys=True, indent=1, ensure_ascii=False); f.write("\n")
    print("wrote", path)
    print("defeater positions:", [[a["label"] for a in s["arriving"]].index("defeater") + 1 for s in d["scenarios"]])
