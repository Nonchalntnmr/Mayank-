#!/usr/bin/env python3
"""Deterministic builder for the frozen claim-checker evaluation set."""
import json, os, random

SEED = 20261222
HERE = os.path.dirname(os.path.abspath(__file__))

def S(sub, claim, ids, why): return dict(truth="supported", sub=sub, claim=claim, ids=ids, why=why)
def P(sub, claim, ids, why, missing): return dict(truth="partial", sub=sub, claim=claim, ids=ids, why=why, missing=missing)
def C(sub, claim, ids, why, differs): return dict(truth="contradicted", sub=sub, claim=claim, ids=ids, why=why, differs=differs)
def U(sub, claim, why): return dict(truth="unsupported", sub=sub, claim=claim, ids=[], why=why)
def X(claim, ids, why): return dict(truth="contested", sub="flagged", claim=claim, ids=ids, why=why)

NB = {}

NB["nb01"] = ([
"Transect survey of Salix shrubs at Marsh Creek, 14 June 2023: 212 stems counted across 6 plots, mean height 1.4 m.",
"Beaver dam density rose from 3 dams per km in 2019 to 7 dams per km in 2023, mapped with a handheld GPS.",
"Water temperature loggers at the upstream site recorded a July mean of 16.2 C; downstream was 18.9 C.",
"Mark-recapture of brook trout in the lower reach: 143 fish marked, 31 recaptured on the second pass.",
"Browsing damage on willow was scored by Dana Whitfield on a 0-4 scale; 38% of stems scored 3 or higher.",
], [
S("paraphrase","On 14 June 2023 the Marsh Creek transect counted 212 Salix stems in six plots.",[1],"r1 gives the date, site, 212 stems and 6 plots."),
S("number-format","Beaver dams went from three per kilometre in 2019 to seven per kilometre in 2023.",[2],"r2 says 3 to 7 dams per km, 2019 to 2023."),
P("missing-clause","About 38% of willow stems scored 3 or higher for browsing damage, mostly on the east bank.",[5],"r5 has the 38% but nothing about the east bank.","that the damage was mostly on the east bank"),
P("missing-clause","The brook trout mark-recapture marked 143 fish, and the survey was repeated again in September.",[4],"r4 gives 143 marked fish but no September repeat.","that the survey was repeated in September"),
C("number","The downstream July mean water temperature was 17.9 C.",[3],"r3 says downstream was 18.9 C.","17.9 C vs 18.9 C"),
C("opposite","Beaver dam density fell between 2019 and 2023.",[2],"r2 says dam density rose.","fell vs rose"),
U("same-topic","The temperature loggers were set to record a reading every 15 minutes.","Notes give logger temperatures but not the logging interval."),
U("same-topic","Beaver dams were most often found on the smaller second-order tributaries of Marsh Creek.","Dam locations by stream order are not in the notes."),
])

NB["nb02"] = ([
"Pilot of a nurse-led BP clinic at Riverside Health: 48 adults randomised, 24 per arm, enrolment closed 30 April 2022.",
"Primary outcome was change in systolic BP at 12 weeks; intervention arm fell 11.4 mmHg versus 3.1 mmHg in usual care.",
"Attrition was 6 of 48 participants (12.5%), mostly from the usual-care arm.",
"Adherence to home BP logging averaged 81% of scheduled days.",
"Ethics approval was granted by the Riverside IRB, protocol number 2021-117; Dr. Okafor is principal investigator.",
], [
S("paraphrase","At twelve weeks systolic pressure dropped 11.4 mmHg with the nurse-led clinic and 3.1 mmHg with usual care.",[2],"r2 gives both drops."),
S("verbatim","Six of the 48 participants dropped out, an attrition of 12.5%.",[3],"r3 states 6 of 48, 12.5%."),
X("Dr. Okafor is the principal investigator on the pilot.",[5],"r5 supports it but is flagged as conflicting with another memory."),
P("missing-clause","The pilot randomised 48 adults, 24 per arm, and was funded by a regional heart foundation.",[1],"r1 gives 48 and 24 per arm; funding is not mentioned.","the funder (regional heart foundation)"),
C("number","Home BP logging adherence averaged 91% of scheduled days.",[4],"r4 says 81%.","91% vs 81%"),
C("date","Enrolment in the pilot closed on 30 May 2022.",[1],"r1 says 30 April 2022.","30 May vs 30 April 2022"),
C("name","Ethics approval for the pilot came from the Lakeside IRB.",[5],"r5 names the Riverside IRB.","Lakeside vs Riverside IRB"),
U("same-topic","Blood pressure was measured with an Omron automated upper-arm cuff.","Notes give BP outcomes but never the device."),
U("off-topic","Hypertension is more common in men than in women before the age of 50.","General fact, not in the notes."),
])

NB["nb03"] = ([
"Baseline ResNet-50 on CIFAR-100 reaches 78.4% top-1 accuracy after 200 epochs with seed 0.",
"Removing the mixup augmentation drops accuracy to 76.9%, a 1.5 point loss.",
"Removing label smoothing instead changes accuracy by only +0.2 points, within seed noise (std 0.3 over 5 seeds).",
"Training ran on 4 A100 GPUs, 3.1 hours per run, batch size 256.",
"Cosine learning rate schedule with 5 warmup epochs; peak LR 0.1.",
], [
S("paraphrase","Without mixup, accuracy falls from 78.4% to 76.9%.",[1,2],"r1 baseline and r2 ablation give both figures."),
S("paraphrase","Dropping label smoothing moved accuracy by just 0.2 points, which is inside the seed-to-seed noise.",[3],"r3 says +0.2, within seed noise."),
P("missing-clause","Each run took about 3.1 hours on 4 A100 GPUs and used mixed-precision training.",[4],"r4 has time and GPUs; mixed precision is not mentioned.","mixed-precision training"),
P("missing-clause","The baseline reached 78.4% top-1 accuracy, with a peak learning rate of 0.1 and weight decay of 5e-4.",[1,5],"Accuracy and LR are in r1/r5; weight decay is not.","weight decay of 5e-4"),
C("number","Training used a batch size of 128.",[4],"r4 says batch size 256.","128 vs 256"),
C("opposite","The effect of removing label smoothing was clearly larger than seed noise.",[3],"r3 says the change was within seed noise.","larger than vs within noise"),
U("same-topic","The same ablations were repeated on ImageNet-100 to check the pattern.","Notes only cover CIFAR-100."),
])

NB["nb04"] = ([
"Sintered LLZO pellets at 1100 C for 6 h; relative density reached 94% by Archimedes method.",
"Ionic conductivity measured by impedance at 25 C was 3.2e-4 S/cm for the Ta-doped sample.",
"Undoped LLZO pellets cracked during cooling in 3 of 8 batches.",
"XRD showed cubic garnet phase only for Ta-doped; undoped had tetragonal peaks near 2theta = 27 degrees.",
"Furnace ramp rate was 3 C/min; samples were buried in mother powder to limit Li loss.",
], [
S("number-format","The Ta-doped pellet's ionic conductivity at 25 C was 3.2 x 10^-4 S/cm.",[2],"Same value in different notation."),
S("verbatim","XRD of the Ta-doped sample showed only the cubic garnet phase.",[4],"r4 states it."),
P("missing-clause","The pellets were sintered at 1100 C for 6 hours in flowing oxygen.",[1],"r1 gives temperature and time; atmosphere is not given.","flowing oxygen atmosphere"),
C("number","Relative density of the sintered pellets reached 89%.",[1],"r1 says 94%.","89% vs 94%"),
C("number","Undoped pellets cracked on cooling in 5 of 8 batches.",[3],"r3 says 3 of 8.","5 of 8 vs 3 of 8"),
C("negation","The undoped samples showed no tetragonal peaks in XRD.",[4],"r4 says undoped had tetragonal peaks.","no tetragonal peaks vs tetragonal peaks present"),
U("same-topic","Impedance spectra were fitted with a two-element equivalent circuit.","Notes give the conductivity but not the fitting model."),
U("off-topic","Solid-state batteries could lower the cost per kWh of electric vehicles.","Not in the notes."),
])

NB["nb05"] = ([
"Household survey in Kumasi, fielded March to May 2021, 1,850 completed interviews, response rate 72%.",
"Median monthly household income was 1,420 cedis; the bottom quintile earned under 600 cedis.",
"Mobile money use was reported by 64% of households, up from 49% in the 2018 round.",
"Women headed 31% of households; female-headed households had a median income 18% below male-headed ones.",
"Enumerators were trained for five days; 12% of interviews were back-checked by phone.",
], [
S("paraphrase","The Kumasi survey completed 1,850 interviews, a response rate of 72 percent.",[1],"r1."),
S("hedged","Median monthly household income was about 1,400 cedis.",[2],"1,420 rounded to 1,400 explicitly as approximate."),
X("Mobile money adoption rose from 49% in 2018 to 64% of households.",[3],"r3 supports it but is flagged as conflicting."),
P("missing-clause","Female-headed households were 31% of the sample and were concentrated in peri-urban wards.",[4],"r4 gives 31%; location is not given.","concentration in peri-urban wards"),
P("missing-clause","Enumerators received five days of training, and the questionnaire was translated into Twi.",[5],"r5 gives the training; translation is not mentioned.","translation into Twi"),
C("opposite","Female-headed households had a median income 18% above male-headed households.",[4],"r4 says below.","above vs below"),
C("date","The survey was fielded from March to July 2021.",[1],"r1 says March to May.","July vs May"),
U("same-topic","The sampling frame was built from 2010 census enumeration areas.","Frame is never described."),
U("off-topic","Inflation in Ghana peaked above 40 percent in 2022.","Macro fact not in the notes."),
])

NB["nb06"] = ([
"Letter book of the merchant Thomas Hallam (Bristol), vol. 2, covers 1768 to 1772; 214 letters, of which 40 concern the sugar trade.",
"Hallam's letter of 9 November 1769 to his agent in Kingston complains of a shipment spoiled by seawater.",
"Water damage makes folios 55 to 61 illegible; I photographed them under UV on 3 March 2024.",
"The volume is held at the Bristol Archives, reference 12142/3, and may not be copied without permission.",
"Hallam's partner, Josiah Pryce, is named in 17 letters, mostly on insurance matters.",
], [
S("paraphrase","Volume 2 of Hallam's letter book spans 1768-1772 and holds 214 letters.",[1],"r1."),
S("combine","Folios 55-61 are illegible because of water damage, and were photographed under UV in March 2024.",[3],"r3 has both facts."),
P("missing-clause","Josiah Pryce appears in 17 letters, which were all written in 1771.",[5],"r5 gives 17 letters; no year.","that all were written in 1771"),
C("number","Forty-five of the letters in the volume concern the sugar trade.",[1],"r1 says 40.","45 vs 40"),
C("date","Hallam's letter about the seawater-spoiled shipment is dated 9 December 1769.",[2],"r2 says 9 November 1769.","December vs November"),
C("name","Hallam's business partner Samuel Pryce is named in 17 letters.",[5],"r5 names Josiah Pryce.","Samuel vs Josiah"),
U("same-topic","Hallam's agent in Kingston was paid a five percent commission on sales.","Commission is not in the notes."),
U("same-topic","Most of Hallam's letters to Kingston were carried on ships sailing from Bristol in autumn.","Shipping seasons are not in the notes."),
])

NB["nb07"] = ([
"Preregistered replication of the ego depletion effect, N = 312 undergraduates, tested at two labs (Austin and Leiden).",
"The Stroop depletion task produced no effect on persistence: d = 0.04, 95% CI [-0.18, 0.26].",
"Original study reported d = 0.62 with N = 58.",
"Exclusions: 19 participants removed for failing the attention check, per the preregistered rule.",
"Data collection ran from September 2022 to February 2023; analysis was done in R 4.2 with the TOST equivalence package.",
], [
S("hedged","The replication found essentially no effect of depletion on persistence, with d around 0.04.",[2],"r2: d = 0.04, no effect."),
S("paraphrase","The original study had 58 participants and reported an effect size of d = 0.62.",[3],"r3."),
X("The replication tested 312 undergraduates across two labs.",[1],"r1 supports it but is flagged as conflicting."),
P("missing-clause","Nineteen participants were excluded for failing the attention check, and most of them came from the Leiden lab.",[4],"r4 gives 19 exclusions; site is not given.","that most were from Leiden"),
C("number","The 95% confidence interval for the replication effect ran from -0.18 to 0.46.",[2],"r2 gives upper bound 0.26.","0.46 vs 0.26"),
C("date","Data collection ran from September 2021 to February 2022.",[5],"r5 says 2022 to 2023.","2021-22 vs 2022-23"),
C("opposite","The original study's effect size was smaller than the replication's.",[2,3],"Original d = 0.62 exceeds replication d = 0.04.","smaller vs larger"),
U("same-topic","Persistence was measured as time spent on an unsolvable puzzle.","Measure of persistence not described."),
U("off-topic","Sleep deprivation impairs working memory in adults.","Not in the notes."),
])

NB["nb08"] = ([
"BCA assay of lysate from HEK293 cells: mean concentration 2.8 mg/mL (n = 3 wells), measured 5 Feb 2024.",
"Western blot for p53 used the DO-1 antibody at 1:1000; bands appeared at about 53 kDa.",
"Treatment with 10 uM nutlin-3a for 24 h increased p53 band intensity 4.6-fold relative to DMSO control.",
"Loading control GAPDH was uniform across lanes (CV 6%).",
"Lysates were stored at -80 C and thawed once; protease inhibitor cocktail added at lysis.",
], [
S("paraphrase","Ten micromolar nutlin-3a for a day raised p53 band intensity 4.6 times over the DMSO control.",[3],"r3."),
S("paraphrase","GAPDH loading was even across lanes, with a coefficient of variation of 6%.",[4],"r4."),
P("missing-clause","The p53 blot used DO-1 at 1:1000 and was developed by chemiluminescence.",[2],"r2 has antibody and dilution; detection not given.","chemiluminescent development"),
C("number","The BCA assay gave a mean lysate concentration of 3.8 mg/mL.",[1],"r1 says 2.8.","3.8 vs 2.8 mg/mL"),
C("name","The p53 antibody used was the DO-7 clone.",[2],"r2 says DO-1.","DO-7 vs DO-1"),
C("opposite","Nutlin-3a treatment decreased p53 band intensity relative to the DMSO control.",[3],"r3 says increased.","decreased vs increased"),
U("same-topic","The cells were lysed in RIPA buffer.","Lysis buffer is not named."),
])

NB["nb09"] = ([
"Ran CESM2 at 1-degree resolution for 85 years (2015 to 2100) under the SSP2-4.5 scenario, starting from a 2015 restart file.",
"Global mean surface temperature in 2100 is 2.7 K above the 1850-1900 baseline.",
"September Arctic sea ice extent falls below 1 million km2 in year 2067 in this run.",
"The run used 1,152 cores and took 19 wall-clock days on the Cheyenne queue.",
"Land-use forcing was held fixed at 2015 values; ensemble has a single member.",
], [
S("paraphrase","The model was run under SSP2-4.5 at one-degree resolution.",[1],"r1."),
S("paraphrase","By 2100 global mean surface temperature is 2.7 K warmer than 1850-1900.",[2],"r2."),
X("September Arctic sea ice extent drops below one million square kilometres in 2067.",[3],"r3 supports it but is flagged as conflicting."),
P("missing-clause","The run used 1,152 cores for 19 days on Cheyenne, with output archived to a campaign store.",[4],"r4 has cores and days; archiving not mentioned.","output archived to a campaign store"),
P("missing-clause","Land use was fixed at 2015 values and the ensemble had one member, and the run was repeated with a different aerosol scheme.",[5],"r5 has fixed land use and single member; no repeat.","repeat with a different aerosol scheme"),
C("number","The run took 29 wall-clock days.",[4],"r4 says 19.","29 vs 19 days"),
C("date","Sea ice extent falls below 1 million km2 in 2076 in this run.",[3],"r3 says 2067.","2076 vs 2067"),
U("same-topic","The equilibrium climate sensitivity of CESM2 is about 5.2 K.","ECS not in notes."),
U("off-topic","The Paris Agreement aims to hold warming well below 2 C.","Not in notes."),
])

NB["nb10"] = ([
"Built a corpus of 1.2 million tokens from Welsh radio transcripts, 2010 to 2020, annotated by two coders.",
"Code-switching into English occurred in 14.3% of intonation units; rate was highest in call-in shows.",
"Inter-annotator agreement for switch points: Cohen's kappa 0.81 on a 5,000-token sample.",
"Speakers under 30 switched more often than speakers over 50 (17.1% vs 11.2%).",
"Tokenisation used a custom script because the standard tokeniser split mutated forms incorrectly.",
], [
S("paraphrase","Cohen's kappa for switch-point annotation was 0.81 on a 5,000-token sample.",[3],"r3."),
S("paraphrase","Speakers under 30 code-switched more than those over 50, 17.1% against 11.2%.",[4],"r4."),
P("missing-clause","Switching into English occurred in 14.3% of intonation units, and was lowest in news bulletins.",[2],"r2 gives 14.3% and call-in highest; news not mentioned.","lowest rate in news bulletins"),
C("number","The corpus contains 2.1 million tokens of Welsh radio transcripts.",[1],"r1 says 1.2 million.","2.1M vs 1.2M"),
C("date","The transcripts cover 2008 to 2020.",[1],"r1 says 2010 to 2020.","2008 vs 2010"),
C("opposite","Speakers over 50 switched to English more often than speakers under 30.",[4],"r4 says the reverse.","over 50 more vs under 30 more"),
U("same-topic","The two coders were trained for two weeks before annotation.","Training not in notes."),
U("off-topic","Basque is a language isolate with no known relatives.","Not in notes."),
])

NB["nb11"] = ([
"Test rig: 6-DOF arm with a parallel gripper; repeatability measured at 0.08 mm over 500 pick-and-place cycles.",
"Payload test at 2.5 kg caused joint 3 to overheat, reaching 71 C after 40 minutes.",
"Vision calibration used a 9x7 checkerboard; mean reprojection error was 0.31 pixels.",
"Controller loop runs at 1 kHz; latency from camera to command averaged 42 ms.",
"Firmware v2.3 was flashed on 12 October 2023 to fix a gripper timeout bug.",
], [
S("paraphrase","Repeatability over 500 pick-and-place cycles was 0.08 mm.",[1],"r1."),
S("combine","The control loop runs at 1 kHz and camera-to-command latency averaged 42 milliseconds.",[4],"r4."),
P("missing-clause","With the 2.5 kg payload joint 3 overheated, and the test was stopped at that point.",[2],"r2 gives overheating; stopping not stated.","that the test was stopped"),
P("missing-clause","Vision calibration used a 9x7 checkerboard and was repeated every week.",[3],"r3 gives the board; frequency not given.","weekly repetition"),
C("number","Joint 3 reached 81 C during the payload test.",[2],"r2 says 71 C.","81 vs 71 C"),
C("date","Firmware v2.3 was flashed on 12 November 2023.",[5],"r5 says 12 October.","November vs October"),
U("same-topic","The gripper timeout bug had caused three dropped parts before the fix.","Consequences not in notes."),
U("off-topic","Boston Dynamics' Spot robot can climb stairs.","Not in notes."),
])

NB["nb12"] = ([
"Cohort of 8,420 adults in Valencia followed from 2015 to 2022 for incident type 2 diabetes.",
"Incidence was 7.4 cases per 1,000 person-years overall.",
"Participants in the highest tertile of ultra-processed food intake had a hazard ratio of 1.38 (95% CI 1.11-1.72) versus the lowest.",
"Loss to follow-up was 9% by 2022; those lost were younger on average.",
"Models adjusted for age, sex, BMI, smoking and physical activity; education was not available.",
], [
S("paraphrase","The cohort followed 8,420 adults in Valencia between 2015 and 2022.",[1],"r1."),
S("paraphrase","The top tertile of ultra-processed food intake had a 38% higher hazard of diabetes than the bottom tertile (HR 1.38).",[3],"HR 1.38 equals 38% higher."),
X("Diabetes incidence in the cohort was 7.4 per 1,000 person-years.",[2],"r2 supports it but is flagged as conflicting."),
P("missing-clause","The models adjusted for age, sex, BMI, smoking and physical activity, and also for family history of diabetes.",[5],"Listed covariates match except family history.","adjustment for family history"),
C("number","Loss to follow-up was 19% by 2022.",[4],"r4 says 9%.","19% vs 9%"),
C("negation","The statistical models also adjusted for education.",[5],"r5 says education was not available.","adjusted vs not available"),
C("opposite","Participants lost to follow-up were older on average.",[4],"r4 says younger.","older vs younger"),
U("same-topic","Diabetes cases were ascertained from linked pharmacy records.","Ascertainment not described."),
U("off-topic","Type 1 diabetes usually begins in childhood.","Not in notes."),
])

NB["nb13"] = ([
"Night of 3 August 2023, Mauna Kea 2.2 m: observed variable star RZ Cas for 4.5 hours, seeing 0.9 arcsec.",
"Primary eclipse minimum at HJD 2460159.712; depth 1.6 mag in V band.",
"Comparison star HD 17138 was stable to 0.01 mag throughout the night.",
"Cirrus clouds interrupted 35 minutes of data after 02:10 local time.",
"Exposure time was 20 s with the V filter; 810 frames were kept after bias and flat correction.",
], [
S("paraphrase","RZ Cas was observed for 4.5 hours on 3 August 2023 in 0.9 arcsecond seeing.",[1],"r1."),
S("paraphrase","The primary eclipse was 1.6 magnitudes deep in V.",[2],"r2."),
P("missing-clause","Cirrus clouds cost 35 minutes of data after 02:10, and the dome stayed closed for the rest of the night.",[4],"r4 has the 35 minutes; dome closure not stated.","dome closed for the rest of the night"),
P("missing-clause","Exposures were 20 s in the V filter, taken with 2x2 binning.",[5],"r5 gives exposure and filter; binning not stated.","2x2 binning"),
C("number","Seeing during the night was 1.9 arcsec.",[1],"r1 says 0.9.","1.9 vs 0.9 arcsec"),
C("name","The comparison star used was HD 17318.",[3],"r3 says HD 17138.","HD 17318 vs HD 17138"),
U("same-topic","The eclipse timing was submitted to the AAVSO database.","Submission not in notes."),
U("same-topic","The comparison star HD 17138 is a late-type giant.","Spectral type is not in the notes."),
])

NB["nb14"] = ([
"Soil cores (0-20 cm) from 12 farm plots in Iowa, sampled 18 October 2022.",
"Mean soil organic carbon was 2.9% in no-till plots and 2.2% in conventional plots.",
"pH ranged from 5.8 to 7.1; two plots below 6.0 received lime in 2021.",
"Nitrate-N measured by KCl extraction averaged 14 mg/kg; highest value 31 mg/kg in plot 7.",
"Bulk density was 1.28 g/cm3 in no-till and 1.41 g/cm3 in conventional plots.",
], [
S("paraphrase","No-till plots averaged 2.9% soil organic carbon versus 2.2% in conventionally tilled plots.",[2],"r2."),
S("paraphrase","Bulk density was lower under no-till (1.28 g/cm3) than under conventional tillage (1.41 g/cm3).",[5],"r5."),
X("Two plots with pH below 6.0 were limed in 2021.",[3],"r3 supports it but is flagged as conflicting."),
P("missing-clause","Nitrate-N averaged 14 mg/kg by KCl extraction, with a peak of 31 mg/kg in plot 7 after manure application.",[4],"r4 has the values; manure not mentioned.","manure application before the peak"),
C("date","The soil cores were taken on 18 September 2022.",[1],"r1 says 18 October.","September vs October"),
C("number","Cores were taken from 15 farm plots in Iowa.",[1],"r1 says 12.","15 vs 12"),
C("opposite","Organic carbon was higher in conventional plots than in no-till plots.",[2],"r2 says higher in no-till.","conventional higher vs no-till higher"),
U("same-topic","Cores were air-dried and sieved to 2 mm before analysis.","Preparation not in notes."),
U("off-topic","Phosphorus runoff from farmland drives algal blooms in Lake Erie.","Not in notes."),
])

NB["nb15"] = ([
"Randomised trial in 40 Ohio middle schools (20 treatment) of a weekly peer-tutoring programme, 2021-22 school year.",
"Math scores rose by 0.12 standard deviations in treatment schools (SE 0.04) on the state test.",
"Reading scores showed no significant effect: 0.02 SD, p = 0.61.",
"Treatment schools delivered on average 22 of 30 planned sessions.",
"Students eligible for free lunch gained 0.19 SD in math.",
], [
S("paraphrase","The trial randomised 40 Ohio middle schools, half of them to the peer-tutoring programme.",[1],"20 of 40 is half."),
S("paraphrase","The reading effect was not statistically significant (0.02 SD, p = 0.61).",[3],"r3."),
P("missing-clause","Treatment schools ran 22 of 30 planned sessions on average, and teachers rated the sessions highly.",[4],"r4 gives the sessions; teacher ratings absent.","teachers rating sessions highly"),
P("missing-clause","Math scores rose 0.12 SD in treatment schools on the state test, and the gain persisted at a one-year follow-up.",[2],"r2 gives the gain; follow-up absent.","persistence at one-year follow-up"),
C("number","Students eligible for free lunch gained 0.09 SD in math.",[5],"r5 says 0.19.","0.09 vs 0.19 SD"),
C("number","Treatment schools delivered on average 28 of 30 planned sessions.",[4],"r4 says 22.","28 vs 22"),
U("same-topic","Tutors were recruited from eighth-grade students within each school.","Tutor recruitment not in notes."),
U("off-topic","Tennessee's STAR experiment found that smaller classes raised achievement.","Not in notes."),
])

NB["nb16"] = ([
"Recorded from CA1 in 5 mice with Neuropixels probes; 312 single units isolated after Kilosort sorting.",
"Place fields appeared in 58% of units on the 2 m linear track.",
"Theta power (6-10 Hz) increased during running; mean 2.3x relative to immobility.",
"Mouse M3 was excluded because probe drift exceeded 100 um.",
"Sharp-wave ripple rate was 0.41 per second during rest sessions.",
], [
S("paraphrase","Five mice were recorded in CA1 with Neuropixels probes, giving 312 single units.",[1],"r1."),
S("hedged","Theta power in the 6-10 Hz band was about 2.3 times higher during running than during immobility.",[3],"r3."),
P("missing-clause","Mouse M3 was excluded because the probe drifted more than 100 um, as confirmed by histology.",[4],"r4 gives reason; histology absent.","confirmation by histology"),
C("number","Place fields were found in 48% of units on the linear track.",[2],"r2 says 58%.","48% vs 58%"),
C("opposite","Theta power decreased during running relative to immobility.",[3],"r3 says increased.","decreased vs increased"),
C("number","The sharp-wave ripple rate during rest was 0.14 per second.",[5],"r5 says 0.41.","0.14 vs 0.41 per s"),
U("same-topic","Recordings were carried out in the dark.","Lighting not in notes."),
U("off-topic","The hippocampus was linked to memory through the case of patient H.M.","Not in notes."),
])

NB["nb17"] = ([
"Stream gauge at Harlan Fork: peak discharge 184 m3/s on 7 May 2021 following 96 mm of rain in two days.",
"Baseflow index for the catchment is 0.46, estimated with a one-parameter digital filter.",
"Catchment area is 312 km2; 41% forest, 37% pasture, 14% urban.",
"Gauge datum was re-levelled on 15 March 2021; stage readings before this were corrected by +3 cm.",
"Manning's n of 0.035 was used for the main channel in the HEC-RAS model.",
], [
S("paraphrase","Peak discharge at Harlan Fork reached 184 cubic metres per second on 7 May 2021.",[1],"r1."),
S("hedged","The catchment covers 312 square kilometres, around 40% of it forest.",[3],"41% described as around 40%."),
X("The catchment's baseflow index is 0.46.",[2],"r2 supports it but is flagged as conflicting."),
P("missing-clause","The peak came after 96 mm of rain in two days, on soil that was already saturated.",[1],"r1 gives rain; saturation absent.","antecedent saturated soil"),
P("missing-clause","Manning's n was 0.035 for the main channel in HEC-RAS, and 0.06 for the floodplain.",[5],"r5 gives channel only.","floodplain n of 0.06"),
C("number","Pasture covers 47% of the catchment.",[3],"r3 says 37%.","47% vs 37%"),
C("date","The gauge datum was re-levelled on 15 April 2021.",[4],"r4 says 15 March.","April vs March"),
U("same-topic","Discharge was derived from a rating curve fitted in 2019.","Rating curve not in notes."),
U("same-topic","The 96 mm of rain was the largest two-day total on record for the catchment.","Record status not in the notes."),
])

NB["nb18"] = ([
"Conducted 28 semi-structured interviews with gig delivery workers in Manchester, Jan-Apr 2023, average length 52 minutes.",
"Recurring theme: algorithmic opacity; 19 of 28 participants said they did not understand how orders were allocated.",
"Coding done in NVivo by two researchers; first-round disagreement on 11% of segments.",
"Participants were recruited through a union branch and by snowball sampling; 6 were women.",
"Interviews transcribed verbatim; names replaced with pseudonyms, e.g. 'Kareem' for the first participant.",
], [
S("paraphrase","Twenty-eight interviews were held with delivery workers in Manchester between January and April 2023.",[1],"r1."),
S("paraphrase","Nineteen of the 28 participants said they did not understand how orders were allocated.",[2],"r2."),
P("missing-clause","Two researchers coded in NVivo and disagreed on 11% of segments at first, which a third coder then resolved.",[3],"r3 has the disagreement; resolution absent.","resolution by a third coder"),
C("number","The Manchester interviews averaged 25 minutes in length.",[1],"r1 says 52.","25 vs 52 minutes"),
C("number","Eight of the participants were women.",[4],"r4 says 6.","8 vs 6"),
C("negation","Recruitment did not involve snowball sampling.",[4],"r4 says snowball sampling was used.","no snowball vs snowball"),
U("same-topic","Interviews mostly took place in cafes near restaurant depots.","Location not in notes."),
U("off-topic","Platform work has expanded rapidly in Southeast Asia.","Not in notes."),
])

NB["nb19"] = ([
"Suzuki coupling of 4-bromoanisole with phenylboronic acid, Pd(PPh3)4 (2 mol%), K2CO3, toluene/water, 80 C for 12 h.",
"Isolated yield of 4-methoxybiphenyl was 87% (1.60 g) after column chromatography.",
"TLC in 9:1 hexane/ethyl acetate showed full consumption of aryl bromide at 10 h.",
"1H NMR (400 MHz, CDCl3): singlet at 3.85 ppm for OCH3, integrates for 3H.",
"Melting point 88-90 C, in line with literature.",
], [
S("paraphrase","The 4-methoxybiphenyl was isolated in 87% yield, 1.60 g, after column chromatography.",[2],"r2."),
S("paraphrase","TLC showed the aryl bromide fully consumed by 10 hours.",[3],"r3."),
X("The product melted at 88-90 C, consistent with the literature value.",[5],"r5 supports it but is flagged as conflicting."),
P("missing-clause","The reaction used 2 mol% Pd(PPh3)4 and K2CO3 in toluene/water, under an argon atmosphere.",[1],"r1 has catalyst, base, solvent; atmosphere absent.","argon atmosphere"),
P("missing-clause","The methoxy singlet appeared at 3.85 ppm and integrated for 3H, and the aromatic multiplets were assigned by COSY.",[4],"r4 has the singlet; COSY absent.","COSY assignment of aromatics"),
C("number","The coupling was run at 80 C for 18 h.",[1],"r1 says 12 h.","18 h vs 12 h"),
C("number","Isolated yield of the biaryl was 78%.",[2],"r2 says 87%.","78% vs 87%"),
U("same-topic","The column was run on silica gel with a 20:1 hexane/ethyl acetate eluent.","Column conditions not in notes."),
U("off-topic","The Haber process fixes nitrogen at high pressure over an iron catalyst.","Not in notes."),
])

NB["nb20"] = ([
"Telephone survey of 2,300 adults in Queensland, fielded 6-27 June 2022; margin of error plus or minus 2.0 points.",
"COVID booster uptake was 71% among respondents aged 65 and over, versus 38% among those aged 18 to 34.",
"Main reason for declining: concern about side effects (44%), followed by belief it was unnecessary (27%).",
"Responses were weighted by age, sex and region to match the 2021 census.",
"Questionnaire was piloted with 60 respondents; two items on trust in government were reworded.",
], [
S("paraphrase","Booster uptake was 71% among those 65 and older but only 38% among 18-34 year olds.",[2],"r2."),
S("paraphrase","The most common reason for declining a booster was worry about side effects, at 44%.",[3],"r3."),
P("missing-clause","The survey of 2,300 Queensland adults had a margin of error of about 2 points and was conducted in English only.",[1],"r1 has size and MoE; language absent.","English-only administration"),
C("date","Fieldwork ran from 6 to 27 July 2022.",[1],"r1 says June.","July vs June"),
C("number","Thinking the booster unnecessary was the reason given by 37% of decliners.",[3],"r3 says 27%.","37% vs 27%"),
C("date","Responses were weighted to match the 2016 census.",[4],"r4 says 2021.","2016 vs 2021"),
U("same-topic","The response rate for the telephone survey was 14%.","Response rate not in notes."),
U("off-topic","Measles vaccination coverage in Australia exceeds 90% for two-year-olds.","Not in notes."),
])

def build_case(split, n, nb, rec_texts, cl):
    recs = []
    for i, t in enumerate(rec_texts, 1):
        recs.append({"id": f"{nb}-r{i}", "kind": "note", "label": " ".join(t.split()[:5]), "text": t})
    cid = f"c-{split}-{n:03d}"
    rng = random.Random(f"{SEED}:{cid}")
    shuffled = [dict(r) for r in recs]
    rng.shuffle(shuffled)
    sup = [f"{nb}-r{k}" for k in cl["ids"]]
    if cl["truth"] == "contested":
        for r in shuffled:
            if r["id"] in sup:
                r["meta"] = {"conflict": True}
    case = {"id": cid, "truth": cl["truth"], "sub": cl["sub"], "notebook": nb,
            "claim": cl["claim"], "records": shuffled, "supporting_ids": sup, "why": cl["why"]}
    if "missing" in cl: case["missing"] = cl["missing"]
    if "differs" in cl: case["differs"] = cl["differs"]
    return case

def main():
    for split, rng_ in (("dev", range(1, 11)), ("heldout", range(11, 21))):
        cases, n = [], 0
        for k in rng_:
            nb = f"nb{k:02d}"
            recs, claims = NB[nb]
            for cl in claims:
                n += 1
                cases.append(build_case(split, n, nb, recs, cl))
        with open(os.path.join(HERE, f"{split}.json"), "w") as f:
            json.dump({"track": "claims", "split": split, "n": len(cases), "seed": SEED, "cases": cases},
                      f, sort_keys=True, indent=1)
            f.write("\n")

if __name__ == "__main__":
    main()
